/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Vendored from saitamanistan/fep-core (src/core, branch
 * feat/16bit-jis-units) for the DISK-BASIC resident FEP engine.
 * Local adaptations are marked "DOS front-end addition" or adjusted
 * include paths; everything else is the upstream source unchanged.
 */
#ifndef FEP_ROMAJI_H
#define FEP_ROMAJI_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "fep_types.h"

/* Longest romaji sequence we need to buffer ("xtsu", "ltsu", ...). */
#define ROMAJI_PENDING_MAX 7

typedef struct {
    char pending[ROMAJI_PENDING_MAX + 1];
    uint8_t pending_len;
} romaji_state;

#ifdef FEP_TABLES_FAR
/* DOS front-end addition: in the FEP_TABLES_FAR build the romaji
 * table lives in the resident block (fep_tables.c); the front end
 * publishes it here before the first conversion. */
void romaji_set_table(const void __far *tab, size_t len);
#endif

void romaji_init(romaji_state *st);

/* Feed one lowercase ASCII letter. Writes up to `cap` kana code points and
 * returns how many were written. State advances even when cap is smaller than
 * the number of kana produced. */
/* DOS front-end addition: out is far (see fep_types.h, FEP_FAR). */
size_t romaji_feed(romaji_state *st, char c, fep_char __far *out, size_t cap);

/* Flush an unfinished sequence (e.g. "n" -> ん, "k" -> 'k'). */
size_t romaji_flush(romaji_state *st, fep_char __far *out, size_t cap);

/* Pending romaji shown at the end of the input line ("" when empty). */
const char *romaji_pending(const romaji_state *st);

/* True when `s` is a prefix of some romaji sequence, or an exact sequence.
 * Used to decide whether an uppercase letter + next lowercase forms kana. */
bool romaji_is_prefix(const char *s);

#endif /* FEP_ROMAJI_H */
