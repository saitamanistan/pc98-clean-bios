/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Vendored from saitamanistan/fep-core (src/core, branch
 * feat/16bit-jis-units) and adapted for the DISK-BASIC resident
 * build; see fep.c for the vendoring notes.  This file is the
 * kana-word half of grammar.c, split out so the engine image
 * layout (fep_layout.py) can place the two halves in different
 * frame holes.  Like grammar.c's tables, KANA_WORDS is not const
 * so it lands in _DATA (see grammar.c).
 */
#include <stddef.h>
#include <string.h>

#include "fep_types.h"
#include "grammar.h"

/* Words conventionally written in kana. They get kana as candidate 1. */
typedef struct {
    fep_char text[4];
    size_t len;
} kana_entry;

#ifndef FEP_TABLES_FAR
static kana_entry KANA_WORDS[] = {
    {{FEP_HIRA(0x305F), FEP_HIRA(0x3044)}, 2},                    /* たい */
    {{FEP_HIRA(0x305F), FEP_HIRA(0x304F)}, 2},                    /* たく */
    {{FEP_HIRA(0x305F), FEP_HIRA(0x304B), FEP_HIRA(0x3063), FEP_HIRA(0x305F)}, 4},    /* たかった */
    {{FEP_HIRA(0x306A), FEP_HIRA(0x3044)}, 2},                    /* ない */
    {{FEP_HIRA(0x306A), FEP_HIRA(0x304F)}, 2},                    /* なく */
    {{FEP_HIRA(0x306A), FEP_HIRA(0x304B), FEP_HIRA(0x3063), FEP_HIRA(0x305F)}, 4},    /* なかった */
    {{FEP_HIRA(0x3067), FEP_HIRA(0x3057), FEP_HIRA(0x3087), FEP_HIRA(0x3046)}, 4},    /* でしょう */
};

#endif

#ifdef FEP_TABLES_FAR
static const kana_entry __far *kana_tab;
static size_t kana_tab_len;

void grammar_set_kana_table(const void __far *tab, size_t len)
{
    kana_tab = (const kana_entry __far *)tab;
    kana_tab_len = len;
}
#endif

size_t grammar_kana_word(const fep_char *reading, size_t len)
{
#ifdef FEP_TABLES_FAR
    size_t i, j;

    for (i = 0; i < kana_tab_len; i++) {
        const kana_entry __far *entry = &kana_tab[i];

        if (len < (size_t)entry->len) continue;
        for (j = 0; j < (size_t)entry->len; j++) {
            if (reading[j] != entry->text[j]) break;
        }
        if (j == (size_t)entry->len) {
            return entry->len;
        }
    }
    return 0;
#else
    size_t i;

    for (i = 0; i < sizeof KANA_WORDS / sizeof KANA_WORDS[0]; i++) {
        if (len >= KANA_WORDS[i].len &&
            memcmp(reading, KANA_WORDS[i].text,
                   KANA_WORDS[i].len * sizeof(fep_char)) == 0) {
            return KANA_WORDS[i].len;
        }
    }
    return 0;
#endif
}
