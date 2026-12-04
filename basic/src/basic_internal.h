/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BASIC_INTERNAL_H
#define BASIC_INTERNAL_H

const unsigned char __far *basic_prog_base(void);
unsigned char __far *basic_near_far(void *pointer);
void basic_prog_store(unsigned int number, const unsigned char *body, int length);
void basic_load(const unsigned char *tokens);
void basic_clear_vars(void);
void core_list(void);
int core_run(void);
int core_run_from(unsigned int line);
void out_str(const char *s);
void out_num(int value);
void out_unum(unsigned int value);
void out_hex(unsigned int value);

#endif
