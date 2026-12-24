/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Vendored from saitamanistan/fep-core (src/core, branch
 * feat/16bit-jis-units) for the DISK-BASIC resident FEP engine.
 * Local adaptations are marked "DOS front-end addition" or adjusted
 * include paths; everything else is the upstream source unchanged.
 */
#include "grammar.h"

#include <string.h>

typedef struct {
    fep_char text[4];
    size_t len;
    fep_attach kind;
} aux_entry;

#define AUX(...)                                                              \
    {                                                                         \
        {__VA_ARGS__},                                                        \
    }

/* Readings, not surfaces. ました/ません/でした are listed before ます/です so
 * the longest match wins. */
/* DOS front-end adaptation (vendored copy only): the grammar
 * tables are deliberately NOT const.  In the DOS build they must
 * land in the _DATA segment, separate from CONST2, so the engine
 * image layout (fep_layout.py) can place them in a different
 * frame hole than the other constant data.  Nothing writes them. */
#ifndef FEP_TABLES_FAR
static aux_entry AUXILIARIES[] = {
    {{FEP_HIRA(0x307E), FEP_HIRA(0x3057), FEP_HIRA(0x305F)}, 3, FEP_ATTACH_RENYOU},  /* ました */
    {{FEP_HIRA(0x307E), FEP_HIRA(0x305B), FEP_HIRA(0x3093)}, 3, FEP_ATTACH_RENYOU},  /* ません */
    {{FEP_HIRA(0x3067), FEP_HIRA(0x3057), FEP_HIRA(0x305F)}, 3, FEP_ATTACH_TAIGEN},  /* でした */
    {{FEP_HIRA(0x3067), FEP_HIRA(0x3057), FEP_HIRA(0x3087), FEP_HIRA(0x3046)}, 4, FEP_ATTACH_SHUSHI}, /* でしょう */
    {{FEP_HIRA(0x307E), FEP_HIRA(0x3059)}, 2, FEP_ATTACH_RENYOU},          /* ます */
    {{FEP_HIRA(0x3067), FEP_HIRA(0x3059)}, 2, FEP_ATTACH_TAIGEN},          /* です */
    {{FEP_HIRA(0x3060)}, 1, FEP_ATTACH_TAIGEN},                  /* だ */
    {{FEP_HIRA(0x3067)}, 1, FEP_ATTACH_RENYOU},                  /* で */
    {{FEP_HIRA(0x305F)}, 1, FEP_ATTACH_RENYOU},                  /* た */
    {{FEP_HIRA(0x3066)}, 1, FEP_ATTACH_RENYOU},                  /* て */
    {{FEP_HIRA(0x305F), FEP_HIRA(0x3044)}, 2, FEP_ATTACH_RENYOU},          /* たい */
    {{FEP_HIRA(0x305F), FEP_HIRA(0x304F)}, 2, FEP_ATTACH_RENYOU},          /* たく */
    {{FEP_HIRA(0x305F), FEP_HIRA(0x304B), FEP_HIRA(0x3063), FEP_HIRA(0x305F)}, 4, FEP_ATTACH_RENYOU}, /* たかった */
    {{FEP_HIRA(0x306A), FEP_HIRA(0x3044)}, 2, FEP_ATTACH_MIZEN},           /* ない */
    {{FEP_HIRA(0x306A), FEP_HIRA(0x304F)}, 2, FEP_ATTACH_MIZEN},           /* なく */
    {{FEP_HIRA(0x306A), FEP_HIRA(0x304B), FEP_HIRA(0x3063), FEP_HIRA(0x305F)}, 4, FEP_ATTACH_MIZEN}, /* なかった */
};


#endif

#ifdef FEP_TABLES_FAR
static const aux_entry __far *aux_tab;
static size_t aux_tab_len;

void grammar_set_aux_table(const void __far *tab, size_t len)
{
    aux_tab = (const aux_entry __far *)tab;
    aux_tab_len = len;
}
#endif

fep_particle_kind grammar_particle_kind(fep_char c)
{
    switch (c) {
    case FEP_HIRA(0x304C): /* が */
    case FEP_HIRA(0x3092): /* を */
    case FEP_HIRA(0x306B): /* に */
    case FEP_HIRA(0x3067): /* で */
    case FEP_HIRA(0x3068): /* と */
    case FEP_HIRA(0x3078): /* へ */
    case FEP_HIRA(0x306E): /* の */
        return FEP_PARTICLE_CASE;
    case FEP_HIRA(0x306F): /* は */
    case FEP_HIRA(0x3082): /* も */
        return FEP_PARTICLE_TOPIC;
    case FEP_HIRA(0x304B): /* か */
    case FEP_HIRA(0x306D): /* ね */
    case FEP_HIRA(0x3088): /* よ */
    case FEP_HIRA(0x306A): /* な */
        return FEP_PARTICLE_FINAL;
    default:
        return FEP_PARTICLE_NONE;
    }
}

bool grammar_is_particle(fep_char c)
{
    return grammar_particle_kind(c) != FEP_PARTICLE_NONE;
}

bool grammar_particle_attaches(fep_char c)
{
    fep_particle_kind kind = grammar_particle_kind(c);

    return kind == FEP_PARTICLE_CASE || kind == FEP_PARTICLE_TOPIC;
}

size_t grammar_auxiliary(const fep_char *reading, size_t len,
                         fep_attach __far *kind)
{
#ifdef FEP_TABLES_FAR
    size_t i, j;

    for (i = 0; i < aux_tab_len; i++) {
        const aux_entry __far *entry = &aux_tab[i];

        if (len < (size_t)entry->len) continue;
        for (j = 0; j < (size_t)entry->len; j++) {
            if (reading[j] != entry->text[j]) break;
        }
        if (j == (size_t)entry->len) {
            if (kind != NULL) {
                *kind = entry->kind;
            }
            return entry->len;
        }
    }
    return 0;
#else
    size_t i;

    for (i = 0; i < sizeof AUXILIARIES / sizeof AUXILIARIES[0]; i++) {
        const aux_entry *entry = &AUXILIARIES[i];

        if (len >= entry->len &&
            memcmp(reading, entry->text,
                   entry->len * sizeof(fep_char)) == 0) {
            if (kind != NULL) {
                *kind = entry->kind;
            }
            return entry->len;
        }
    }
    return 0;
#endif
}

