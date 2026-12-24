/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Resident gate for the DISK-BASIC FEP engine (Issue #307).
 *
 * This file is the engine core's front end.  It runs in the
 * segment-1000 window (DS = CS = 1000h, fixed up by the wrappers in
 * fep_hdr.asm) and is reached from the ROM editor hook through the
 * reserved-block gate slots (fepblk.asm):
 *
 *   key entry:  AX = editor key code, DX = reserved-block segment
 *               -> AX = 1 if the key was consumed
 *   init entry: DX = reserved-block segment -> AX = 1 on success
 *
 * Editor key codes are the values edit_read_line sees (core.c):
 * CTRL+XFER arrives as 0x0E (toggle), XFER as 0x0F (convert), the
 * plain keys keep their console values (SPACE 0x20, ENTER 0x0D,
 * ESC 0x1B, BS 0x08, arrows 0x1C..0x1F, CTRL+RIGHT 0x06,
 * CTRL+LEFT 0x02).  The gate maps them onto the vendored fep-core
 * key set following the traditional layout (spec/basic/
 * japanese-input.md):
 *
 *   CTRL+XFER  toggle Japanese mode (engine FEP_KEY_TOGGLE)
 *   XFER       convert / next candidate (engine FEP_KEY_SPACE)
 *   UP         previous candidate (engine FEP_KEY_PREV)
 *   SPACE      commit everything composed so far
 *   ENTER      in conversion: commit the clause and move right;
 *              in plain input: commit the kana as-is, then let the
 *              editor submit the line (pass-through, see below)
 *   CTRL+RIGHT/LEFT  extend / shorten the clause
 *   ESC        cancel the conversion, then clear the input
 *   BS         edit the input (cancels a conversion first)
 *
 * Results are exchanged with the ROM hook through the reserved
 * block's exchange area (block offset 0020h, fixed contract):
 *   +00h dw commit_len   committed bytes pending for the editor
 *   +02h db mode_on      nonzero while Japanese mode is on
 *   +03h db pass_key     re-feed the offered key after the bytes
 *   +04h db commit bytes (KI/KO-bracketed JIS X 0208, up to 288)
 *
 * The preedit is rendered by this gate on text row 24 (the guide
 * line the editor does not use; EDIT_ROWS is 24), writing TVRAM
 * cells with the same encoding as the console (mdl_qemu.c): a JIS
 * pair (b1, b2) becomes the cell word (b2 << 8) | (b1 - 0x20),
 * followed by the same word with bit 7 set, except rows 0x29..0x2B
 * which take a single cell.  The normal attribute 0xE1 is used.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "fep.h"
#include "fep_dict_dos.h"
#include "grammar.h"

/* Editor key codes (see the file header). */
#define KEY_TOGGLE 0x0E
#define KEY_XFER   0x0F
#define KEY_BS     0x08
#define KEY_ENTER  0x0D
#define KEY_ESC    0x1B
#define KEY_RIGHT  0x1C
#define KEY_LEFT   0x1D
#define KEY_UP     0x1E
#define KEY_DOWN   0x1F
#define KEY_CRIGHT 0x06
#define KEY_CLEFT  0x02
#define KEY_F1     0x0262u
#define KEY_F2     0x0263u
#define KEY_F3     0x0264u
#define KEY_F6     0x0267u
#define KEY_F10    0x026Bu

/* Reserved-block contract offsets (fepblk.asm). */
#define BLK_HDR_INDEX_OFF  0x0E
#define BLK_HDR_CACHE_OFF  0x10
#define BLK_HDR_XCHG_OFF   0x14
#define BLK_HDR_SCRATCH_A  0x16
#define BLK_HDR_SCRATCH_B  0x18
#define BLK_HDR_ROMAJI_TAB 0x1A
#define BLK_HDR_ROMAJI_LEN 0x1C
#define BLK_HDR_CAND       0x1E
#define BLK_HDR_AUX_TAB    0x20
#define BLK_HDR_AUX_LEN    0x22
#define BLK_HDR_KANA_TAB   0x24
#define BLK_HDR_KANA_LEN   0x26
#define BLK_HDR_GUIDE_FN   0x28
#define XCHG_MAX_BYTES     224

/* BASIC work-area cells published by the cold start (entry.c). */
#define CELL_FEP_SEG     0x00601430UL /* reserved-block segment */
#define CELL_FEP_PRESENT 0x00601432UL /* engine loaded and ready */

#define GUIDE_ROW 24
#define GUIDE_COLS 80
#define GUIDE_SAVED_BIT 0x8000u
#define TEXT_ATTR 0xE1

static fep g_fep;
static fep_dict g_dict;
static uint16_t g_blkseg;
static uint16_t g_xchg_off; /* exchange offset, from header word +14h */
static int g_ready;
static uint16_t g_commit_n;    /* bytes staged for the exchange */
static uint16_t g_guide_len;   /* guide-line cells currently shown */


#ifdef FEP_SCRATCH_FAR
extern void fep_set_scratch(void __far *a, void __far *b);
extern void fep_set_candidates(fep *f, void __far *rows);
#endif

/* ---- far access into the reserved block ------------------------- */

static void blk_w8(uint16_t off, uint8_t v)
{
    *(uint8_t __far *)(((uint32_t)g_blkseg << 16) | off) = v;
}

static uint16_t blk_r16(uint16_t off)
{
    return *(uint16_t __far *)(((uint32_t)g_blkseg << 16) | off);
}

static void blk_w16(uint16_t off, uint16_t v)
{
    *(uint16_t __far *)(((uint32_t)g_blkseg << 16) | off) = v;
}

static uint8_t blk_r8(uint16_t off)
{
    return *(uint8_t __far *)(((uint32_t)g_blkseg << 16) | off);
}

/* ---- committed output staging ----------------------------------- */

static void xchg_reset(void)
{
    g_commit_n = 0;
    blk_w16(g_xchg_off + 0, 0);
    blk_w8(g_xchg_off + 3, 0);
}

static void xchg_put(uint8_t b)
{
    if (g_commit_n < XCHG_MAX_BYTES) {
        blk_w8((uint16_t)(g_xchg_off + 4 + g_commit_n), b);
        g_commit_n++;
    }
}

/* Append engine units to the exchange as KI/KO-bracketed bytes:
 * a run of JIS X 0208 units is wrapped in ESC 'K' .. ESC 'H',
 * single-byte units pass through raw (the tree's string model,
 * spec/basic/kanji-strings.md). */
static void emit_units(const fep_char __far *u, size_t n)
{
    size_t i;
    int in_span = 0;

    for (i = 0; i < n; i++) {
        fep_char c = u[i];
        if (c >= 0x100) {
            if (!in_span) {
                xchg_put(0x1B);
                xchg_put('K');
                in_span = 1;
            }
            xchg_put((uint8_t)(c >> 8));
            xchg_put((uint8_t)(c & 0xFF));
        } else {
            if (in_span) {
                xchg_put(0x1B);
                xchg_put('H');
                in_span = 0;
            }
            xchg_put((uint8_t)c);
        }
    }
    if (in_span) {
        xchg_put(0x1B);
        xchg_put('H');
    }
}

static void engine_key(fep_key_type type, char ch)
{
    fep_result res;
    fep_key key;

    key.type = type;
    key.ch = ch;
    fep_handle_key(&g_fep, key, (fep_result __far *)FEP_FAR(&res));
    if (res.committed_len > 0)
        emit_units((const fep_char __far *)FEP_FAR(res.committed), res.committed_len);
}

/* SPACE: commit everything composed so far.  ENTER in the input
 * state commits the whole buffer at once; in the conversion state
 * it commits one clause and the engine moves to the next, so loop
 * until nothing is left. */
static void commit_all(void)
{
    int guard;

    for (guard = 0; guard < 70; guard++) {
        if (g_fep.state == FEP_CONVERT ||
            (g_fep.state == FEP_INPUT && g_fep.input_len > 0))
            engine_key(FEP_KEY_ENTER, 0);
        else
            break;
    }
}

/* ---- guide-line rendering --------------------------------------- */

static void tv_put(uint16_t col, uint16_t word)
{
    volatile uint16_t __far *chars =
        (volatile uint16_t __far *)0xA0000000UL;
    volatile uint8_t __far *attrs =
        (volatile uint8_t __far *)0xA0002000UL;
    uint16_t cell = (uint16_t)(GUIDE_ROW * 80 + col);

    chars[cell] = word;
    attrs[cell * 2] = TEXT_ATTR;
}

static uint16_t tv_put_unit(uint16_t col, fep_char u)
{
    if (u >= 0x100) {
        uint16_t b1 = (uint16_t)(u >> 8);
        uint16_t b2 = (uint16_t)(u & 0xFF);
        uint16_t w = (uint16_t)((b2 << 8) | (uint8_t)(b1 - 0x20));

        if (col >= 80)
            return col;
        tv_put(col, w);
        if (b1 >= 0x29 && b1 <= 0x2B)
            return (uint16_t)(col + 1); /* single-cell rows */
        if (col + 1 < 80)
            tv_put((uint16_t)(col + 1), (uint16_t)(w | 0x80));
        return (uint16_t)(col + 2);
    }
    if (col >= 80)
        return col;
    tv_put(col, (uint16_t)(uint8_t)u);
    return (uint16_t)(col + 1);
}

static void guide_row_op(uint16_t op)
{
    ((void (__far *)(uint16_t))(((uint32_t)g_blkseg << 16) | BLK_HDR_GUIDE_FN))(op);
}

static void render_guide(void)
{
    uint16_t col = 0;
    uint16_t i;
    fep_view v;

    if (!g_ready || g_fep.state == FEP_OFF) {
        guide_row_op(0);
        return;
    }

    guide_row_op(1);

    fep_view_get(&g_fep, (fep_view __far *)FEP_FAR(&v));
    col = tv_put_unit(col, 0x2422); /* kana mode mark */
    col = tv_put_unit(col, ' ');
    if (v.state == FEP_CONVERT) {
        for (i = 0; i < v.candidate_len; i++)
            col = tv_put_unit(col, v.candidate[i]);
        for (i = (uint16_t)v.convert_len; i < (uint16_t)v.input_len; i++)
            col = tv_put_unit(col, v.input[i]);
    } else {
        for (i = 0; i < (uint16_t)v.input_len; i++)
            col = tv_put_unit(col, v.input[i]);
    }
    if (v.romaji_pending != NULL) {
        const char *p = v.romaji_pending;
        while (*p != '\0')
            col = tv_put_unit(col, (fep_char)(uint8_t)*p++);
    }
}

/* ---- the gate entries ------------------------------------------- */

/* The key entry is a pump: the ROM-side glue offers every
 * line-input key here while the FEP is present.  Return
 * 0xFFFF when the key was consumed, 0 when the editor should
 * process the offered key unchanged, and any other value is
 * itself the key the editor should process instead (a
 * committed byte as 0x100 | byte, or a deferred key).  The
 * commit queue and the deferred key live in these statics;
 * the exchange area carries only the committed bytes, the
 * mode flag and the guide-line state. */
static uint16_t s_cq_rem, s_cq_idx, s_deferred;

uint16_t fep_gate_key(uint16_t key, uint16_t blkseg)
{
    uint16_t consumed = 0;
    uint16_t pass = 0;

    (void)blkseg; /* the segment validated at init is authoritative */
    if (!g_ready)
        return 0;
    if (s_cq_rem) {
        uint16_t out = 0x100 | blk_r8((uint16_t)(g_xchg_off + 4 + s_cq_idx));
        s_cq_idx++;
        s_cq_rem--;
        return out;
    }
    if (s_deferred) {
        uint16_t out = s_deferred;
        s_deferred = 0;
        return out;
    }
    xchg_reset();

    if (key == KEY_TOGGLE) {
        engine_key(FEP_KEY_TOGGLE, 0);
        consumed = 1;
    } else if (g_fep.state == FEP_OFF) {
        return 0;
    } else if (key == KEY_F10) {
        engine_key(FEP_KEY_TOGGLE, 0);
        consumed = 1;
    } else if (key == KEY_F2) {
        engine_key(FEP_KEY_ASCII_TOGGLE, 0);
        consumed = 1;
    } else if (key == KEY_XFER || key == KEY_F3 || key == ' ') {
        if (g_fep.state == FEP_INPUT || g_fep.state == FEP_CONVERT) {
            engine_key(FEP_KEY_SPACE, 0); /* convert / next candidate */
            consumed = 1;
        }
    } else if (key == KEY_F6) {
        if (g_fep.state == FEP_INPUT || g_fep.state == FEP_CONVERT) {
            commit_all();
            consumed = 1;
        }
    } else if (key == KEY_ENTER) {
        if (g_fep.state == FEP_CONVERT) {
            engine_key(FEP_KEY_ENTER, 0); /* commit clause, move right */
            consumed = 1;
        } else if (g_fep.state == FEP_INPUT) {
            engine_key(FEP_KEY_ENTER, 0); /* commit the kana as-is (no newline) */
            consumed = 1;
        }
    } else if (key == KEY_ESC) {
        if (g_fep.state == FEP_CONVERT || g_fep.state == FEP_INPUT) {
            engine_key(FEP_KEY_ESC, 0);
            consumed = 1;
        }
    } else if (key == KEY_BS) {
        if (g_fep.state == FEP_CONVERT) {
            engine_key(FEP_KEY_ESC, 0); /* cancel conversion, then edit */
            engine_key(FEP_KEY_BACKSPACE, 0);
            consumed = 1;
        } else if (g_fep.state == FEP_INPUT) {
            engine_key(FEP_KEY_BACKSPACE, 0);
            consumed = 1;
        }
    } else if (key == KEY_UP) {
        if (g_fep.state == FEP_CONVERT) {
            engine_key(FEP_KEY_PREV, 0); /* previous candidate */
            consumed = 1;
        }
    } else if (key == KEY_DOWN) {
        if (g_fep.state == FEP_CONVERT) {
            engine_key(FEP_KEY_SPACE, 0); /* next candidate */
            consumed = 1;
        }
    } else if (key == KEY_CRIGHT || key == KEY_RIGHT) {
        if (g_fep.state == FEP_CONVERT) {
            engine_key(FEP_KEY_RIGHT, 0); /* extend the clause */
            consumed = 1;
        }
    } else if (key == KEY_CLEFT || key == KEY_LEFT) {
        if (g_fep.state == FEP_CONVERT) {
            engine_key(FEP_KEY_LEFT, 0); /* shorten the clause */
            consumed = 1;
        }
    } else if (key >= 0x20 && key < 0x7F) {
        if (g_fep.state == FEP_IDLE || g_fep.state == FEP_INPUT) {
            engine_key(FEP_KEY_CHAR, (char)key);
            consumed = 1;
        } else if (g_fep.state == FEP_CONVERT) {
            consumed = 1; /* swallowed: finish the conversion first */
        }
    }

    if (consumed) {
        blk_w16(g_xchg_off + 0, g_commit_n);
        blk_w8(g_xchg_off + 2, g_fep.state != FEP_OFF ? 1 : 0);
        render_guide();
        if (g_commit_n) {
            s_cq_rem = g_commit_n;
            s_cq_idx = 0;
        }
        if (pass)
            s_deferred = key;
        return 0xFFFF;
    }
    return 0;
}

uint16_t fep_gate_init(uint16_t blkseg)
{
    g_blkseg = blkseg;
    g_ready = 0;
    g_guide_len = 0;

    /* The block must carry the gate signature ('M26F'). */
    if (blk_r16(0) != 0x324Du || blk_r16(2) != 0x4636u)
        return 0;

    g_xchg_off = blk_r16(BLK_HDR_XCHG_OFF);

    fepd_set_buffers(blkseg,
                     blk_r16(BLK_HDR_INDEX_OFF),
                     blk_r16(BLK_HDR_CACHE_OFF),
                     blk_r16(BLK_HDR_CACHE_OFF + 2));
#ifdef FEP_SCRATCH_FAR
    fep_set_scratch(
        (void __far *)(((uint32_t)blkseg << 16) |
                       blk_r16(BLK_HDR_SCRATCH_A)),
        (void __far *)(((uint32_t)blkseg << 16) |
                       blk_r16(BLK_HDR_SCRATCH_B)));
#endif
#ifdef FEP_TABLES_FAR
    /* The romaji table lives in the block; publish it (header
     * +1Ah = table offset, +1Ch = offset of the entry-count
     * word) or romaji_feed scans an empty table and no kana is
     * ever produced. */
    romaji_set_table(
        (const void __far *)(((uint32_t)blkseg << 16) |
                             blk_r16(BLK_HDR_ROMAJI_TAB)),
        (size_t)blk_r16(blk_r16(BLK_HDR_ROMAJI_LEN)));
    /* The grammar tables live in the block too (header +20h..
     * +26h); publish them the same way or the converter sees
     * empty grammar and clause splitting degrades. */
    grammar_set_aux_table(
        (const void __far *)(((uint32_t)blkseg << 16) |
                             blk_r16(BLK_HDR_AUX_TAB)),
        (size_t)blk_r16(blk_r16(BLK_HDR_AUX_LEN)));
    grammar_set_kana_table(
        (const void __far *)(((uint32_t)blkseg << 16) |
                             blk_r16(BLK_HDR_KANA_TAB)),
        (size_t)blk_r16(blk_r16(BLK_HDR_KANA_LEN)));
#endif
    if (fepd_open() != 0)
        return 0; /* no dictionary: the FEP stays unavailable */

    g_dict.contains = fepd_contains;
    g_dict.candidate_at = fepd_candidate_at;
    g_dict.ctx = NULL;
    fep_init(&g_fep, &g_dict);
    /* The candidate rows live in the reserved block (header
     * +1Eh); publish them before the first key arrives. */
    fep_set_candidates(&g_fep,
        (void __far *)(((uint32_t)blkseg << 16) |
                       blk_r16(BLK_HDR_CAND)));
    g_ready = 1;

    xchg_reset();
    blk_w8(g_xchg_off + 2, 0);
    *(volatile uint16_t __far *)CELL_FEP_PRESENT = 1;
    return 1;
}
