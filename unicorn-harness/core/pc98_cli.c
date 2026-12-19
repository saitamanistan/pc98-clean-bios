/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * pc98_cli.c: Standalone C CLI launcher for the unified Unicorn PC-98 core.
 */
#include "pc98_core.h"

#include <getopt.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unicorn/unicorn.h>
#include <unicorn/x86.h>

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

static void print_usage(const char *prog)
{
    fprintf(stderr,
        "Usage: %s --banks DIR [options]\n"
        "Options:\n"
        "  --banks DIR              Directory containing pc98bank0.bin..pc98bank7.bin\n"
        "  --fd IMG                 Raw floppy image (BPB auto-detected)\n"
        "  --ide-rom PATH           IDE option ROM binary (mapped at D8000h)\n"
        "  --font PATH              CG font binary (pc98font.bin)\n"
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
    uint64_t max_insns = 6000000ULL;
    uint64_t slice_insns = 1000000ULL;
    int dump_tvram = 0;
    int quiet = 0;
    int i;

    enum {
        OPT_BANKS = 1000, OPT_FD, OPT_IDE_ROM, OPT_FONT, OPT_EXT_MIB,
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
        print_usage(argv[0]);
        return 2;
    }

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
