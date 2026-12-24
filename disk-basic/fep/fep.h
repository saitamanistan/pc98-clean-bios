/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Vendored from saitamanistan/fep-core (src/core, branch
 * feat/16bit-jis-units) for the DISK-BASIC resident FEP engine.
 * Local adaptations are marked "DOS front-end addition" or adjusted
 * include paths; everything else is the upstream source unchanged.
 */
#ifndef FEP_FEP_H
#define FEP_FEP_H

#include <stdbool.h>
#include <stddef.h>

#include "dict.h"
#include "fep_types.h"
#include "romaji.h"

typedef enum {
    FEP_OFF = 0,
    FEP_IDLE,
    FEP_INPUT,
    FEP_CONVERT,
    FEP_CANDIDATE
} fep_state;

typedef enum {
    FEP_KEY_CHAR,
    FEP_KEY_SPACE,
    FEP_KEY_ENTER,
    FEP_KEY_ESC,
    FEP_KEY_BACKSPACE,
    FEP_KEY_TOGGLE,
    FEP_KEY_LEFT,
    FEP_KEY_RIGHT,
    FEP_KEY_ASCII_TOGGLE,
    /* DOS front-end addition (vendored copy only): previous candidate,
     * for the traditional layout's UP key.  The host engine cycles
     * forward only. */
    FEP_KEY_PREV
} fep_key_type;

typedef struct {
    fep_key_type type;
    char ch; /* used by FEP_KEY_CHAR */
} fep_key;

/* The 16-bit build also trims the candidate width: the longest
 * dictionary candidate is 26 Shift-JIS bytes (13 kanji); with an
 * okurigana suffix or a trailing particle the widest composition
 * is 15 units, so 16 units lose nothing the dictionary can
 * offer.  (DOS front-end addition: trimmed from 24 to 16 to fit
 * the resident frame; see the Stage-2 layout notes.) */
#ifdef FEP_CHAR_16BIT
#define FEP_CANDIDATE_MAX_CHARS 16
#else
#define FEP_CANDIDATE_MAX_CHARS 32
#endif
/* The 16-bit build trims the candidate list to fit the DOS resident
 * budget; the host build keeps 24. */
#ifdef FEP_CHAR_16BIT
#define FEP_CANDIDATE_LIST_MAX 12
#else
#define FEP_CANDIDATE_LIST_MAX 24
#endif
/* The romaji table's longest sequence is 4 chars; the 16-bit build
 * sizes the per-kana text store to exactly that plus the NUL. */
#ifdef FEP_CHAR_16BIT
#define FEP_ROMAJI_TEXT_MAX 5
#else
#define FEP_ROMAJI_TEXT_MAX 8
#endif

typedef struct {
    fep_char committed[FEP_INPUT_MAX_CHARS];
    size_t committed_len;
} fep_result;

typedef struct {
    const fep_dict *dict;
    fep_state state;
    fep_char input[FEP_INPUT_MAX_CHARS];
    size_t input_len;
    /* Keystrokes that produced each input character (for 英字 candidates). */
    char romaji_text[FEP_INPUT_MAX_CHARS][FEP_ROMAJI_TEXT_MAX];
    uint8_t romaji_text_len[FEP_INPUT_MAX_CHARS];
    char pending_text[FEP_ROMAJI_TEXT_MAX];
    uint8_t pending_text_len;
    char pending_upper; /* unused */
    bool ascii_run;
    bool span_ascii;
    fep_char ascii_key[FEP_INPUT_MAX_CHARS];
    size_t ascii_key_len;
    romaji_state romaji;
    size_t convert_len;
    size_t lookahead_len;
    size_t span_first;
    size_t span_second;
    bool prefer_okurigana;
    bool kana_first;
    bool ascii_mode;
    bool has_candidate;
    fep_char candidate[FEP_CANDIDATE_MAX_CHARS];
    size_t candidate_len;
    /* candidate cycling */
#ifdef FEP_CHAR_16BIT
    /* DOS front-end addition: the candidate rows live in the
     * reserved block (far), published by fep_set_candidates()
     * after fep_init; only the far pointer is kept here, which
     * takes the rows out of the resident frame's BSS. */
    fep_char (__far *candidates)[FEP_CANDIDATE_MAX_CHARS];
#else
    fep_char candidates[FEP_CANDIDATE_LIST_MAX][FEP_CANDIDATE_MAX_CHARS];
#endif
    size_t candidate_lengths[FEP_CANDIDATE_LIST_MAX];
    size_t candidate_count;
    size_t candidate_index;
} fep;

void fep_init(fep *f, const fep_dict *dict);
/* DOS front-end addition: out is far (see fep_types.h, FEP_FAR). */
void fep_handle_key(fep *f, fep_key key, fep_result __far *out);

/* Read-only snapshot for the front end (FEPIN). The pointers alias the engine
 * state and stay valid until the next fep_handle_key call. */
typedef struct {
    fep_state state;
    bool ascii_mode;
    const fep_char *input;
    size_t input_len;
    size_t convert_len;
    size_t lookahead_len;
    size_t span_first;
    size_t span_second;
    bool prefer_okurigana;
    const fep_char *candidate;
    size_t candidate_len;
#ifdef FEP_CHAR_16BIT
    const fep_char (__far *candidates)[FEP_CANDIDATE_MAX_CHARS];
#else
    const fep_char (*candidates)[FEP_CANDIDATE_MAX_CHARS];
#endif
    const size_t *candidate_lengths;
    size_t candidate_count;
    size_t candidate_index;
    const char *romaji_pending;
} fep_view;

/* DOS front-end addition: view is far (see fep_types.h, FEP_FAR). */
void fep_view_get(const fep *f, fep_view __far *view);

#endif /* FEP_FEP_H */
