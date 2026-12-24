/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Vendored from saitamanistan/fep-core (src/core, branch
 * feat/16bit-jis-units) for the DISK-BASIC resident FEP engine.
 * Local adaptations are marked "DOS front-end addition" or adjusted
 * include paths; everything else is the upstream source unchanged.
 */
#ifndef FEP_CONVERT_H
#define FEP_CONVERT_H

#include <stdbool.h>
#include <stddef.h>

#include "dict.h"
#include "fep_types.h"

/* Longest reading we will probe. Keeps the two-span lookahead cheap enough
 * for a file-backed dictionary later. */
#define FEP_BUNSETSU_MAX_READING 32

typedef struct {
    size_t first_len;     /* conversion target, in characters */
    size_t lookahead_len; /* second span; lookahead only, may be 0 */
    bool matched;         /* false when no dictionary key starts at 0 */
} fep_bunsetsu_span;

/* Two-bunsetsu longest-match lookahead.
 *
 * Enumerates every dictionary key starting at 0 (first span), pairs it with
 * the longest key immediately after it (second span), and keeps the pair with
 * the greatest total length. Ties prefer the longer first span. The caller
 * converts only `first_len`; `lookahead_len` is context for boundary choice.
 *
 * If nothing matches, returns {1, 0, false} (or {0, 0, false} for empty input). */
fep_bunsetsu_span fep_bunsetsu_lookahead(const fep_dict *dict,
                                         const fep_char *reading, size_t len);

/* Same, but requires a non-empty second span. Lets callers prefer a split
 * (e.g. きょう+は) over a single equally long key (きょうは). */
fep_bunsetsu_span fep_bunsetsu_lookahead_split(const fep_dict *dict,
                                               const fep_char *reading,
                                               size_t len);

#endif /* FEP_CONVERT_H */
