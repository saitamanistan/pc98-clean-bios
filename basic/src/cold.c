/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Cold-path far-call segment for BASIC (mapped at F800:4000..7FEF).
   Place infrequently used __far routines here when E800h (64 KiB) fills. */
#include <stdint.h>

const char __attribute__((used)) basic_cold_sig[8] = "PC98CLD1";
