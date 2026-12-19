#!/usr/bin/env python3
# @saitamanistan
"""Build GDCINIT.FDI: FreeDOS(98) 2HD boot image + GDCINIT.COM.

Geometry: 77 cyl x 2 heads x 8 spt x 1024 B (total 1232 sectors).
The last track (LBA 1224-1231, C76/H1/S1-S8) is reserved for the
recorder: its FAT clusters are marked bad (FF7h) and the sectors are
pre-filled with per-sector EMPTY-LBA-<n> sentinel tags so a returned
image shows
at a glance whether recording happened.
"""
import struct, sys

WORK = "/tmp/gdcwork"
BASE = WORK + "/base.img"        # clone of fd98_2hd.img
HDRSRC = WORK + "/nadia.fdi"     # FDI header template (same geometry)
COM = WORK + "/GDCINIT.COM"
OUT = sys.argv[1] if len(sys.argv) > 1 else WORK + "/GDCINIT.FDI"

BPS = 1024; SPT = 8; HEADS = 2; CYLS = 77
TOTAL = CYLS * HEADS * SPT            # 1232
RSV = 1; NFAT = 2; SPF = 2; RENT = 192
ROOT_LBA = RSV + NFAT * SPF           # 5
ROOT_SECS = RENT * 32 // BPS          # 6
DATA_LBA = ROOT_LBA + ROOT_SECS       # 11
REC_LBA0 = 1224                       # C76/H1/S1

img = bytearray(open(BASE, "rb").read())
assert len(img) == TOTAL * BPS, len(img)
com = open(COM, "rb").read()

def fat_off(which): return (RSV + which * SPF) * BPS
def fat_get(c, which=0):
    o = fat_off(which) + c + c // 2
    v = struct.unpack_from("<H", img, o)[0]
    return (v >> 4) & 0xFFF if c & 1 else v & 0xFFF
def fat_set(c, val, which):
    o = fat_off(which) + c + c // 2
    cur = struct.unpack_from("<H", img, o)[0]
    if c & 1: cur = (cur & 0x000F) | ((val & 0xFFF) << 4)
    else:     cur = (cur & 0xF000) | (val & 0xFFF)
    struct.pack_into("<H", img, o, cur)
def clus_lba(c): return DATA_LBA + (c - 2)

# 1) allocate clusters for GDCINIT.COM and copy it in
need = (len(com) + BPS - 1) // BPS
chain = []
c = 2
while len(chain) < need:
    if fat_get(c) == 0: chain.append(c)
    c += 1
for i, cl in enumerate(chain):
    nxt = chain[i + 1] if i + 1 < len(chain) else 0xFFF
    for w in range(NFAT): fat_set(cl, nxt, w)
    chunk = com[i * BPS:(i + 1) * BPS]
    img[clus_lba(cl) * BPS:(clus_lba(cl) + 1) * BPS] = chunk.ljust(BPS, b"\0")

# 2) root directory entry for GDCINIT.COM
root = ROOT_LBA * BPS
slot = None
for i in range(RENT):
    o = root + i * 32
    if img[o] in (0x00, 0xE5): slot = o; break
assert slot is not None
dos_date = ((2026 - 1980) << 9) | (12 << 5) | 18
dos_time = (11 << 11) | (0 << 5) | 0
ent = bytearray(32)
ent[0:8] = b"GDCINIT "
ent[8:11] = b"COM"
ent[11] = 0x20
struct.pack_into("<H", ent, 14, dos_time)
struct.pack_into("<H", ent, 16, dos_date)
struct.pack_into("<H", ent, 18, dos_date)
struct.pack_into("<H", ent, 22, dos_time)
struct.pack_into("<H", ent, 24, dos_date)
struct.pack_into("<H", ent, 26, chain[0])
struct.pack_into("<I", ent, 28, len(com))
img[slot:slot + 32] = ent

# 3) AUTOEXEC.BAT: run the recorder first
auto = b"@ECHO OFF\r\nGDCINIT.COM\r\nset TZ=JST-9\r\n\x1a"
for i in range(RENT):
    o = root + i * 32
    if img[o:o + 11] == b"AUTOEXECBAT":
        cl = struct.unpack_from("<H", img, o + 26)[0]
        off = clus_lba(cl) * BPS
        img[off:off + BPS] = auto.ljust(BPS, b"\0")
        struct.pack_into("<I", img, o + 28, len(auto))
        break
else:
    raise SystemExit("AUTOEXEC.BAT not found")

# 4) reserve the last track for raw-sector records
for lba in range(REC_LBA0, TOTAL):
    cl = 2 + (lba - DATA_LBA)
    for w in range(NFAT): fat_set(cl, 0xFF7, w)
    tag = ("EMPTY-LBA-%d" % lba).encode()
    img[lba * BPS:(lba + 1) * BPS] = tag + bytes([lba & 0xFF]) * (BPS - len(tag))

# 5) wrap with the FDI header (geometry fields verified to match)
hdr = open(HDRSRC, "rb").read(4096)
assert struct.unpack_from("<I", hdr, 0x08)[0] == 4096
assert struct.unpack_from("<I", hdr, 0x10)[0] == BPS
assert struct.unpack_from("<I", hdr, 0x14)[0] == SPT
assert struct.unpack_from("<I", hdr, 0x18)[0] == HEADS
assert struct.unpack_from("<I", hdr, 0x1C)[0] == CYLS
with open(OUT, "wb") as f:
    f.write(hdr + bytes(img))
print("wrote", OUT, "size", 4096 + len(img), "com clusters:", chain)
