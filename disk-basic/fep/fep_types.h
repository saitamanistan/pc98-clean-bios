/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Vendored from saitamanistan/fep-core (src/core, branch
 * feat/16bit-jis-units) for the DISK-BASIC resident FEP engine.
 * Local adaptations are marked "DOS front-end addition" or adjusted
 * include paths; everything else is the upstream source unchanged.
 */
#ifndef FEP_TYPES_H
#define FEP_TYPES_H

#include <stdint.h>

/* Character unit selection.
 *
 * The default (host) build stores one Unicode scalar value per buffer
 * slot in a uint32_t, with UTF-8 only at the host I/O boundary.
 *
 * Defining FEP_CHAR_16BIT selects the DOS build: one JIS X 0208 code
 * unit per slot in a uint16_t, the two JIS bytes packed as
 * (first byte << 8) | second byte, so U+3042 is 0x2422.
 *
 * ASCII characters keep their byte value (0x00..0x7F) in both
 * encodings, so character counts, lengths and ASCII handling are
 * identical; only the values of non-ASCII characters change.
 */
#ifdef FEP_CHAR_16BIT
typedef uint16_t fep_char;

#define FEP_CHAR_MAX 0x7E7Eu
#define FEP_CHAR_REPLACEMENT 0x222Eu /* geta mark */
#else
typedef uint32_t fep_char;

#define FEP_CHAR_MAX 0x10FFFFu
#define FEP_CHAR_REPLACEMENT 0xFFFDu
#endif

/* A hiragana literal in the selected encoding. The argument is the
 * Unicode code point. JIS X 0208 row 4 lists the hiragana in Unicode
 * order, so the 16-bit value is a fixed offset from U+3041. The last
 * three code points (U+3094..U+3096) land on their JIS X 0213 row-4
 * positions; they are outside JIS X 0208 proper. */
#ifdef FEP_CHAR_16BIT
#define FEP_HIRA(u) ((fep_char)((u) - 0x3041u + 0x2421u))
#else
#define FEP_HIRA(u) ((fep_char)(u))
#endif

/* Hiragana-to-katakana distance in the selected encoding: Unicode
 * katakana sit 0x60 above the hiragana, JIS katakana one row (0x100)
 * above. */
#ifdef FEP_CHAR_16BIT
#define FEP_KATA_OFFSET 0x0100
#else
#define FEP_KATA_OFFSET 0x60
#endif

/* Punctuation the engine produces, in the selected encoding. */
#ifdef FEP_CHAR_16BIT
#define FEP_CH_TOUTEN 0x2122   /* touten */
#define FEP_CH_KUTEN 0x2123    /* kuten */
#define FEP_CH_QUESTION 0x2129 /* fullwidth question mark */
#define FEP_CH_EXCLAIM 0x212A  /* fullwidth exclamation mark */
#define FEP_CH_CHOON 0x213C    /* prolonged sound mark */
#else
#define FEP_CH_TOUTEN 0x3001   /* touten */
#define FEP_CH_KUTEN 0x3002    /* kuten */
#define FEP_CH_QUESTION 0xFF1F /* fullwidth question mark */
#define FEP_CH_EXCLAIM 0xFF01  /* fullwidth exclamation mark */
#define FEP_CH_CHOON 0x30FC    /* prolonged sound mark */
#endif

/* Maximum unconverted input, in characters. */
/* DOS front-end addition: the resident gate is called on the
 * interpreter's stack (SS != DS), so a near pointer cannot
 * designate a stack object across a function call.  Parameters
 * that may point at a caller's stack object are far pointers in
 * this build; FEP_FAR(p) forms the far pointer for a stack
 * object (near pointers to statics convert implicitly with DS,
 * which is where statics live).  fep_ss() is in fep_disk.asm. */
uint16_t fep_ss(void);
#define FEP_FAR(p) ((void __far *)(((uint32_t)fep_ss() << 16) | \
                                   (uint16_t)(uintptr_t)(p)))

/* DOS front-end addition: 48 in this build (upstream 64) -- a
 * preedit longer than 48 kana units cannot occur on a 128-column
 * BASIC line in practice, and the trim fits the resident frame. */
#define FEP_INPUT_MAX_CHARS 48

#endif /* FEP_TYPES_H */
