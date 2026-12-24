/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Vendored from saitamanistan/fep-core (src/core, branch
 * feat/16bit-jis-units) for the DISK-BASIC resident FEP engine.
 * Local adaptations are marked "DOS front-end addition" or adjusted
 * include paths; everything else is the upstream source unchanged.
 */
#ifndef FEP_GRAMMAR_H
#define FEP_GRAMMAR_H

#include <stdbool.h>
#include <stddef.h>

#include "fep_types.h"

/* Small, deliberately partial Japanese grammar table.
 *
 * This is not a morphological analyser. It encodes only the categories the
 * converter needs to decide where a bunsetsu can end:
 *   - particles and their kind (case / topic / final)
 *   - auxiliaries and the form they attach to
 *   - words normally written in kana (たい, ない, ...)
 */

typedef enum {
    FEP_PARTICLE_NONE = 0,
    FEP_PARTICLE_CASE,  /* が を に で と へ から まで より の */
    FEP_PARTICLE_TOPIC, /* は も こそ さえ しか */
    FEP_PARTICLE_FINAL  /* か ね よ な わ ぞ ぜ */
} fep_particle_kind;

typedef enum {
    FEP_ATTACH_NONE = 0,
    FEP_ATTACH_RENYOU,  /* 連用形: ます たい た て ... */
    FEP_ATTACH_MIZEN,   /* 未然形: ない ぬ ... */
    FEP_ATTACH_TAIGEN,  /* 体言・終止: です だ */
    FEP_ATTACH_SHUSHI   /* 終止形: でしょう らしい */
} fep_attach;

fep_particle_kind grammar_particle_kind(fep_char c);
bool grammar_is_particle(fep_char c);

/* True when the particle can follow a noun to form one bunsetsu. Final
 * particles (か, ね, よ) end a clause, so they do not glue to the previous
 * word for conversion purposes. */
bool grammar_particle_attaches(fep_char c);

/* Longest matching auxiliary at the start of `reading`; 0 when none. */
/* DOS front-end addition: kind is far (see fep_types.h, FEP_FAR). */
size_t grammar_auxiliary(const fep_char *reading, size_t len,
                         fep_attach __far *kind);

/* Longest matching kana-preferred word (たい, ない, ...); 0 when none. */
size_t grammar_kana_word(const fep_char *reading, size_t len);

/* DOS front-end addition: in the FEP_TABLES_FAR build the grammar
 * tables live in the reserved block (fep_tables.c, with the romaji
 * table); the front end publishes them here before the first
 * conversion. */
#ifdef FEP_TABLES_FAR
void grammar_set_aux_table(const void __far *tab, size_t len);
void grammar_set_kana_table(const void __far *tab, size_t len);
#endif

/* DOS front-end addition: in the FEP_TABLES_FAR build the grammar
 * tables live in the reserved block (fep_tables.c, with the romaji
 * table); the front end publishes them here before the first
 * conversion. */
#ifdef FEP_TABLES_FAR
void grammar_set_aux_table(const void __far *tab, size_t len);
void grammar_set_kana_table(const void __far *tab, size_t len);
#endif

#endif /* FEP_GRAMMAR_H */
