/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Resident gate to the cold-bank tokenizer (bank 7, F800:402Ch).
   The tokenizer moved out of the resident bank so the INT C4h
   callback dispatcher fits; callers keep the original signature. */
#include "basic_internal.h"
#include "tokenizer.h"

extern const unsigned char kwtab[];
extern const unsigned char functab[];
void ow_cold_tokenize(struct BasicTokenizeReq *req);

#ifdef __WATCOMC__
#pragma aux ow_cold_tokenize = \
    "db 9Ah, 2Ch, 40h, 00h, 0F8h" \
    parm [ax] \
    modify [bx cx dx si di];
#endif

int basic_tokenize(const char *s, unsigned char *out, int cap)
{
    struct BasicTokenizeReq req;
    req.source = s;
    req.out = out;
    req.capacity = cap;
    req.kwtab = (const unsigned char __far *)basic_near_far((void *)kwtab);
    req.functab = (const unsigned char __far *)basic_near_far((void *)functab);
    req.result = -1;
    ow_cold_tokenize(&req);
    return req.result;
}
