/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Vendored from saitamanistan/fep-core (src/core, branch
 * feat/16bit-jis-units) for the DISK-BASIC resident FEP engine.
 * Local adaptations are marked "DOS front-end addition" or adjusted
 * include paths; everything else is the upstream source unchanged.
 */
#include "romaji.h"

#include <stdbool.h>
#include <string.h>

#define HIRA_N FEP_HIRA(0x3093)
#define HIRA_SOKUON FEP_HIRA(0x3063)

typedef struct {
    fep_char kana[2];
    char seq[5];
    uint8_t kana_len;
} romaji_entry;

#ifndef FEP_TABLES_FAR
static const romaji_entry ROMAJI_TABLE[] = {
    /* vowels */
    {{FEP_HIRA(0x3042), 0}, "a", 1}, {{FEP_HIRA(0x3044), 0}, "i", 1}, {{FEP_HIRA(0x3046), 0}, "u", 1},
    {{FEP_HIRA(0x3048), 0}, "e", 1}, {{FEP_HIRA(0x304A), 0}, "o", 1},

    /* k */
    {{FEP_HIRA(0x304B), 0}, "ka", 1}, {{FEP_HIRA(0x304D), 0}, "ki", 1}, {{FEP_HIRA(0x304F), 0}, "ku", 1},
    {{FEP_HIRA(0x3051), 0}, "ke", 1}, {{FEP_HIRA(0x3053), 0}, "ko", 1},
    {{FEP_HIRA(0x304D), FEP_HIRA(0x3083)}, "kya", 2}, {{FEP_HIRA(0x304D), FEP_HIRA(0x3085)}, "kyu", 2},
    {{FEP_HIRA(0x304D), FEP_HIRA(0x3087)}, "kyo", 2},

    /* s */
    {{FEP_HIRA(0x3055), 0}, "sa", 1}, {{FEP_HIRA(0x3057), 0}, "si", 1},
    {{FEP_HIRA(0x3057), 0}, "shi", 1}, {{FEP_HIRA(0x3059), 0}, "su", 1},
    {{FEP_HIRA(0x305B), 0}, "se", 1}, {{FEP_HIRA(0x305D), 0}, "so", 1},
    {{FEP_HIRA(0x3057), FEP_HIRA(0x3083)}, "sha", 2}, {{FEP_HIRA(0x3057), FEP_HIRA(0x3085)}, "shu", 2},
    {{FEP_HIRA(0x3057), FEP_HIRA(0x3087)}, "sho", 2},
    {{FEP_HIRA(0x3057), FEP_HIRA(0x3083)}, "sya", 2}, {{FEP_HIRA(0x3057), FEP_HIRA(0x3085)}, "syu", 2},
    {{FEP_HIRA(0x3057), FEP_HIRA(0x3087)}, "syo", 2},

    /* t */
    {{FEP_HIRA(0x305F), 0}, "ta", 1}, {{FEP_HIRA(0x3061), 0}, "ti", 1},
    {{FEP_HIRA(0x3061), 0}, "chi", 1}, {{FEP_HIRA(0x3064), 0}, "tu", 1},
    {{FEP_HIRA(0x3066), 0}, "te", 1}, {{FEP_HIRA(0x3068), 0}, "to", 1}, {{FEP_HIRA(0x3064), 0}, "tsu", 1},
    {{FEP_HIRA(0x3061), FEP_HIRA(0x3083)}, "cha", 2}, {{FEP_HIRA(0x3061), FEP_HIRA(0x3085)}, "chu", 2},
    {{FEP_HIRA(0x3061), FEP_HIRA(0x3087)}, "cho", 2},
    {{FEP_HIRA(0x3061), FEP_HIRA(0x3083)}, "tya", 2}, {{FEP_HIRA(0x3061), FEP_HIRA(0x3085)}, "tyu", 2},
    {{FEP_HIRA(0x3061), FEP_HIRA(0x3087)}, "tyo", 2},

    /* n (the bare "n" is handled separately) */
    {{FEP_HIRA(0x306A), 0}, "na", 1}, {{FEP_HIRA(0x306B), 0}, "ni", 1}, {{FEP_HIRA(0x306C), 0}, "nu", 1},
    {{FEP_HIRA(0x306D), 0}, "ne", 1}, {{FEP_HIRA(0x306E), 0}, "no", 1},
    {{FEP_HIRA(0x306B), FEP_HIRA(0x3083)}, "nya", 2}, {{FEP_HIRA(0x306B), FEP_HIRA(0x3085)}, "nyu", 2},
    {{FEP_HIRA(0x306B), FEP_HIRA(0x3087)}, "nyo", 2},

    /* h */
    {{FEP_HIRA(0x306F), 0}, "ha", 1}, {{FEP_HIRA(0x3072), 0}, "hi", 1}, {{FEP_HIRA(0x3075), 0}, "hu", 1},
    {{FEP_HIRA(0x3078), 0}, "he", 1}, {{FEP_HIRA(0x307B), 0}, "ho", 1},
    {{FEP_HIRA(0x3072), FEP_HIRA(0x3083)}, "hya", 2}, {{FEP_HIRA(0x3072), FEP_HIRA(0x3085)}, "hyu", 2},
    {{FEP_HIRA(0x3072), FEP_HIRA(0x3087)}, "hyo", 2},

    /* m */
    {{FEP_HIRA(0x307E), 0}, "ma", 1}, {{FEP_HIRA(0x307F), 0}, "mi", 1}, {{FEP_HIRA(0x3080), 0}, "mu", 1},
    {{FEP_HIRA(0x3081), 0}, "me", 1}, {{FEP_HIRA(0x3082), 0}, "mo", 1},
    {{FEP_HIRA(0x307F), FEP_HIRA(0x3083)}, "mya", 2}, {{FEP_HIRA(0x307F), FEP_HIRA(0x3085)}, "myu", 2},
    {{FEP_HIRA(0x307F), FEP_HIRA(0x3087)}, "myo", 2},

    /* y */
    {{FEP_HIRA(0x3084), 0}, "ya", 1}, {{FEP_HIRA(0x3086), 0}, "yu", 1}, {{FEP_HIRA(0x3088), 0}, "yo", 1},

    /* r */
    {{FEP_HIRA(0x3089), 0}, "ra", 1}, {{FEP_HIRA(0x308A), 0}, "ri", 1}, {{FEP_HIRA(0x308B), 0}, "ru", 1},
    {{FEP_HIRA(0x308C), 0}, "re", 1}, {{FEP_HIRA(0x308D), 0}, "ro", 1},
    {{FEP_HIRA(0x308A), FEP_HIRA(0x3083)}, "rya", 2}, {{FEP_HIRA(0x308A), FEP_HIRA(0x3085)}, "ryu", 2},
    {{FEP_HIRA(0x308A), FEP_HIRA(0x3087)}, "ryo", 2},

    /* w */
    {{FEP_HIRA(0x308F), 0}, "wa", 1}, {{FEP_HIRA(0x3092), 0}, "wo", 1},

    /* g */
    {{FEP_HIRA(0x304C), 0}, "ga", 1}, {{FEP_HIRA(0x304E), 0}, "gi", 1}, {{FEP_HIRA(0x3050), 0}, "gu", 1},
    {{FEP_HIRA(0x3052), 0}, "ge", 1}, {{FEP_HIRA(0x3054), 0}, "go", 1},
    {{FEP_HIRA(0x304E), FEP_HIRA(0x3083)}, "gya", 2}, {{FEP_HIRA(0x304E), FEP_HIRA(0x3085)}, "gyu", 2},
    {{FEP_HIRA(0x304E), FEP_HIRA(0x3087)}, "gyo", 2},

    /* z */
    {{FEP_HIRA(0x3056), 0}, "za", 1}, {{FEP_HIRA(0x3058), 0}, "zi", 1}, {{FEP_HIRA(0x305A), 0}, "zu", 1},
    {{FEP_HIRA(0x305C), 0}, "ze", 1}, {{FEP_HIRA(0x305E), 0}, "zo", 1},
    {{FEP_HIRA(0x3058), FEP_HIRA(0x3083)}, "zya", 2}, {{FEP_HIRA(0x3058), FEP_HIRA(0x3085)}, "zyu", 2},
    {{FEP_HIRA(0x3058), FEP_HIRA(0x3087)}, "zyo", 2},

    /* j */
    {{FEP_HIRA(0x3058), FEP_HIRA(0x3083)}, "ja", 2}, {{FEP_HIRA(0x3058), 0}, "ji", 1},
    {{FEP_HIRA(0x3058), FEP_HIRA(0x3085)}, "ju", 2}, {{FEP_HIRA(0x3058), FEP_HIRA(0x3047)}, "je", 2},
    {{FEP_HIRA(0x3058), FEP_HIRA(0x3087)}, "jo", 2},

    /* d */
    {{FEP_HIRA(0x3060), 0}, "da", 1}, {{FEP_HIRA(0x3062), 0}, "di", 1}, {{FEP_HIRA(0x3065), 0}, "du", 1},
    {{FEP_HIRA(0x3067), 0}, "de", 1}, {{FEP_HIRA(0x3069), 0}, "do", 1},
    {{FEP_HIRA(0x3062), FEP_HIRA(0x3083)}, "dya", 2}, {{FEP_HIRA(0x3062), FEP_HIRA(0x3085)}, "dyu", 2},
    {{FEP_HIRA(0x3062), FEP_HIRA(0x3087)}, "dyo", 2},

    /* b */
    {{FEP_HIRA(0x3070), 0}, "ba", 1}, {{FEP_HIRA(0x3073), 0}, "bi", 1}, {{FEP_HIRA(0x3076), 0}, "bu", 1},
    {{FEP_HIRA(0x3079), 0}, "be", 1}, {{FEP_HIRA(0x307C), 0}, "bo", 1},
    {{FEP_HIRA(0x3073), FEP_HIRA(0x3083)}, "bya", 2}, {{FEP_HIRA(0x3073), FEP_HIRA(0x3085)}, "byu", 2},
    {{FEP_HIRA(0x3073), FEP_HIRA(0x3087)}, "byo", 2},

    /* p */
    {{FEP_HIRA(0x3071), 0}, "pa", 1}, {{FEP_HIRA(0x3074), 0}, "pi", 1}, {{FEP_HIRA(0x3077), 0}, "pu", 1},
    {{FEP_HIRA(0x307A), 0}, "pe", 1}, {{FEP_HIRA(0x307D), 0}, "po", 1},
    {{FEP_HIRA(0x3074), FEP_HIRA(0x3083)}, "pya", 2}, {{FEP_HIRA(0x3074), FEP_HIRA(0x3085)}, "pyu", 2},
    {{FEP_HIRA(0x3074), FEP_HIRA(0x3087)}, "pyo", 2},

    /* f */
    {{FEP_HIRA(0x3075), FEP_HIRA(0x3041)}, "fa", 2}, {{FEP_HIRA(0x3075), FEP_HIRA(0x3043)}, "fi", 2},
    {{FEP_HIRA(0x3075), 0}, "fu", 1}, {{FEP_HIRA(0x3075), FEP_HIRA(0x3047)}, "fe", 2},
    {{FEP_HIRA(0x3075), FEP_HIRA(0x3049)}, "fo", 2},

    /* v */
    {{FEP_HIRA(0x3094), FEP_HIRA(0x3041)}, "va", 2}, {{FEP_HIRA(0x3094), FEP_HIRA(0x3043)}, "vi", 2},
    {{FEP_HIRA(0x3094), 0}, "vu", 1}, {{FEP_HIRA(0x3094), FEP_HIRA(0x3047)}, "ve", 2},
    {{FEP_HIRA(0x3094), FEP_HIRA(0x3049)}, "vo", 2},

    /* small kana (x / l prefixes) */
    {{FEP_HIRA(0x3041), 0}, "xa", 1}, {{FEP_HIRA(0x3043), 0}, "xi", 1}, {{FEP_HIRA(0x3045), 0}, "xu", 1},
    {{FEP_HIRA(0x3047), 0}, "xe", 1}, {{FEP_HIRA(0x3049), 0}, "xo", 1},
    {{FEP_HIRA(0x3083), 0}, "xya", 1}, {{FEP_HIRA(0x3085), 0}, "xyu", 1},
    {{FEP_HIRA(0x3087), 0}, "xyo", 1}, {{FEP_HIRA(0x3063), 0}, "xtu", 1},
    {{FEP_HIRA(0x3063), 0}, "xtsu", 1}, {{FEP_HIRA(0x308E), 0}, "xwa", 1},
    {{FEP_HIRA(0x3041), 0}, "la", 1}, {{FEP_HIRA(0x3043), 0}, "li", 1}, {{FEP_HIRA(0x3045), 0}, "lu", 1},
    {{FEP_HIRA(0x3047), 0}, "le", 1}, {{FEP_HIRA(0x3049), 0}, "lo", 1},
    {{FEP_HIRA(0x3083), 0}, "lya", 1}, {{FEP_HIRA(0x3085), 0}, "lyu", 1},
    {{FEP_HIRA(0x3087), 0}, "lyo", 1}, {{FEP_HIRA(0x3063), 0}, "ltu", 1},
    {{FEP_HIRA(0x3063), 0}, "ltsu", 1}, {{FEP_HIRA(0x308E), 0}, "lwa", 1}
};
#endif

/* DOS front-end adaptation (vendored copy only): in the
 * FEP_TABLES_FAR build the table itself lives in the reserved
 * block (fep_tables.c, linked into the block image) and is
 * reached through romaji_set_table.  The sequences are
 * inline in the entries, so the comparisons run on far strings
 * in that build. */
#ifdef FEP_TABLES_FAR
static const romaji_entry __far *romaji_tab;
static size_t romaji_tab_len;

void romaji_set_table(const void __far *tab, size_t len)
{
    romaji_tab = (const romaji_entry __far *)tab;
    romaji_tab_len = len;
}

#define ROMAJI_TABLE (romaji_tab)
#define ROMAJI_TABLE_LEN (romaji_tab_len)

typedef const romaji_entry __far *romaji_entry_ref;

static const char __far *romaji_seq_at(size_t i)
{
    return romaji_tab[i].seq;
}

static int romaji_seq_cmp(const char __far *a, const char *b)
{
    size_t i = 0;

    for (;;) {
        char x = a[i];
        if (x != b[i])
            return (unsigned char)x < (unsigned char)b[i] ? -1 : 1;
        if (x == '\0')
            return 0;
        i++;
    }
}

static int romaji_seq_ncmp(const char __far *a, const char *b, size_t n)
{
    size_t i;

    for (i = 0; i < n; i++) {
        char x = a[i];
        if (x != b[i])
            return (unsigned char)x < (unsigned char)b[i] ? -1 : 1;
        if (x == '\0')
            return 0;
    }
    return 0;
}

static size_t romaji_seq_len(const char __far *a)
{
    size_t n = 0;

    while (a[n] != '\0')
        n++;
    return n;
}

static int romaji_entry_seq_eq(size_t i, const char *s)
{
    return romaji_seq_cmp(romaji_seq_at(i), s) == 0;
}

static int romaji_entry_seq_prefix(size_t i, const char *s, size_t len)
{
    return romaji_seq_len(romaji_seq_at(i)) > len &&
           romaji_seq_ncmp(romaji_seq_at(i), s, len) == 0;
}
#else
typedef const romaji_entry *romaji_entry_ref;

static int romaji_entry_seq_eq(size_t i, const char *s)
{
    return strcmp(ROMAJI_TABLE[i].seq, s) == 0;
}

static int romaji_entry_seq_prefix(size_t i, const char *s, size_t len)
{
    const char *seq = ROMAJI_TABLE[i].seq;

    return strlen(seq) > len && strncmp(seq, s, len) == 0;
}
#endif

static bool is_vowel(char c)
{
    return c == 'a' || c == 'i' || c == 'u' || c == 'e' || c == 'o';
}

static bool is_sokuon_consonant(char c)
{
    switch (c) {
    case 'k':
    case 's':
    case 't':
    case 'c':
    case 'p':
    case 'g':
    case 'z':
    case 'd':
    case 'b':
    case 'f':
    case 'h':
    case 'm':
    case 'r':
        return true;
    default:
        return false;
    }
}

static romaji_entry_ref find_exact(const char *s)
{
    size_t i;

    for (i = 0; i < ROMAJI_TABLE_LEN; i++) {
        if (romaji_entry_seq_eq(i, s)) {
            return &ROMAJI_TABLE[i];
        }
    }
    return NULL;
}

static bool has_longer_prefix(const char *s)
{
    size_t len = strlen(s);
    size_t i;

    for (i = 0; i < ROMAJI_TABLE_LEN; i++) {
        if (romaji_entry_seq_prefix(i, s, len)) {
            return true;
        }
    }
    return false;
}

static size_t emit_kana(romaji_entry_ref e, fep_char __far *out, size_t n,
                        size_t cap)
{
    size_t i;

    for (i = 0; i < e->kana_len; i++) {
        if (n < cap) {
            out[n] = e->kana[i];
            n++;
        }
    }
    return n;
}

/* Emit every sequence in the pending buffer that can no longer grow. */
static size_t emit_ready(romaji_state *st, fep_char __far *out, size_t n, size_t cap)
{
    for (;;) {
        romaji_entry_ref e;

        if (st->pending_len == 0) {
            break;
        }

        e = find_exact(st->pending);
        if (e != NULL && !has_longer_prefix(st->pending)) {
            n = emit_kana(e, out, n, cap);
            st->pending_len = 0;
            st->pending[0] = '\0';
            break;
        }
        if (has_longer_prefix(st->pending)) {
            break;
        }

        /* Unknown sequence: pass the first character through as ASCII. */
        if (n < cap) {
            out[n] = (fep_char)(unsigned char)st->pending[0];
            n++;
        }
        memmove(st->pending, st->pending + 1, st->pending_len);
        st->pending_len--;
    }
    return n;
}

void romaji_init(romaji_state *st)
{
    st->pending_len = 0;
    st->pending[0] = '\0';
}

size_t romaji_feed(romaji_state *st, char c, fep_char __far *out, size_t cap)
{
    size_t n = 0;

    if (c < 'a' || c > 'z') {
        n = romaji_flush(st, out, cap);
        if (n < cap) {
            out[n] = (fep_char)(unsigned char)c;
            n++;
        }
        return n;
    }

    if (st->pending_len == 1 && st->pending[0] == 'n') {
        if (c == 'n') {
            st->pending[1] = 'n';
            st->pending_len = 2;
            st->pending[2] = '\0';
            return 0;
        }
        if (!is_vowel(c) && c != 'y') {
            if (n < cap) {
                out[n] = HIRA_N;
                n++;
            }
            st->pending_len = 0;
            st->pending[0] = '\0';
        }
    } else if (st->pending_len == 2 && st->pending[0] == 'n' &&
               st->pending[1] == 'n') {
        if (n < cap) {
            out[n] = HIRA_N;
            n++;
        }
        if (is_vowel(c) || c == 'y') {
            st->pending[0] = 'n';
            st->pending_len = 1;
            st->pending[1] = '\0';
        } else {
            st->pending_len = 0;
            st->pending[0] = '\0';
        }
    }

    if ((size_t)st->pending_len + 1 >= sizeof st->pending) {
        n += romaji_flush(st, out + n, n < cap ? cap - n : 0);
        if (n >= cap) {
            return n;
        }
    }

    st->pending[st->pending_len] = c;
    st->pending_len++;
    st->pending[st->pending_len] = '\0';

    if (st->pending_len >= 2 &&
        st->pending[st->pending_len - 1] ==
            st->pending[st->pending_len - 2] &&
        is_sokuon_consonant(c)) {
        if (n < cap) {
            out[n] = HIRA_SOKUON;
            n++;
        }
        st->pending[0] = c;
        st->pending_len = 1;
        st->pending[1] = '\0';
        return n;
    }

    return emit_ready(st, out, n, cap);
}

size_t romaji_flush(romaji_state *st, fep_char __far *out, size_t cap)
{
    size_t n = 0;

    while (st->pending_len > 0) {
        romaji_entry_ref e;
        fep_char kana;
        bool have_kana = true;

        if (st->pending_len == 1 && st->pending[0] == 'n') {
            kana = HIRA_N;
            st->pending_len = 0;
            st->pending[0] = '\0';
        } else if (st->pending_len == 2 && st->pending[0] == 'n' &&
                   st->pending[1] == 'n') {
            kana = HIRA_N;
            st->pending_len = 0;
            st->pending[0] = '\0';
        } else {
            e = find_exact(st->pending);
            if (e != NULL) {
                size_t i;
                for (i = 0; i < e->kana_len; i++) {
                    if (n < cap) {
                        out[n] = e->kana[i];
                        n++;
                    }
                }
                st->pending_len = 0;
                st->pending[0] = '\0';
                have_kana = false;
            } else {
                kana = (fep_char)(unsigned char)st->pending[0];
                memmove(st->pending, st->pending + 1, st->pending_len);
                st->pending_len--;
            }
        }

        if (have_kana) {
            if (n < cap) {
                out[n] = kana;
                n++;
            }
        }
    }
    return n;
}

const char *romaji_pending(const romaji_state *st)
{
    return st->pending;
}

bool romaji_is_prefix(const char *s)
{
    return find_exact(s) != NULL || has_longer_prefix(s);
}
