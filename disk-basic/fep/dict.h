/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Vendored from saitamanistan/fep-core (src/core, branch
 * feat/16bit-jis-units) for the DISK-BASIC resident FEP engine.
 * Local adaptations are marked "DOS front-end addition" or adjusted
 * include paths; everything else is the upstream source unchanged.
 */
#ifndef FEP_DICT_H
#define FEP_DICT_H

#include <stdbool.h>
#include <stddef.h>

#include "fep_types.h"

/* Minimal dictionary interface used by the conversion core.
 *
 * `contains` reports whether `reading[0..len)` is a dictionary key.
 *
 * `candidate_at` returns the index-th candidate for a key, or NULL when the
 * key is missing or the index is past the end. The returned pointer is owned
 * by the dictionary and stays valid until the next dictionary call; the core
 * copies it immediately. A disk-backed adapter can return a pointer into its
 * block buffer.
 */
typedef struct {
    /* DOS front-end addition: reading/out_len are far (see
     * fep_types.h, FEP_FAR). */
    bool (*contains)(void *ctx, const fep_char __far *reading, size_t len);
    const fep_char *(*candidate_at)(void *ctx, const fep_char __far *reading,
                                    size_t len, size_t index,
                                    size_t __far *out_len);
    void *ctx;
} fep_dict;

#endif /* FEP_DICT_H */
