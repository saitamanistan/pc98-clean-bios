/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The .fepd dictionary adapter (Issue #307), following the format
 * in fep-core's docs/DICTIONARY.md: a 32-byte header, a resident
 * first-byte index (256 x 4 bytes, kept in the reserved block), a
 * block index on disk, and front-coded blocks whose entry count
 * the header records.  One block is cached in the reserved block;
 * the block that a lookup locates is remembered by its encoded
 * key, so the repeated candidate_at calls for one reading hit
 * the cache.  The file's cluster chain is resolved once at open
 * (one FAT read) into a 32-entry table, so random access never
 * walks the FAT again.
 *
 * File access is random-access over the resident's FDI layout
 * (disk-basic/SPEC.md): directory and FAT live on cylinder 35,
 * a file is a chain of 4096-byte clusters (FAT byte = next cluster,
 * 0xC1..0xCF = last cluster with the used-sector count).  Sector
 * reads go through fep_disk_read (INT 1Bh) and are staged in the
 * resident's sector scratch at 0060:2400h, which is free while the
 * editor is active.  Candidates are transcoded from Shift-JIS to
 * JIS X 0208 units on the way out, as the 16-bit dictionary
 * contract requires.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "fep_dict_dos.h"
#include "fep.h"

#define SECTOR_SCRATCH 0x00602400UL /* 0060:2400h, resident scratch */
#define DIR_CYL 35
#define FAT_SECTOR 3

typedef struct {
    uint16_t lo, hi;
} pos32;

static uint16_t g_seg;       /* reserved-block segment */
static uint16_t g_idx_off;   /* block offset: first-byte index */
static uint16_t g_cache_off; /* block offset: block cache */
static uint16_t g_cache_size;

static uint16_t d_start;     /* dictionary start cluster, 0 = none */
static uint16_t d_blocks;    /* .fepd block count */
static pos32 d_bidx;         /* block_index_offset */
static pos32 d_size;         /* file_size */
static uint16_t d_ncl;       /* number of 4 KiB slots (max 156) */
static uint16_t d_cache_blk; /* block held in the cache, -1 = none */
static uint16_t d_cache_len;
static uint8_t d_cache_key[16];
static uint8_t d_cache_keylen;
static fep_char d_stage[FEP_CANDIDATE_MAX_CHARS];
static uint8_t d_ent[24];    /* block-index entry staging */
static uint8_t d_hdr[32];    /* .fepd header staging */

static uint16_t rd16(const uint8_t *b, int off)
{
    return (uint16_t)(b[off] | ((uint16_t)b[off + 1] << 8));
}

static pos32 pos_add(pos32 p, uint16_t n)
{
    pos32 r;
    r.lo = (uint16_t)(p.lo + n);
    r.hi = (uint16_t)(p.hi + (r.lo < p.lo ? 1 : 0));
    return r;
}

static uint16_t pos_cluster(pos32 p)
{
    return (uint16_t)((p.hi << 4) | (p.lo >> 12));
}

static uint8_t blk_r8(uint16_t off)
{
    return *(uint8_t __far *)(((uint32_t)g_seg << 16) | off);
}

static uint16_t blk_r16(uint16_t off)
{
    return *(uint16_t __far *)(((uint32_t)g_seg << 16) | off);
}

static uint8_t cache_r8(uint16_t off)
{
    return blk_r8((uint16_t)(g_cache_off + off));
}

static uint8_t scratch_r8(uint16_t off)
{
    return *(uint8_t __far *)(SECTOR_SCRATCH + off);
}

/* ---- byte reads over the resolved chain ------------------------- */

/* Map logical 4 KiB dictionary slot (0..155) to the physical CHS
 * layout written by mkfdi.py across cylinders 36..76 (both heads,
 * all 8 sectors per track, avoiding FEPENG/FEPBLK on cyl 36..43 H=0 R=1..4).
 * Uses DGROUP statics rather than stack out-pointers because SS != DS. */
static uint16_t s_cyl, s_head, s_sec;

static void dict_slot_chs(uint16_t slot)
{
    if (slot < 32) {
        s_cyl = (uint16_t)(45 + slot);
        s_head = 0;
        s_sec = 1;
    } else if (slot < 73) {
        s_cyl = (uint16_t)(36 + (slot - 32));
        s_head = 0;
        s_sec = 5;
    } else if (slot < 114) {
        s_cyl = (uint16_t)(36 + (slot - 73));
        s_head = 1;
        s_sec = 1;
    } else {
        s_cyl = (uint16_t)(36 + (slot - 114));
        s_head = 1;
        s_sec = 5;
    }
}

static int read_bytes(pos32 pos, void __far *dst, uint16_t len)
{
    uint8_t __far *d = (uint8_t __far *)dst;

    while (len > 0) {
        uint16_t secoff = (uint16_t)(pos.lo & 0x3FF);
        uint16_t chunk = (uint16_t)(1024 - secoff);
        uint16_t ci = pos_cluster(pos);
        uint16_t i;

        if (chunk > len)
            chunk = len;
        if (ci >= d_ncl)
            return -1;
        dict_slot_chs(ci);
        if (fep_disk_read(s_cyl, s_head,
                          (uint16_t)(s_sec + ((pos.lo >> 10) & 3)),
                          0x0060, 0x2400) != 0)
            return -1;
        for (i = 0; i < chunk; i++)
            d[i] = scratch_r8((uint16_t)(secoff + i));
        d += chunk;
        pos = pos_add(pos, chunk);
        len = (uint16_t)(len - chunk);
    }
    return 0;
}

/* ---- opening ------------------------------------------------------ */

static int find_dict(void)
{
    static const char name[9] = { 'M', '2', '6', 'F', 'E', 'P',
                                  'D', 'I', 'C' };
    uint16_t r, e, i;

    for (r = 1; r <= 2; r++) {
        if (fep_disk_read(DIR_CYL, 0, r, 0x0060, 0x2400) != 0)
            return -1;
        for (e = 0; e < 16; e++) {
            uint16_t base = (uint16_t)(e * 16);
            uint8_t b0 = scratch_r8(base);

            if (b0 == 0xFF)
                return -1; /* end of the directory */
            if (b0 == 0x00)
                continue; /* deleted entry */
            for (i = 0; i < 9; i++) {
                uint8_t c = scratch_r8((uint16_t)(base + i));
                if (c >= 'a' && c <= 'z')
                    c = (uint8_t)(c - 0x20);
                if (c != (uint8_t)name[i])
                    break;
            }
            if (i == 9) {
                d_start = scratch_r8((uint16_t)(base + 10));
                return d_start != 0 ? 0 : -1;
            }
        }
    }
    return -1;
}

void fepd_set_buffers(uint16_t blkseg, uint16_t index_off,
                      uint16_t cache_off, uint16_t cache_size)
{
    g_seg = blkseg;
    g_idx_off = index_off;
    g_cache_off = cache_off;
    g_cache_size = cache_size;
}

int fepd_open(void)
{
    pos32 p;
    uint16_t i;

    d_start = 0;
    d_cache_blk = 0xFFFF;
    d_ncl = 0;
    d_cache_keylen = 0;
    if (find_dict() != 0)
        return -1;

    /* The header sits at the start of the first cluster; read it
     * directly, before the chain exists. */
    if (fep_disk_read(d_start, 0, 1, 0x0060, 0x2400) != 0)
        return -1;
    for (i = 0; i < 32; i++)
        d_hdr[i] = scratch_r8(i);
    if (d_hdr[0] != 'F' || d_hdr[1] != 'E' || d_hdr[2] != 'P' ||
        d_hdr[3] != 'D' || d_hdr[4] != 1)
        return -1;
    d_blocks = rd16(d_hdr, 10);
    d_bidx.lo = rd16(d_hdr, 16);
    d_bidx.hi = rd16(d_hdr, 18);
    d_size.lo = rd16(d_hdr, 24);
    d_size.hi = rd16(d_hdr, 26);

    /* Validate total 4 KiB slot count (max 156 slots = 624 KiB). */
    {
        uint16_t total = (uint16_t)(pos_cluster(d_size) +
                                    ((d_size.lo & 0xFFF) != 0 ? 1 : 0));

        if (total == 0 || total > 155)
            return -1;
        d_ncl = total;
    }

    /* The first-byte index becomes resident in the reserved block. */
    p.lo = rd16(d_hdr, 12);
    p.hi = rd16(d_hdr, 14);
    if (read_bytes(p, (void __far *)(((uint32_t)g_seg << 16) | g_idx_off),
                   1024) != 0)
        return -1;
    return 0;
}

/* ---- lookup ------------------------------------------------------- */

/* Encode a reading to the 1-byte key form (DICTIONARY.md): ASCII
 * keeps its byte, a hiragana unit 0x2421..0x2476 maps to
 * 0x80 + (unit - 0x2421), the prolonged sound mark (0x213C) maps
 * to 0xD6.  Returns the key length, or -1 when unencodable. */
static int encode_key(const fep_char __far *reading, size_t len, uint8_t __far *out)
{
    size_t i;

    if (len == 0 || len > 15)
        return -1;
    for (i = 0; i < len; i++) {
        fep_char u = reading[i];
        if (u < 0x80)
            out[i] = (uint8_t)u;
        else if (u == 0x213C)
            out[i] = 0xD6;
        else if (u >= 0x2421 && u <= 0x2476)
            out[i] = (uint8_t)(0x80 + (u - 0x2421));
        else
            return -1;
    }
    return (int)len;
}

static int key_cmp(const uint8_t __far *a, uint16_t alen,
                   const uint8_t __far *b, uint16_t blen)
{
    uint16_t n = alen < blen ? alen : blen;
    uint16_t i;

    for (i = 0; i < n; i++) {
        if (a[i] != b[i])
            return a[i] < b[i] ? -1 : 1;
    }
    if (alen == blen)
        return 0;
    return alen < blen ? -1 : 1;
}

static int read_block_index(uint16_t blk, uint8_t *ent)
{
    pos32 p = d_bidx;
    uint16_t off = (uint16_t)(blk * 24);

    p = pos_add(p, off);
    return read_bytes(p, (void __far *)(void __near *)ent, 24);
}

/* Locate the block that can hold the key and cache it. */
static int load_block_for(const uint8_t __far *key, uint16_t keylen)
{
    uint16_t fb, fbc, lo, hi, best;
    pos32 bo, bo2;

    if (d_cache_blk != 0xFFFF && d_cache_keylen == keylen) {
        uint16_t i;
        int same = 1;

        /* key is far; the near memcmp would read DS:key_off, so
         * compare explicitly (the resident runs with SS != DS). */
        for (i = 0; i < keylen; i++)
            if (d_cache_key[i] != key[i])
                same = 0;
        if (same)
            return 0; /* this key located the cached block */
    }

    fb = blk_r16((uint16_t)(g_idx_off + key[0] * 4));
    fbc = blk_r16((uint16_t)(g_idx_off + key[0] * 4 + 2));
    if (fbc == 0)
        return -1;

    /* Binary search: the last block whose first key is <= target. */
    lo = fb;
    hi = (uint16_t)(fb + fbc - 1);
    best = fb;
    while (lo <= hi) {
        uint16_t mid = (uint16_t)((lo + hi) >> 1);
        int c;

        if (read_block_index(mid, d_ent) != 0)
            return -1;
        c = key_cmp(d_ent + 1, d_ent[0], key, keylen);
        if (c <= 0) {
            best = mid;
            lo = (uint16_t)(mid + 1);
        } else {
            if (mid == fb)
                break;
            hi = (uint16_t)(mid - 1);
        }
    }

    if (read_block_index(best, d_ent) != 0)
        return -1;
    bo.lo = rd16(d_ent, 16);
    bo.hi = rd16(d_ent, 18);
    if (best + 1 < d_blocks) {
        if (read_block_index((uint16_t)(best + 1), d_ent) != 0)
            return -1;
        bo2.lo = rd16(d_ent, 16);
        bo2.hi = rd16(d_ent, 18);
    } else {
        bo2 = d_size;
    }
    {
        /* The difference fits in 16 bits for any real block
         * (< 64 KiB apart in a < 128 KiB file); the cache-size
         * check below rejects anything implausible. */
        uint16_t blen = (uint16_t)(bo2.lo - bo.lo);
        if (blen == 0 || blen > g_cache_size)
            return -1;
        if (read_bytes(bo,
                       (void __far *)(((uint32_t)g_seg << 16) |
                                      g_cache_off),
                       blen) != 0)
            return -1;
        d_cache_len = blen;
    }
    d_cache_blk = best;
    {
        uint16_t i;

        for (i = 0; i < keylen; i++)
            d_cache_key[i] = key[i];
    }
    d_cache_keylen = (uint8_t)keylen;
    return 0;
}

/* Shift-JIS pair -> JIS X 0208 unit (fixed arithmetic). */
static fep_char sjis_pair(uint8_t s1, uint8_t s2)
{
    uint16_t j1, j2;

    if (s2 > 0x7F)
        s2--;
    j1 = (uint16_t)((s1 - (s1 <= 0x9F ? 0x81 : 0xC1)) * 2 + 0x21);
    if (s2 >= 0x9E) {
        j1++;
        j2 = (uint16_t)(s2 - 0x9E + 0x21);
    } else {
        j2 = (uint16_t)(s2 - 0x1F);
    }
    if (j1 > 0x7E || j2 < 0x21 || j2 > 0x7E)
        return 0x222E; /* geta mark: malformed pair */
    return (fep_char)((j1 << 8) | j2);
}

/* Transcode the Shift-JIS candidate at cache offset p into
 * d_stage as JIS X 0208 units.  Single bytes below 0x80 and the
 * halfwidth katakana bytes 0xA1..0xDF stay single units, matching
 * the tree's string model. */
static void transcode(uint16_t p, uint8_t len, size_t __far *out_len)
{
    uint16_t i = 0;
    size_t n = 0;

    while (i < len && n < FEP_CANDIDATE_MAX_CHARS) {
        uint8_t b = cache_r8((uint16_t)(p + i));
        if (b < 0x80 || (b >= 0xA1 && b <= 0xDF)) {
            d_stage[n++] = (fep_char)b;
            i++;
        } else if ((b >= 0x81 && b <= 0x9F) ||
                   (b >= 0xE0 && b <= 0xFC)) {
            uint8_t b2 = (i + 1 < len)
                             ? cache_r8((uint16_t)(p + i + 1))
                             : 0;
            d_stage[n++] = sjis_pair(b, b2);
            i = (uint16_t)(i + 2);
        } else {
            d_stage[n++] = 0x222E;
            i++;
        }
    }
    *out_len = n;
}

/* Scan the cached block for the key.  want < 0 only reports the
 * match (contains); otherwise stages candidate[want]. */
static int scan_block(const uint8_t __far *key, uint16_t keylen, int want,
                      size_t __far *out_len)
{
    uint16_t p = 0;
    uint8_t n, e;
    /* DGROUP, not stack: with SS != DS the near string helpers and
     * the DS-based far-pointer formation for key_cmp would address
     * shadow copies of stack buffers, corrupting the reconstructed
     * keys.  scan_block is not reentrant. */
    static uint8_t prev[16];
    static uint8_t cur[16];
    uint16_t prevlen = 0;

    if (d_cache_blk == 0xFFFF)
        return -1;
    n = cache_r8(p);
    p++;
    for (e = 0; e < n; e++) {
        uint8_t ps = cache_r8(p);
        uint8_t pre = (uint8_t)(ps >> 4);
        uint8_t suf = (uint8_t)(ps & 15);
        uint16_t curlen = (uint16_t)(pre + suf);
        uint8_t cc, j;
        int cmp;

        if (pre > sizeof prev || curlen > sizeof cur)
            return -1;
        p++;
        memcpy(cur, prev, pre);
        for (j = 0; j < suf; j++)
            cur[pre + j] = cache_r8(p++);
        memcpy(prev, cur, curlen);
        prevlen = curlen;
        cc = cache_r8(p);
        p++;

        cmp = key_cmp(cur, curlen, key, keylen);
        if (cmp == 0) {
            if (want < 0) {
                *out_len = cc;
                return 0;
            }
            if (want >= cc)
                return -1;
            for (j = 0; j < cc; j++) {
                uint8_t cl = cache_r8(p);
                p++;
                if ((int)j == want) {
                    transcode(p, cl, out_len);
                    return 0;
                }
                p = (uint16_t)(p + cl);
            }
            return -1;
        }
        if (cmp > 0)
            return -1; /* keys are sorted: the target is absent */
        for (j = 0; j < cc; j++) {
            uint8_t cl = cache_r8(p);
            p++;
            p = (uint16_t)(p + cl);
        }
    }
    (void)prevlen;
    return -1;
}

bool fepd_contains(void *ctx, const fep_char __far *reading, size_t len)
{
    uint8_t key[16];
    int kl;
    size_t dummy;

    (void)ctx;
    if (d_start == 0)
        return false;
    kl = encode_key(reading, len, (uint8_t __far *)FEP_FAR(key));
    if (kl < 0)
        return false;
    if (load_block_for((const uint8_t __far *)FEP_FAR(key), (uint16_t)kl) != 0)
        return false;
    return scan_block((const uint8_t __far *)FEP_FAR(key), (uint16_t)kl, -1, (size_t __far *)FEP_FAR(&dummy)) == 0;
}

const fep_char *fepd_candidate_at(void *ctx, const fep_char __far *reading,
                                  size_t len, size_t index,
                                  size_t __far *out_len)
{
    uint8_t key[16];
    int kl;

    (void)ctx;
    if (d_start == 0)
        return NULL;
    kl = encode_key(reading, len, (uint8_t __far *)FEP_FAR(key));
    if (kl < 0)
        return NULL;
    if (load_block_for((const uint8_t __far *)FEP_FAR(key), (uint16_t)kl) != 0)
        return NULL;
    if (scan_block((const uint8_t __far *)FEP_FAR(key), (uint16_t)kl, (int)index, out_len) != 0)
        return NULL;
    return d_stage;
}
