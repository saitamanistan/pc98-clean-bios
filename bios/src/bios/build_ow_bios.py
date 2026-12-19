#!/usr/bin/env python3
import os
import re
import subprocess
import sys

DIR = "bios"
WASM = os.environ.get("OW_WASM", "wasm")
WLINK = os.environ.get("OW_WLINK", "wlink")

OBJS = [
    "bios_entry.obj", "post.obj", "display.obj", "keyboard.obj",
    "int1b.obj", "graphics.obj", "lio.obj", "int1a.obj", "int19.obj",
    "fd.obj", "fd_asm.obj", "int18.obj", "extmem.obj", "rt32.obj",
    "int1f.obj", "int1fcopy.obj", "post_verbose.obj", "timer.obj",
    "int08.obj", "int1e_thunk.obj", "lio_table.obj",
]

def write_pad_asm(p_lio, p0, p0b, p1, p2, p3):
    lines = [".8086", ".model small"]
    for name, sz in [("PAD_LIO", p_lio), ("PAD_0", p0), ("PAD_0B", p0b),
                     ("PAD_1", p1), ("PAD_2", p2), ("PAD_3", p3)]:
        lines.append(f"{name} segment byte public '{name}'")
        if sz > 0:
            lines.append(f"    db {sz} dup (0FFh)")
        lines.append(f"{name} ends")
    lines.append("end")
    with open(os.path.join(DIR, "bios_pad.asm"), "w") as f:
        f.write("\n".join(lines) + "\n")
    subprocess.check_call([WASM, "-0", "-ms", "-q",
                           f"{DIR}/bios_pad.asm", f"-fo={DIR}/bios_pad.obj"])

def write_lnk():
    lines = [
        "FORMAT RAW BIN",
        "OPTION NODEFAULTLIBS",
        "OPTION QUIET",
        f"OPTION MAP={DIR}/bios.map",
        f"NAME {DIR}/bios.bin",
    ]
    for o in OBJS + ["bios_pad.obj"]:
        lines.append(f"FILE {DIR}/{o}")
    lines += [
        "ORDER",
        "  CLNAME CODE",
        "    SEGMENT _TEXT",
        "  CLNAME FAR_DATA",
        "  CLNAME DATA",
        "  CLNAME BSS",
        "  CLNAME PAD_LIO",
        "  CLNAME LIO_F990",
        "  CLNAME CODE_HI",
        "    SEGMENT CODE_HI",
        "  CLNAME PAD_0",
        "  CLNAME CODE_LIO",
        "    SEGMENT CODE_LIO",
        "  CLNAME PAD_0B",
        "  CLNAME CODE_FD",
        "    SEGMENT CODE_FD",
        "  CLNAME PAD_1",
        "  CLNAME CODE_1F",
        "  CLNAME PAD_2",
        "  CLNAME CODE_TL",
        "    SEGMENT CODE_TAIL",
        "  CLNAME PAD_3",
        "  CLNAME CODE_1E",
    ]
    with open(os.path.join(DIR, "bios_2pass.lnk"), "w") as f:
        f.write("\n".join(lines) + "\n")

def parse_map():
    segs = {}
    with open(os.path.join(DIR, "bios.map")) as f:
        for line in f:
            m = re.match(r"^(\S+)\s+\S+\s+\S+\s+([0-9a-fA-F]{8})\s+([0-9a-fA-F]{8})", line)
            if m:
                name, addr, size = m.group(1), int(m.group(2), 16), int(m.group(3), 16)
                segs.setdefault(name, []).append((addr, size))
    return segs

write_pad_asm(0, 0, 0, 0, 0, 0)
write_lnk()
subprocess.check_call([WLINK, f"@{DIR}/bios_2pass.lnk"])
segs = parse_map()

dgroup_end = 0
for name in ("_TEXT", "_DATA", "CONST", "CONST2"):
    for addr, size in segs.get(name, []):
        if addr + size > dgroup_end:
            dgroup_end = addr + size

lio_size = sum(s for _, s in segs["CODE_LIO"])
fd_size = sum(s for _, s in segs["CODE_FD"])
int1f_size = sum(s for _, s in segs["CODE_INT1F"])
tail_size = sum(s for _, s in segs["CODE_TAIL"])
lio_f990_size = sum(s for _, s in segs["LIO_F990"])
code_hi_size = sum(s for _, s in segs["CODE_HI"])

# The graph-LIO entry table must sit at physical F9900h = bank-7
# offset 1900h.  The low CODE/DATA image must end at or before
# that offset; PAD_LIO fills the gap.
LIO_TABLE_OFF = 0x1900
assert dgroup_end <= LIO_TABLE_OFF, (
    f"low code+data 0x{dgroup_end:04x} overlaps F9900h table at 0x{LIO_TABLE_OFF:04x}")
p_lio = LIO_TABLE_OFF - dgroup_end
main_end = LIO_TABLE_OFF + lio_f990_size + code_hi_size

print(f"Pass 1: low_end=0x{dgroup_end:04x} ({dgroup_end} B), lio_f990=0x{lio_f990_size:04x} ({lio_f990_size} B), code_hi=0x{code_hi_size:04x} ({code_hi_size} B), lio=0x{lio_size:04x} ({lio_size} B), fd=0x{fd_size:04x} ({fd_size} B), int1f=0x{int1f_size:04x} ({int1f_size} B), tail=0x{tail_size:04x} ({tail_size} B)")

assert main_end <= 0x4000, f"main overflows 0x4000: 0x{main_end:04x}"
# The graph-LIO code section sits at 0x6600 in the bank-7
# slack after the BASIC cold image (pack.py overlays
# basic_cold.bin at 0x4000 and rejects a cold image that
# reaches 0x6600); the FD section follows at 0x7500.
LIO_OFF = 0x6600
assert LIO_OFF + lio_size <= 0x7500, f"lio overflows 0x7500: 0x{LIO_OFF+lio_size:04x}"
p0 = LIO_OFF - main_end
p0b = 0x7500 - (LIO_OFF + lio_size)
p1 = 0x7700 - (0x7500 + fd_size)
p2 = 0x7A00 - (0x7700 + int1f_size)
p3 = 0x7FEC - (0x7A00 + tail_size)
assert p0 >= 0, f"main overflows CODE_LIO at 0x{LIO_OFF:04x}: 0x{main_end:04x}"
assert p1 >= 0, f"fd overflows 0x7700: 0x{0x7500+fd_size:04x}"
assert p2 >= 0, f"int1f overflows 0x7A00: 0x{0x7700+int1f_size:04x}"
assert p3 >= 0, f"tail overflows 0x7FEC: 0x{0x7A00+tail_size:04x}"

write_pad_asm(p_lio, p0, p0b, p1, p2, p3)
subprocess.check_call([WLINK, f"@{DIR}/bios_2pass.lnk"])
segs2 = parse_map()
for s in ("LIO_F990", "CODE_HI", "CODE_INT1F", "CODE_TAIL", "CODE_INT1E"):
    for addr, sz in segs2[s]:
        print(f"Pass 2 {s}: addr=0x{addr:04x}, size=0x{sz:04x}")
assert segs2["LIO_F990"][0][0] == LIO_TABLE_OFF, (
    f"LIO_F990 at 0x{segs2['LIO_F990'][0][0]:04x}, want 0x{LIO_TABLE_OFF:04x}")
assert segs2["CODE_LIO"][0][0] == LIO_OFF, (
    f"CODE_LIO at 0x{segs2['CODE_LIO'][0][0]:04x}, want 0x{LIO_OFF:04x}")
