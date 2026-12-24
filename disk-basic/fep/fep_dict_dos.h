/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Resident dictionary adapter for the DISK-BASIC FEP engine
 * (Issue #307): binds the vendored fep-core core to the .fepd
 * dictionary file (M26FEP.DIC) on the boot FDI.
 */
#ifndef FEP_DICT_DOS_H
#define FEP_DICT_DOS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "dict.h"

/* Point the adapter at the reserved block's dictionary areas
 * (first-byte index and block cache) before fepd_open. */
void fepd_set_buffers(uint16_t blkseg, uint16_t index_off,
                      uint16_t cache_off, uint16_t cache_size);

/* Find M26FEP.DIC on the active drive, validate its header and
 * load the first-byte index into the reserved block.
 * Returns 0 on success. */
int fepd_open(void);

/* fep_dict callbacks (see dict.h). */
bool fepd_contains(void *ctx, const fep_char __far *reading, size_t len);
const fep_char *fepd_candidate_at(void *ctx, const fep_char __far *reading,
                                  size_t len, size_t index,
                                  size_t __far *out_len);

/* One 1024-byte sector read through INT 1Bh AH=56h (fep_disk.asm).
 * The device byte follows the active drive cell 0060:152Bh. */
int fep_disk_read(uint16_t cyl, uint16_t head, uint16_t sec,
                  uint16_t buf_seg, uint16_t buf_off);

#endif /* FEP_DICT_DOS_H */
