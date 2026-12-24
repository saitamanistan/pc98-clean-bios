/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The romaji conversion table for the FEP_TABLES_FAR build of the
 * vendored romaji.c (Issue #307).  This file is linked into the
 * reserved-block image (with fepblk.asm) so the table bytes live
 * below the interpreter top; romaji.c reaches it through
 * romaji_set_table.  The entries are the table from the vendored
 * romaji.c, unchanged; the entry layout matches romaji_entry
 * there (a block-relative seq offset in this link, kana units,
 * kana count).
 */
#include <stddef.h>
#include <stdint.h>

#include "fep_types.h"
#include "grammar.h"

typedef struct {
    fep_char kana[2];
    char seq[5];
    uint8_t kana_len;
} fep_romaji_entry;

const fep_romaji_entry fep_romaji_table[] = {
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

const uint16_t fep_romaji_table_len_v =
    (uint16_t)(sizeof fep_romaji_table / sizeof fep_romaji_table[0]);

/* Grammar tables for the FEP_TABLES_FAR build: the auxiliaries of
 * grammar.c and the kana-preferred words of grammar_kana.c.  The
 * entry layouts match aux_entry in grammar.c and kana_entry in
 * grammar_kana.c; the front end publishes the tables through
 * grammar_set_aux_table / grammar_set_kana_table, as with the
 * romaji table above.  The entries are the tables from the
 * vendored grammar.c / grammar_kana.c, unchanged. */

typedef struct {
    fep_char text[4];
    size_t len;
    fep_attach kind;
} fep_aux_entry;

const fep_aux_entry fep_grammar_aux_table[] = {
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

const uint16_t fep_grammar_aux_table_len_v =
    (uint16_t)(sizeof fep_grammar_aux_table / sizeof fep_grammar_aux_table[0]);

typedef struct {
    fep_char text[4];
    size_t len;
} fep_kana_entry;

const fep_kana_entry fep_grammar_kana_table[] = {
    {{FEP_HIRA(0x305F), FEP_HIRA(0x3044)}, 2},                    /* たい */
    {{FEP_HIRA(0x305F), FEP_HIRA(0x304F)}, 2},                    /* たく */
    {{FEP_HIRA(0x305F), FEP_HIRA(0x304B), FEP_HIRA(0x3063), FEP_HIRA(0x305F)}, 4},    /* たかった */
    {{FEP_HIRA(0x306A), FEP_HIRA(0x3044)}, 2},                    /* ない */
    {{FEP_HIRA(0x306A), FEP_HIRA(0x304F)}, 2},                    /* なく */
    {{FEP_HIRA(0x306A), FEP_HIRA(0x304B), FEP_HIRA(0x3063), FEP_HIRA(0x305F)}, 4},    /* なかった */
    {{FEP_HIRA(0x3067), FEP_HIRA(0x3057), FEP_HIRA(0x3087), FEP_HIRA(0x3046)}, 4},    /* でしょう */
};

const uint16_t fep_grammar_kana_table_len_v =
    (uint16_t)(sizeof fep_grammar_kana_table / sizeof fep_grammar_kana_table[0]);
