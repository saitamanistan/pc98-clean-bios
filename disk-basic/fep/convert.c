/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Vendored from saitamanistan/fep-core (src/core, branch
 * feat/16bit-jis-units) for the DISK-BASIC resident FEP engine.
 * Local adaptations are marked "DOS front-end addition" or adjusted
 * include paths; everything else is the upstream source unchanged.
 */
#include "convert.h"

static size_t min_size(size_t a, size_t b)
{
    return a < b ? a : b;
}

static fep_bunsetsu_span lookahead_impl(const fep_dict *dict,
                                        const fep_char *reading, size_t len,
                                        bool require_second)
{
    fep_bunsetsu_span best;
    size_t max_first;
    size_t first;

    best.first_len = 0;
    best.lookahead_len = 0;
    best.matched = false;

    if (len == 0) {
        return best;
    }

    max_first = min_size(len, FEP_BUNSETSU_MAX_READING);
    if (require_second && max_first == len) {
        max_first = len - 1;
    }
    for (first = 1; first <= max_first; first++) {
        size_t max_second;
        size_t second;
        size_t best_second = 0;
        size_t total;

        if (!dict->contains(dict->ctx, reading, first)) {
            continue;
        }

        max_second = min_size(len - first, FEP_BUNSETSU_MAX_READING);
        for (second = max_second; second > 0; second--) {
            if (dict->contains(dict->ctx, reading + first, second)) {
                best_second = second;
                break;
            }
        }

        if (require_second && best_second == 0) {
            continue;
        }

        total = first + best_second;
        if (!best.matched ||
            total > best.first_len + best.lookahead_len ||
            (total == best.first_len + best.lookahead_len &&
             first > best.first_len)) {
            best.first_len = first;
            best.lookahead_len = best_second;
            best.matched = true;
        }
    }

    if (!best.matched) {
        best.first_len = 1;
        best.lookahead_len = 0;
    }
    return best;
}

fep_bunsetsu_span fep_bunsetsu_lookahead(const fep_dict *dict,
                                         const fep_char *reading, size_t len)
{
    return lookahead_impl(dict, reading, len, false);
}

fep_bunsetsu_span fep_bunsetsu_lookahead_split(const fep_dict *dict,
                                               const fep_char *reading,
                                               size_t len)
{
    return lookahead_impl(dict, reading, len, true);
}
