/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * pc98_cli.c: Standalone C CLI launcher for the unified Unicorn PC-98 core.
 */
#include "pc98_core.h"

#include <getopt.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unicorn/unicorn.h>
#include <unicorn/x86.h>

#ifdef _WIN32
#include <conio.h>
#else
#include <sys/select.h>
#include <termios.h>
#include <unistd.h>
#endif

#ifdef HAVE_SDL2
#include <SDL.h>
#endif

static uint8_t *read_file_bytes(const char *path, uint32_t *out_len)
{
    FILE *fp = pc98_fopen_utf8(path, "rb");
    long sz;
    uint8_t *buf;
    if (!fp)
        return NULL;
    if (fseek(fp, 0, SEEK_END) != 0) {
        fclose(fp);
        return NULL;
    }
    sz = ftell(fp);
    if (sz < 0) {
        fclose(fp);
        return NULL;
    }
    rewind(fp);
    buf = malloc((size_t)(sz ? sz : 1));
    if (!buf) {
        fclose(fp);
        return NULL;
    }
    if (sz > 0 && fread(buf, 1, (size_t)sz, fp) != (size_t)sz) {
        free(buf);
        fclose(fp);
        return NULL;
    }
    fclose(fp);
    *out_len = (uint32_t)sz;
    return buf;
}

static void run_slice(pc98_machine_t *m, uint64_t budget)
{
    uint32_t cs = 0, ip = 0;
    uint8_t op = 0;
    pc98_reg_read(m, UC_X86_REG_CS, &cs);
    pc98_reg_read(m, UC_X86_REG_IP, &ip);
    pc98_mem_read(m, cs * 16u + ip, &op, 1);
    if (op == 0xF4u) /* HLT: step over the way an interrupt would */
        ip = (uint16_t)(ip + 1u);
    pc98_run(m, (uint16_t)cs, (uint16_t)ip, budget);
}

static void inject_bios_keys(pc98_machine_t *m, const char *keys)
{
    size_t i, n = strlen(keys);
    for (i = 0; i < n; i++) {
        uint8_t ch = (uint8_t)keys[i];
        uint8_t sc = 0;
        uint8_t cnt = 0, ptr_bytes[2], pair[2];
        uint16_t wptr;
        if (ch == '\\' && i + 1 < n) {
            if (keys[i + 1] == 'r' || keys[i + 1] == 'n') {
                ch = '\r';
                i++;
            } else if (keys[i + 1] == '\\') {
                i++;
            }
        }
        if (ch == '\n')
            ch = '\r';
        if (ch == '\r')
            sc = 0x1Cu;
        pc98_mem_read(m, 0x0526u, ptr_bytes, 2);
        wptr = (uint16_t)(ptr_bytes[0] | (ptr_bytes[1] << 8));
        if (wptr < 0x0502u || wptr >= 0x0522u)
            wptr = 0x0502u;
        pair[0] = ch;
        pair[1] = sc;
        pc98_mem_write(m, wptr, pair, 2);
        wptr = (uint16_t)(wptr + 2u);
        if (wptr >= 0x0522u)
            wptr = 0x0502u;
        ptr_bytes[0] = (uint8_t)(wptr & 0xFFu);
        ptr_bytes[1] = (uint8_t)(wptr >> 8);
        pc98_mem_write(m, 0x0526u, ptr_bytes, 2);
        pc98_mem_read(m, 0x0528u, &cnt, 1);
        cnt++;
        pc98_mem_write(m, 0x0528u, &cnt, 1);
        run_slice(m, 200000u);
    }
}

/* Inject raw make/break scan codes through the keyboard FIFO so the BIOS
 * key processing (modifier state, extended keys) runs as on real hardware.
 * Tokens are hex scan codes separated by spaces or commas; a '-' prefix
 * sends the break code and a '+' prefix (or none) the make code. */
static void inject_scan_codes(pc98_machine_t *m, const char *spec)
{
    const char *p = spec;
    while (*p) {
        int is_break = 0;
        unsigned long sc;
        char *end;
        while (*p == ' ' || *p == '\t' || *p == ',')
            p++;
        if (!*p)
            break;
        if (*p == '-') {
            is_break = 1;
            p++;
        } else if (*p == '+') {
            p++;
        }
        sc = strtoul(p, &end, 16);
        if (end == p || sc > 0x7Fu) {
            fprintf(stderr, "error: invalid scan code sequence at '%s'\n", p);
            return;
        }
        pc98_inject_key(m, (uint8_t)sc, is_break);
        p = end;
        run_slice(m, 200000u);
    }
}

static volatile sig_atomic_t g_quit = 0;

static void handle_sigint(int sig)
{
    (void)sig;
    g_quit = 1;
}

#ifndef _WIN32
static struct termios g_orig_termios;
static int g_termios_saved = 0;

static void term_restore(void)
{
    if (g_termios_saved) {
        tcsetattr(STDIN_FILENO, TCSANOW, &g_orig_termios);
        g_termios_saved = 0;
        fputs("\x1b[?25h\x1b[0m\n", stdout);
        fflush(stdout);
    }
}

static int term_enter_raw(void)
{
    struct termios raw;
    if (!isatty(STDIN_FILENO))
        return -1;
    if (tcgetattr(STDIN_FILENO, &g_orig_termios) != 0)
        return -1;
    raw = g_orig_termios;
    raw.c_iflag &= (tcflag_t)~(ICRNL | IXON | BRKINT | INPCK | ISTRIP);
    raw.c_oflag &= (tcflag_t)~(OPOST);
    raw.c_cflag |= (tcflag_t)(CS8);
    raw.c_lflag &= (tcflag_t)~(ECHO | ICANON | IEXTEN | ISIG);
    raw.c_cc[VMIN] = 0;
    raw.c_cc[VTIME] = 0;
    if (tcsetattr(STDIN_FILENO, TCSAFLUSH, &raw) != 0)
        return -1;
    g_termios_saved = 1;
    atexit(term_restore);
    fputs("\x1b[?25l\x1b[0;37;40m\x1b[2J\x1b[H", stdout);
    fflush(stdout);
    return 0;
}

static int term_read_byte(uint8_t *out)
{
    fd_set rfds;
    struct timeval tv = {0, 0};
    FD_ZERO(&rfds);
    FD_SET(STDIN_FILENO, &rfds);
    if (select(STDIN_FILENO + 1, &rfds, NULL, NULL, &tv) > 0) {
        ssize_t n = read(STDIN_FILENO, out, 1);
        return n == 1 ? 1 : 0;
    }
    return 0;
}
#else
static int term_enter_raw(void)
{
    fputs("\x1b[2J\x1b[H", stdout);
    fflush(stdout);
    return 0;
}

static void term_restore(void)
{
    fputs("\x1b[?25h\x1b[0m\n", stdout);
    fflush(stdout);
}

static int term_read_byte(uint8_t *out)
{
    if (_kbhit()) {
        *out = (uint8_t)_getch();
        return 1;
    }
    return 0;
}
#endif

static void send_scancode_tap(pc98_machine_t *m, uint8_t sc)
{
    pc98_inject_key(m, sc, 0);
    pc98_inject_key(m, sc, 1);
}

/* Map common ASCII bytes to PC-98 make/break scan codes. */
static int ascii_to_pc98_scancode(uint8_t ch, uint8_t *out_sc, int *out_shift)
{
    static const uint8_t alpha_sc[26] = {
        0x1D, 0x2D, 0x2B, 0x1F, 0x12, 0x20, 0x21, 0x22, 0x17, /* a-i */
        0x23, 0x24, 0x25, 0x2F, 0x2E, 0x18, 0x19, 0x10, 0x13, /* j-r */
        0x1E, 0x14, 0x16, 0x2C, 0x11, 0x2A, 0x15, 0x29        /* s-z */
    };
    *out_shift = 0;
    if (ch >= 'a' && ch <= 'z') { *out_sc = alpha_sc[ch - 'a']; return 1; }
    if (ch >= 'A' && ch <= 'Z') { *out_sc = alpha_sc[ch - 'A']; *out_shift = 1; return 1; }
    if (ch >= '1' && ch <= '9') { *out_sc = (uint8_t)(0x01 + (ch - '1')); return 1; }
    if (ch == '0') { *out_sc = 0x0A; return 1; }
    switch (ch) {
    case '\r': case '\n': *out_sc = 0x1C; return 1;
    case '\b': case 0x7F: *out_sc = 0x0E; return 1;
    case '\t': *out_sc = 0x0F; return 1;
    case ' ':  *out_sc = 0x34; return 1;
    case 0x1B: *out_sc = 0x00; return 1;
    case '-':  *out_sc = 0x0B; return 1;
    case '^':  *out_sc = 0x0C; return 1;
    case '\\': *out_sc = 0x0D; return 1;
    case '@':  *out_sc = 0x1A; return 1;
    case '[':  *out_sc = 0x1B; return 1;
    case ';':  *out_sc = 0x26; return 1;
    case ':':  *out_sc = 0x27; return 1;
    case ']':  *out_sc = 0x28; return 1;
    case ',':  *out_sc = 0x30; return 1;
    case '.':  *out_sc = 0x31; return 1;
    case '/':  *out_sc = 0x32; return 1;
    case '_':  *out_sc = 0x33; *out_shift = 1; return 1;
    case '!':  *out_sc = 0x01; *out_shift = 1; return 1;
    case '"':  *out_sc = 0x02; *out_shift = 1; return 1;
    case '#':  *out_sc = 0x03; *out_shift = 1; return 1;
    case '$':  *out_sc = 0x04; *out_shift = 1; return 1;
    case '%':  *out_sc = 0x05; *out_shift = 1; return 1;
    case '&':  *out_sc = 0x06; *out_shift = 1; return 1;
    case '\'': *out_sc = 0x07; *out_shift = 1; return 1;
    case '(':  *out_sc = 0x08; *out_shift = 1; return 1;
    case ')':  *out_sc = 0x09; *out_shift = 1; return 1;
    case '=':  *out_sc = 0x0B; *out_shift = 1; return 1;
    case '+':  *out_sc = 0x26; *out_shift = 1; return 1;
    case '*':  *out_sc = 0x27; *out_shift = 1; return 1;
    case '<':  *out_sc = 0x30; *out_shift = 1; return 1;
    case '>':  *out_sc = 0x31; *out_shift = 1; return 1;
    case '?':  *out_sc = 0x32; *out_shift = 1; return 1;
    default: return 0;
    }
}

static void poll_console_input(pc98_machine_t *m)
{
    uint8_t ch;
    while (term_read_byte(&ch)) {
        if (ch == 0x1D) { /* Ctrl+] quits interactive mode */
            g_quit = 1;
            return;
        }
        if (ch == 0x12) { /* Ctrl+R resets CPU */
            pc98_reset_cpu(m);
            fputs("\x1b[2J\x1b[H", stdout);
            fflush(stdout);
            continue;
        }
        if (ch == 0x1B) {
            uint8_t b1, b2;
            if (term_read_byte(&b1) && b1 == '[' && term_read_byte(&b2)) {
                switch (b2) {
                case 'A': send_scancode_tap(m, 0x3A); continue; /* Up */
                case 'B': send_scancode_tap(m, 0x3D); continue; /* Down */
                case 'C': send_scancode_tap(m, 0x3C); continue; /* Right */
                case 'D': send_scancode_tap(m, 0x3B); continue; /* Left */
                default: continue;
                }
            }
            send_scancode_tap(m, 0x00); /* bare ESC */
            continue;
        }
        {
            uint8_t sc = 0;
            int shift = 0;
            if (ascii_to_pc98_scancode(ch, &sc, &shift)) {
                if (shift)
                    pc98_inject_key(m, 0x70, 0);
                send_scancode_tap(m, sc);
                if (shift)
                    pc98_inject_key(m, 0x70, 1);
            }
        }
    }
}

/* Simple 64-color (RGB 2-2-2) Sixel encoder with RLE compression.
 * Renders the full 640x400 framebuffer natively on Sixel-capable terminals
 * (e.g. Windows Terminal, WezTerm, foot, mlterm). */
static void render_term_gfx_sixel(const uint8_t *rgb, int w, int h)
{
    static char out_buf[512 * 1024];
    static uint8_t idx_buf[640 * 400];
    size_t pos = 0;
    int y, x, band, c;
    int npix = w * h;

    if (npix > 640 * 400)
        return;

    for (y = 0; y < npix; y++) {
        uint8_t r = rgb[y * 3 + 0] >> 6;
        uint8_t g = rgb[y * 3 + 1] >> 6;
        uint8_t b = rgb[y * 3 + 2] >> 6;
        idx_buf[y] = (uint8_t)((r << 4) | (g << 2) | b);
    }

    pos += (size_t)snprintf(out_buf + pos, sizeof(out_buf) - pos,
                            "\x1b[H\x1bP0;1q\"1;1;%d;%d", w, h);

    for (c = 0; c < 64; c++) {
        int r = ((c >> 4) & 3) * 100 / 3;
        int g = ((c >> 2) & 3) * 100 / 3;
        int b = (c & 3) * 100 / 3;
        pos += (size_t)snprintf(out_buf + pos, sizeof(out_buf) - pos,
                                "#%d;2;%d;%d;%d", c, r, g, b);
    }

    for (band = 0; band < h; band += 6) {
        uint8_t used[64];
        int first_color = 1;
        memset(used, 0, sizeof(used));
        for (y = band; y < band + 6 && y < h; y++) {
            const uint8_t *row = idx_buf + y * w;
            for (x = 0; x < w; x++)
                used[row[x]] = 1;
        }
        for (c = 0; c < 64; c++) {
            int run_val = -1, run_len = 0;
            if (!used[c])
                continue;
            if (pos + 256 >= sizeof(out_buf))
                break;
            if (!first_color)
                out_buf[pos++] = '$';
            first_color = 0;
            pos += (size_t)snprintf(out_buf + pos, sizeof(out_buf) - pos, "#%d", c);
            for (x = 0; x < w; x++) {
                int bits = 0;
                int bit;
                for (bit = 0; bit < 6; bit++) {
                    int py = band + bit;
                    if (py < h && idx_buf[py * w + x] == (uint8_t)c)
                        bits |= (1 << bit);
                }
                if (bits == run_val) {
                    run_len++;
                } else {
                    if (run_len > 0) {
                        char ch = (char)('?' + run_val);
                        if (run_len > 3)
                            pos += (size_t)snprintf(out_buf + pos, sizeof(out_buf) - pos, "!%d%c", run_len, ch);
                        else {
                            while (run_len-- > 0)
                                out_buf[pos++] = ch;
                        }
                    }
                    run_val = bits;
                    run_len = 1;
                }
            }
            if (run_len > 0) {
                char ch = (char)('?' + run_val);
                if (run_len > 3)
                    pos += (size_t)snprintf(out_buf + pos, sizeof(out_buf) - pos, "!%d%c", run_len, ch);
                else {
                    while (run_len-- > 0)
                        out_buf[pos++] = ch;
                }
            }
        }
        if (pos + 16 < sizeof(out_buf))
            out_buf[pos++] = '-';
    }

    if (pos + 4 < sizeof(out_buf)) {
        out_buf[pos++] = '\x1b';
        out_buf[pos++] = '\\';
    }
    fwrite(out_buf, 1, pos, stdout);
    fflush(stdout);
}

static void render_tvram_diff(pc98_machine_t *m, const char *cur, char *prev,
                              int *prev_cur_row, int *prev_cur_col, int *prev_cur_on)
{
    int row;
    int dirty = 0;
    uint8_t bda[16];
    int cur_on = 0, cur_row = 0, cur_col = 0;
    if (pc98_mem_read(m, 0x053Eu, bda, sizeof(bda)) == 0) {
        uint16_t cur_byte = (uint16_t)(bda[0x0Cu] | ((uint16_t)bda[0x0Du] << 8));
        uint32_t cur_cell = cur_byte >> 1;
        cur_on = (bda[0x00u] != 0);
        cur_row = (int)(cur_cell / 80u);
        cur_col = (int)(cur_cell % 80u);
        if (cur_row < 0 || cur_row >= 25 || cur_col < 0 || cur_col >= 80)
            cur_on = 0;
    }
    for (row = 0; row < 25; row++) {
        if (memcmp(cur + row * 80, prev + row * 80, 80) != 0) {
            if (!dirty)
                fputs("\x1b[?25l", stdout);
            fprintf(stdout, "\x1b[%d;1H\x1b[37;40m%.*s\x1b[0m", row + 1, 80, cur + row * 80);
            memcpy(prev + row * 80, cur + row * 80, 80);
            dirty = 1;
        }
    }
    if (dirty) {
        fputs("\x1b[26;1H\x1b[37;40m[Ctrl+R: reboot | Ctrl+]: quit]\x1b[0m", stdout);
    }
    if (dirty || cur_on != *prev_cur_on || cur_row != *prev_cur_row || cur_col != *prev_cur_col) {
        if (cur_on)
            fprintf(stdout, "\x1b[%d;%dH\x1b[?25h", cur_row + 1, cur_col + 1);
        else
            fputs("\x1b[?25l", stdout);
        fflush(stdout);
        *prev_cur_on = cur_on;
        *prev_cur_row = cur_row;
        *prev_cur_col = cur_col;
    }
}

#ifdef HAVE_SDL2
static int sdl_scancode_to_pc98(SDL_Scancode sc, uint8_t *out)
{
    switch (sc) {
    case SDL_SCANCODE_ESCAPE:    *out = 0x00; return 1;
    case SDL_SCANCODE_1:         *out = 0x01; return 1;
    case SDL_SCANCODE_2:         *out = 0x02; return 1;
    case SDL_SCANCODE_3:         *out = 0x03; return 1;
    case SDL_SCANCODE_4:         *out = 0x04; return 1;
    case SDL_SCANCODE_5:         *out = 0x05; return 1;
    case SDL_SCANCODE_6:         *out = 0x06; return 1;
    case SDL_SCANCODE_7:         *out = 0x07; return 1;
    case SDL_SCANCODE_8:         *out = 0x08; return 1;
    case SDL_SCANCODE_9:         *out = 0x09; return 1;
    case SDL_SCANCODE_0:         *out = 0x0A; return 1;
    case SDL_SCANCODE_MINUS:     *out = 0x0B; return 1;
    case SDL_SCANCODE_EQUALS:    *out = 0x0C; return 1;
    case SDL_SCANCODE_BACKSLASH: *out = 0x0D; return 1;
    case SDL_SCANCODE_BACKSPACE: *out = 0x0E; return 1;
    case SDL_SCANCODE_TAB:       *out = 0x0F; return 1;
    case SDL_SCANCODE_Q:         *out = 0x10; return 1;
    case SDL_SCANCODE_W:         *out = 0x11; return 1;
    case SDL_SCANCODE_E:         *out = 0x12; return 1;
    case SDL_SCANCODE_R:         *out = 0x13; return 1;
    case SDL_SCANCODE_T:         *out = 0x14; return 1;
    case SDL_SCANCODE_Y:         *out = 0x15; return 1;
    case SDL_SCANCODE_U:         *out = 0x16; return 1;
    case SDL_SCANCODE_I:         *out = 0x17; return 1;
    case SDL_SCANCODE_O:         *out = 0x18; return 1;
    case SDL_SCANCODE_P:         *out = 0x19; return 1;
    case SDL_SCANCODE_LEFTBRACKET:  *out = 0x1A; return 1;
    case SDL_SCANCODE_RIGHTBRACKET: *out = 0x1B; return 1;
    case SDL_SCANCODE_RETURN:    *out = 0x1C; return 1;
    case SDL_SCANCODE_A:         *out = 0x1D; return 1;
    case SDL_SCANCODE_S:         *out = 0x1E; return 1;
    case SDL_SCANCODE_D:         *out = 0x1F; return 1;
    case SDL_SCANCODE_F:         *out = 0x20; return 1;
    case SDL_SCANCODE_G:         *out = 0x21; return 1;
    case SDL_SCANCODE_H:         *out = 0x22; return 1;
    case SDL_SCANCODE_J:         *out = 0x23; return 1;
    case SDL_SCANCODE_K:         *out = 0x24; return 1;
    case SDL_SCANCODE_L:         *out = 0x25; return 1;
    case SDL_SCANCODE_SEMICOLON: *out = 0x26; return 1;
    case SDL_SCANCODE_APOSTROPHE:*out = 0x27; return 1;
    case SDL_SCANCODE_GRAVE:     *out = 0x28; return 1;
    case SDL_SCANCODE_Z:         *out = 0x29; return 1;
    case SDL_SCANCODE_X:         *out = 0x2A; return 1;
    case SDL_SCANCODE_C:         *out = 0x2B; return 1;
    case SDL_SCANCODE_V:         *out = 0x2C; return 1;
    case SDL_SCANCODE_B:         *out = 0x2D; return 1;
    case SDL_SCANCODE_N:         *out = 0x2E; return 1;
    case SDL_SCANCODE_M:         *out = 0x2F; return 1;
    case SDL_SCANCODE_COMMA:     *out = 0x30; return 1;
    case SDL_SCANCODE_PERIOD:    *out = 0x31; return 1;
    case SDL_SCANCODE_SLASH:     *out = 0x32; return 1;
    case SDL_SCANCODE_SPACE:     *out = 0x34; return 1;
    case SDL_SCANCODE_DELETE:    *out = 0x39; return 1;
    case SDL_SCANCODE_UP:        *out = 0x3A; return 1;
    case SDL_SCANCODE_LEFT:      *out = 0x3B; return 1;
    case SDL_SCANCODE_RIGHT:     *out = 0x3C; return 1;
    case SDL_SCANCODE_DOWN:      *out = 0x3D; return 1;
    case SDL_SCANCODE_HOME:      *out = 0x3E; return 1;
    case SDL_SCANCODE_LSHIFT:
    case SDL_SCANCODE_RSHIFT:    *out = 0x70; return 1;
    case SDL_SCANCODE_LCTRL:
    case SDL_SCANCODE_RCTRL:     *out = 0x74; return 1;
    case SDL_SCANCODE_F1:        *out = 0x62; return 1;
    case SDL_SCANCODE_F2:        *out = 0x63; return 1;
    case SDL_SCANCODE_F3:        *out = 0x64; return 1;
    case SDL_SCANCODE_F4:        *out = 0x65; return 1;
    case SDL_SCANCODE_F5:        *out = 0x66; return 1;
    case SDL_SCANCODE_F6:        *out = 0x67; return 1;
    case SDL_SCANCODE_F7:        *out = 0x68; return 1;
    case SDL_SCANCODE_F8:        *out = 0x69; return 1;
    case SDL_SCANCODE_F9:        *out = 0x6A; return 1;
    case SDL_SCANCODE_F10:       *out = 0x6B; return 1;
    default: return 0;
    }
}

static int run_sdl2_window(pc98_machine_t *m, uint64_t slice_insns)
{
    const int src_w = 640, src_h = 400;
    uint32_t cap = (uint32_t)(src_w * src_h * 3);
    uint8_t *rgb = malloc(cap);
    SDL_Window *win = NULL;
    SDL_Renderer *ren = NULL;
    SDL_Texture *tex = NULL;

    if (!rgb) {
        fprintf(stderr, "error: out of memory for framebuffer\n");
        return 1;
    }
    if (SDL_Init(SDL_INIT_VIDEO) != 0) {
        fprintf(stderr, "error: SDL_Init failed: %s\n", SDL_GetError());
        free(rgb);
        return 1;
    }
    win = SDL_CreateWindow("pc98-cli", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED,
                           src_w, src_h, SDL_WINDOW_SHOWN | SDL_WINDOW_RESIZABLE);
    if (!win) {
        fprintf(stderr, "error: SDL_CreateWindow failed: %s\n", SDL_GetError());
        SDL_Quit();
        free(rgb);
        return 1;
    }
    ren = SDL_CreateRenderer(win, -1, SDL_RENDERER_ACCELERATED | SDL_RENDERER_PRESENTVSYNC);
    if (!ren)
        ren = SDL_CreateRenderer(win, -1, SDL_RENDERER_SOFTWARE);
    if (!ren) {
        fprintf(stderr, "error: SDL_CreateRenderer failed: %s\n", SDL_GetError());
        SDL_DestroyWindow(win);
        SDL_Quit();
        free(rgb);
        return 1;
    }
    SDL_RenderSetLogicalSize(ren, src_w, src_h);
    tex = SDL_CreateTexture(ren, SDL_PIXELFORMAT_RGB24, SDL_TEXTUREACCESS_STREAMING, src_w, src_h);
    if (!tex) {
        fprintf(stderr, "error: SDL_CreateTexture failed: %s\n", SDL_GetError());
        SDL_DestroyRenderer(ren);
        SDL_DestroyWindow(win);
        SDL_Quit();
        free(rgb);
        return 1;
    }

    pc98_run(m, 0xFFFFu, 0x0000u, slice_insns);
    while (!g_quit) {
        SDL_Event ev;
        while (SDL_PollEvent(&ev)) {
            if (ev.type == SDL_QUIT) {
                g_quit = 1;
                break;
            }
            if (ev.type == SDL_KEYDOWN && !ev.key.repeat &&
                (ev.key.keysym.mod & KMOD_CTRL) && ev.key.keysym.sym == SDLK_r) {
                pc98_reset_cpu(m);
                continue;
            }
            if (ev.type == SDL_KEYDOWN || ev.type == SDL_KEYUP) {
                uint8_t pc_sc = 0;
                if (sdl_scancode_to_pc98(ev.key.keysym.scancode, &pc_sc))
                    pc98_inject_key(m, pc_sc, ev.type == SDL_KEYUP ? 1 : 0);
            }
        }
        if (g_quit)
            break;
        if (pc98_render_frame_rgb24(m, rgb, cap, 0) >= cap) {
            SDL_UpdateTexture(tex, NULL, rgb, src_w * 3);
            SDL_RenderClear(ren);
            SDL_RenderCopy(ren, tex, NULL, NULL);
            SDL_RenderPresent(ren);
        }
        run_slice(m, slice_insns);
    }

    SDL_DestroyTexture(tex);
    SDL_DestroyRenderer(ren);
    SDL_DestroyWindow(win);
    SDL_Quit();
    free(rgb);
    return 0;
}
#endif

static void print_usage(const char *prog)
{
    fprintf(stderr,
        "Usage: %s --banks DIR [options]\n"
        "Options:\n"
        "  --banks DIR              Directory containing pc98bank0.bin..pc98bank7.bin\n"
        "  --fd IMG                 Raw floppy image (BPB auto-detected)\n"
        "  --ide-rom PATH           IDE option ROM binary (mapped at D8000h)\n"
        "  --font PATH              CG font binary (pc98font.bin)\n"
        "  --display MODE           Output mode: text (default), term-gfx, window, none\n"
        "  --ext-mib N              Extended RAM in MiB (default 0)\n"
        "  --a20 / --no-a20         Enable/disable A20 gate model (default ON)\n"
        "  --timer-irq / --no-timer-irq  Enable/disable PIT IRQ0 timer (default OFF)\n"
        "  --timer-cpu-hz N         Virtual CPU clock for PIT (default 8000000)\n"
        "  --gdc-vsync / --no-gdc-vsync  Enable/disable GDC VSYNC toggle (default OFF)\n"
        "  --gdc-vsync-period N     Reads per VSYNC half-period (default 200)\n"
        "  --ide / --no-ide         Enable/disable ATA PIO stub (default OFF)\n"
        "  --pp1284 / --no-pp1284   Enable/disable IEEE 1284 block (default OFF)\n"
        "  --gfx / --no-gfx         Enable/disable GRCG/GDC gfx hooks (default ON)\n"
        "  --max-instructions N     Max instructions to run (default 6000000)\n"
        "  --slice-instructions N   Slice size when polling --wait-text (default 1000000)\n"
        "  --wait-text STR          Stop early once STR appears on TVRAM\n"
        "  --inject-keys STR        Inject ASCII keys (e.g. 'DIR\\n') after --wait-text\n"
        "  --inject-scancodes STR   Inject raw scan codes through the keyboard FIFO\n"
        "                           (e.g. '74 35 -35 -74' for CTRL+XFER), '-' = break\n"
        "  --dump-tvram             Print 80x25 TVRAM text at exit\n"
        "  --quiet                  Suppress status line\n",
        prog);
}

int main(int argc, char **argv)
{
    pc98_config_t cfg;
    pc98_machine_t *m;
    const char *banks_dir = NULL;
    const char *fd_path = NULL;
    const char *ide_rom_path = NULL;
    const char *font_path = NULL;
    const char *wait_text = NULL;
    const char *inject_keys = NULL;
    const char *inject_scancodes = NULL;
    const char *display_mode = "text";
    uint64_t max_insns = 6000000ULL;
    uint64_t slice_insns = 1000000ULL;
    int dump_tvram = 0;
    int quiet = 0;
    int i;

    enum {
        OPT_BANKS = 1000, OPT_FD, OPT_IDE_ROM, OPT_FONT, OPT_DISPLAY, OPT_EXT_MIB,
        OPT_A20, OPT_NO_A20, OPT_TIMER_IRQ, OPT_NO_TIMER_IRQ, OPT_TIMER_HZ,
        OPT_VSYNC, OPT_NO_VSYNC, OPT_VSYNC_PERIOD, OPT_IDE, OPT_NO_IDE,
        OPT_PP1284, OPT_NO_PP1284, OPT_GFX, OPT_NO_GFX,
        OPT_MAX_INSNS, OPT_SLICE_INSNS, OPT_WAIT_TEXT, OPT_INJECT_KEYS,
        OPT_INJECT_SCANCODES,
        OPT_DUMP_TVRAM, OPT_QUIET, OPT_HELP
    };
    static const struct option long_opts[] = {
        {"banks", required_argument, 0, OPT_BANKS},
        {"fd", required_argument, 0, OPT_FD},
        {"ide-rom", required_argument, 0, OPT_IDE_ROM},
        {"font", required_argument, 0, OPT_FONT},
        {"display", required_argument, 0, OPT_DISPLAY},
        {"ext-mib", required_argument, 0, OPT_EXT_MIB},
        {"a20", no_argument, 0, OPT_A20},
        {"no-a20", no_argument, 0, OPT_NO_A20},
        {"timer-irq", no_argument, 0, OPT_TIMER_IRQ},
        {"no-timer-irq", no_argument, 0, OPT_NO_TIMER_IRQ},
        {"timer-cpu-hz", required_argument, 0, OPT_TIMER_HZ},
        {"gdc-vsync", no_argument, 0, OPT_VSYNC},
        {"no-gdc-vsync", no_argument, 0, OPT_NO_VSYNC},
        {"gdc-vsync-period", required_argument, 0, OPT_VSYNC_PERIOD},
        {"ide", no_argument, 0, OPT_IDE},
        {"no-ide", no_argument, 0, OPT_NO_IDE},
        {"pp1284", no_argument, 0, OPT_PP1284},
        {"no-pp1284", no_argument, 0, OPT_NO_PP1284},
        {"gfx", no_argument, 0, OPT_GFX},
        {"no-gfx", no_argument, 0, OPT_NO_GFX},
        {"max-instructions", required_argument, 0, OPT_MAX_INSNS},
        {"slice-instructions", required_argument, 0, OPT_SLICE_INSNS},
        {"wait-text", required_argument, 0, OPT_WAIT_TEXT},
        {"inject-keys", required_argument, 0, OPT_INJECT_KEYS},
        {"inject-scancodes", required_argument, 0, OPT_INJECT_SCANCODES},
        {"dump-tvram", no_argument, 0, OPT_DUMP_TVRAM},
        {"quiet", no_argument, 0, OPT_QUIET},
        {"help", no_argument, 0, OPT_HELP},
        {0, 0, 0, 0}
    };

    pc98_config_default(&cfg);

    for (;;) {
        int c = getopt_long(argc, argv, "", long_opts, NULL);
        if (c == -1)
            break;
        switch (c) {
        case OPT_BANKS: banks_dir = optarg; break;
        case OPT_FD: fd_path = optarg; break;
        case OPT_IDE_ROM: ide_rom_path = optarg; break;
        case OPT_FONT: font_path = optarg; break;
        case OPT_DISPLAY: display_mode = optarg; break;
        case OPT_EXT_MIB: cfg.ext_mib = (uint32_t)strtoul(optarg, NULL, 0); break;
        case OPT_A20: cfg.a20_enabled = 1; break;
        case OPT_NO_A20: cfg.a20_enabled = 0; break;
        case OPT_TIMER_IRQ: cfg.timer_irq = 1; break;
        case OPT_NO_TIMER_IRQ: cfg.timer_irq = 0; break;
        case OPT_TIMER_HZ: cfg.timer_cpu_hz = (uint32_t)strtoul(optarg, NULL, 0); break;
        case OPT_VSYNC: cfg.gdc_vsync = 1; break;
        case OPT_NO_VSYNC: cfg.gdc_vsync = 0; break;
        case OPT_VSYNC_PERIOD: cfg.gdc_vsync_period = atoi(optarg); break;
        case OPT_IDE: cfg.ide_present = 1; break;
        case OPT_NO_IDE: cfg.ide_present = 0; break;
        case OPT_PP1284: cfg.pp1284_present = 1; break;
        case OPT_NO_PP1284: cfg.pp1284_present = 0; break;
        case OPT_GFX: cfg.gfx_enabled = 1; break;
        case OPT_NO_GFX: cfg.gfx_enabled = 0; break;
        case OPT_MAX_INSNS: max_insns = strtoull(optarg, NULL, 0); break;
        case OPT_SLICE_INSNS: slice_insns = strtoull(optarg, NULL, 0); break;
        case OPT_WAIT_TEXT: wait_text = optarg; break;
        case OPT_INJECT_KEYS: inject_keys = optarg; break;
        case OPT_INJECT_SCANCODES: inject_scancodes = optarg; break;
        case OPT_DUMP_TVRAM: dump_tvram = 1; break;
        case OPT_QUIET: quiet = 1; break;
        case OPT_HELP: print_usage(argv[0]); return 0;
        default: print_usage(argv[0]); return 2;
        }
    }

    if (!banks_dir) {
        static const char *const candidates[] = {"dist/roms", "build/banks", NULL};
        int ci;
        for (ci = 0; candidates[ci]; ci++) {
            char probe[4096];
            FILE *tf;
            snprintf(probe, sizeof(probe), "%s/pc98bank7.bin", candidates[ci]);
            tf = pc98_fopen_utf8(probe, "rb");
            if (tf) {
                fclose(tf);
                banks_dir = candidates[ci];
                break;
            }
        }
        if (!banks_dir) {
            print_usage(argv[0]);
            return 2;
        }
    }

    if (strcmp(display_mode, "none") != 0 &&
        strcmp(display_mode, "text") != 0 &&
        strcmp(display_mode, "term-gfx") != 0 &&
        strcmp(display_mode, "window") != 0) {
        fprintf(stderr, "error: unknown --display mode '%s' (expected none, text, term-gfx, window)\n",
                display_mode);
        return 2;
    }

#ifndef HAVE_SDL2
    if (strcmp(display_mode, "window") == 0) {
#ifdef _WIN32
        fprintf(stderr, "error: --display window requires SDL2 or pc98-gui\n");
        return 2;
#else
        char bank7_path[4096];
        char *gui_argv[12];
        int n = 0;
        gui_argv[n++] = "pc98-gui";
        if (banks_dir) {
            snprintf(bank7_path, sizeof(bank7_path), "%s/pc98bank7.bin", banks_dir);
            gui_argv[n++] = "--bank7";
            gui_argv[n++] = bank7_path;
        }
        if (font_path) {
            gui_argv[n++] = "--font";
            gui_argv[n++] = (char *)font_path;
        }
        if (fd_path) {
            gui_argv[n++] = "--fdd1";
            gui_argv[n++] = (char *)fd_path;
        }
        gui_argv[n] = NULL;
        execvp("pc98-gui", gui_argv);
        execvp(".venv/bin/pc98-gui", gui_argv);
        fprintf(stderr, "error: failed to launch pc98-gui (install it or use .venv/bin/pc98-gui)\n");
        return 1;
#endif
    }
#endif

    m = pc98_create_standalone(&cfg);
    if (!m) {
        fprintf(stderr, "error: failed to initialize Unicorn PC-98 machine\n");
        return 1;
    }

    for (i = 0; i < 8; i++) {
        char path[4096];
        uint32_t len = 0;
        uint8_t *buf;
        snprintf(path, sizeof(path), "%s/pc98bank%d.bin", banks_dir, i);
        buf = read_file_bytes(path, &len);
        if (!buf) {
            fprintf(stderr, "error: cannot read %s\n", path);
            pc98_destroy(m);
            return 1;
        }
        pc98_load_bank(m, i, buf, len);
        free(buf);
    }

    if (ide_rom_path) {
        uint32_t len = 0;
        uint8_t *buf = read_file_bytes(ide_rom_path, &len);
        if (!buf) {
            fprintf(stderr, "error: cannot read %s\n", ide_rom_path);
            pc98_destroy(m);
            return 1;
        }
        pc98_load_ide_rom(m, buf, len);
        free(buf);
    }

    if (!font_path) {
        static const char *const font_candidates[] = {
            "dist/roms/pc98font.bin",
            "build/font/pc98font.bin",
            NULL
        };
        int fi;
        for (fi = 0; font_candidates[fi]; fi++) {
            FILE *tf = pc98_fopen_utf8(font_candidates[fi], "rb");
            if (tf) {
                fclose(tf);
                font_path = font_candidates[fi];
                break;
            }
        }
    }

    if (font_path) {
        uint32_t len = 0;
        uint8_t *buf = read_file_bytes(font_path, &len);
        if (!buf) {
            fprintf(stderr, "error: cannot read %s\n", font_path);
            pc98_destroy(m);
            return 1;
        }
        pc98_load_font(m, buf, len);
        free(buf);
    }

    if (fd_path) {
        if (pc98_fdc_load_file(m, fd_path) != 0) {
            fprintf(stderr, "error: cannot load FD image %s\n", fd_path);
            pc98_destroy(m);
            return 1;
        }
    }

#ifdef HAVE_SDL2
    if (strcmp(display_mode, "window") == 0) {
        int rc;
        signal(SIGINT, handle_sigint);
        rc = run_sdl2_window(m, slice_insns);
        pc98_destroy(m);
        return rc;
    }
#endif

    if (strcmp(display_mode, "term-gfx") == 0) {
        const int src_w = 640, src_h = 400;
        uint32_t cap = (uint32_t)(src_w * src_h * 3);
        uint8_t *rgb = malloc(cap);
        if (!rgb) {
            fprintf(stderr, "error: out of memory for framebuffer\n");
            pc98_destroy(m);
            return 1;
        }
        signal(SIGINT, handle_sigint);
        if (term_enter_raw() != 0) {
            fprintf(stderr, "error: --display term-gfx requires an interactive terminal\n");
            free(rgb);
            pc98_destroy(m);
            return 1;
        }
        pc98_run(m, 0xFFFFu, 0x0000u, slice_insns);
        while (!g_quit) {
            if (pc98_render_frame_rgb24(m, rgb, cap, 0) >= cap)
                render_term_gfx_sixel(rgb, src_w, src_h);
            poll_console_input(m);
            if (g_quit)
                break;
            run_slice(m, slice_insns);
        }
        term_restore();
        free(rgb);
        pc98_destroy(m);
        return 0;
    }

    if (strcmp(display_mode, "text") == 0) {
        char cur[2001];
        char prev[2001];
        int prev_cur_row = -1, prev_cur_col = -1, prev_cur_on = -1;
        memset(prev, 0, sizeof(prev));
        signal(SIGINT, handle_sigint);
        if (term_enter_raw() != 0) {
            fprintf(stderr, "error: --display text requires an interactive terminal\n");
            pc98_destroy(m);
            return 1;
        }
        pc98_run(m, 0xFFFFu, 0x0000u, slice_insns);
        while (!g_quit) {
            pc98_render_tvram_ascii(m, cur, sizeof(cur));
            render_tvram_diff(m, cur, prev, &prev_cur_row, &prev_cur_col, &prev_cur_on);
            poll_console_input(m);
            if (g_quit)
                break;
            run_slice(m, slice_insns);
        }
        term_restore();
        pc98_destroy(m);
        return 0;
    }

    {
        uint64_t total = 0;
        int matched = 0;
        char tvram[2001];
        pc98_run(m, 0xFFFFu, 0x0000u, wait_text ? slice_insns : max_insns);
        total += wait_text ? slice_insns : max_insns;
        while (wait_text && total <= max_insns) {
            pc98_render_tvram_ascii(m, tvram, sizeof(tvram));
            if (strstr(tvram, wait_text)) {
                matched = 1;
                break;
            }
            if (total >= max_insns)
                break;
            run_slice(m, slice_insns);
            total += slice_insns;
        }
        if (inject_keys && (!wait_text || matched)) {
            inject_bios_keys(m, inject_keys);
            run_slice(m, slice_insns);
            total += slice_insns;
        }
        if (inject_scancodes && (!wait_text || matched)) {
            inject_scan_codes(m, inject_scancodes);
            run_slice(m, slice_insns);
            total += slice_insns;
        }
        if (dump_tvram) {
            int row;
            pc98_render_tvram_ascii(m, tvram, sizeof(tvram));
            for (row = 0; row < 25; row++)
                printf("%.*s\n", 80, tvram + row * 80);
        }
        if (!quiet) {
            fprintf(stderr,
                    "unicorn-pc98: instructions=%llu timer_ticks=%llu a20=%d\n",
                    (unsigned long long)total,
                    (unsigned long long)pc98_get_timer_ticks(m),
                    pc98_get_a20(m));
        }
    }

    pc98_destroy(m);
    return 0;
}
