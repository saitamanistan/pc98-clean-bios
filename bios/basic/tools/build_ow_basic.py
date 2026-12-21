#!/usr/bin/env python3
import os
import re
import struct
import subprocess
import sys

DIR = "src"
OUT = "."
WASM = os.environ.get("OW_WASM", "wasm")
WLINK = os.environ.get("OW_WLINK", "wlink")

TARGET = sys.argv[1] if len(sys.argv) > 1 else "basic_harness"
assert TARGET in ("basic_harness", "basic"), f"Unknown target: {TARGET}"

OBJS = [
    "dgroup_pad.obj",
    "entry_boot.obj",
    *(["mdl_harness_entry.obj"] if TARGET == "basic_harness" else []),
    "entry.obj",
    "core.obj",
    "c4.obj",
    "list.obj",
    "program.obj",
    "tokenizer.obj",
    "gfx_ext.obj",
    "kwtab.obj",
    "mdl_harness.obj" if TARGET == "basic_harness" else "mdl_qemu.obj",
    "mbf_bank.obj",
    "mbf32_fast.obj",
    "try_int_atom.obj",
    "resident_table.obj",
    "rt_all.obj",
    "dgroup_end.obj",
]

def write_syms_inc(rodata_lma, rodata_vma, rodata_end, bss_start, bss_end, rom_end):
    with open(os.path.join(DIR, "rom_syms.inc"), "w") as f:
        f.write(f"RODATA_LMA equ 0{rodata_lma:04x}h\n")
        f.write(f"RODATA_VMA equ 0{rodata_vma:04x}h\n")
        f.write(f"RODATA_END equ 0{rodata_end:04x}h\n")
        f.write(f"BSS_START  equ 0{bss_start:04x}h\n")
        f.write(f"BSS_END    equ 0{bss_end:04x}h\n")
        f.write(f"ROM_END    equ 0{rom_end:04x}h\n")

def assemble_all():
    for name in ("dgroup_pad", "dgroup_end", "resident_table", "try_int_atom", "rt_all", "entry_boot", "mdl_harness_entry", "mbf32_fast"):
        subprocess.check_call([WASM, "-0", "-ms", "-q", f"-I{DIR}", f"-fo={DIR}/{name}.obj", f"{DIR}/{name}.asm"])

def write_lnk():
    lines = [
        "FORMAT DOS",
        "OPTION NODEFAULTLIBS",
        "OPTION QUIET",
        "OPTION STACK=0",
        f"OPTION MAP={DIR}/{TARGET}_w.map",
        f"NAME {DIR}/{TARGET}.exe",
    ]
    for o in OBJS:
        lines.append(f"FILE {DIR}/{o}")
    lines += [
        "ORDER",
        "  CLNAME CODE",
        "    SEGMENT _TEXT",
        "  CLNAME FAR_DATA",
        "  CLNAME DATA",
        "    SEGMENT DGROUP_PAD",
        "    SEGMENT CONST",
        "    SEGMENT CONST2",
        "    SEGMENT _DATA",
        "  CLNAME BSS",
        "    SEGMENT _BSS",
    ]
    with open(os.path.join(DIR, f"{TARGET}.lnk"), "w") as f:
        f.write("\n".join(lines) + "\n")

def parse_wmap():
    segs = {}
    syms = {}
    dgroup_base = None
    with open(os.path.join(DIR, f"{TARGET}_w.map")) as f:
        for line in f:
            m = re.match(r"^DGROUP\s+([0-9a-fA-F]{4}):([0-9a-fA-F]{4})\s+([0-9a-fA-F]{8})", line)
            if m:
                dgroup_base = (int(m.group(1), 16) << 4) + int(m.group(2), 16)
            m = re.match(r"^(\S+)\s+\S+\s+\S+\s+([0-9a-fA-F]{4}):([0-9a-fA-F]{4})\s+([0-9a-fA-F]{8})", line)
            if m:
                name = m.group(1)
                seg, off, sz = int(m.group(2), 16), int(m.group(3), 16), int(m.group(4), 16)
                segs.setdefault(name, []).append((seg, off, sz))
            m = re.match(r"^([0-9a-fA-F]{4}):([0-9a-fA-F]{4})[\*\+]?\s+(\S+)", line)
            if m:
                seg, off, sym = int(m.group(1), 16), int(m.group(2), 16), m.group(3)
                syms[sym] = (seg, off)
    return segs, syms, dgroup_base

write_syms_inc(0, 0x2000, 0x2000, 0x2000, 0x2000, 0)
assemble_all()
write_lnk()
subprocess.check_call([WLINK, f"@{DIR}/{TARGET}.lnk"])

segs, syms, dgroup_base = parse_wmap()
text_size = sum(sz for _, _, sz in segs["_TEXT"])
rodata_lma = (text_size + 1) & ~1
rodata_vma = 0x2000
def dgroup_off(seg, off):
    return ((seg << 4) + off) - dgroup_base

rodata_end = max(dgroup_off(seg, off) + sz for name in ("DGROUP_PAD", "CONST", "CONST2", "_DATA") for seg, off, sz in segs.get(name, []))
bss_start = dgroup_off(segs["_BSS"][0][0], segs["_BSS"][0][1])
bss_end = max(dgroup_off(seg, off) + sz for seg, off, sz in segs["_BSS"])
rom_end = rodata_lma + (rodata_end - rodata_vma)

print(f"TEXT=0x{text_size:04x} ({text_size} B), RODATA=0x{rodata_end - rodata_vma:04x} ({rodata_end - rodata_vma} B), BSS=0x{bss_end - bss_start:04x} ({bss_end - bss_start} B)")
print(f"ROM_END=0x{rom_end:04x} ({rom_end} B / 65536 B)")

write_syms_inc(rodata_lma, rodata_vma, rodata_end, bss_start, bss_end, rom_end)
subprocess.check_call([WASM, "-0", "-ms", "-q", f"-I{DIR}", f"-fo={DIR}/entry_boot.obj", f"{DIR}/entry_boot.asm"])
if TARGET == "basic_harness":
    subprocess.check_call([WASM, "-0", "-ms", "-q", f"-I{DIR}", f"-fo={DIR}/mdl_harness_entry.obj", f"{DIR}/mdl_harness_entry.asm"])
subprocess.check_call([WLINK, f"@{DIR}/{TARGET}.lnk"])

exe = open(os.path.join(DIR, f"{TARGET}.exe"), "rb").read()
e_cparhdr = struct.unpack_from("<H", exe, 8)[0]
hdr_bytes = e_cparhdr * 16
segs, syms, dgroup_base = parse_wmap()
text_bytes = exe[hdr_bytes : hdr_bytes + text_size]
rodata_bytes = exe[hdr_bytes + dgroup_base + rodata_vma : hdr_bytes + dgroup_base + rodata_end]

raw = bytearray(text_bytes)
if len(raw) < rodata_lma:
    raw.extend(b"\x00" * (rodata_lma - len(raw)))
raw.extend(rodata_bytes)
assert len(raw) == rom_end
assert rom_end <= 65536, f"ROM exceeds 64 KiB: {rom_end}"

raw_path = os.path.join(DIR, f"{TARGET}.bin.raw")
bin_path = os.path.join(OUT, f"{TARGET}.bin")
open(raw_path, "wb").write(raw)
subprocess.check_call(["python3", "tools/fixbank.py", raw_path, bin_path])

with open(os.path.join(OUT, f"{TARGET}.map"), "w") as f:
    for ow_sym, ld_sym in [
        ("harness_list_", "harness_list"),
        ("harness_run_", "harness_run"),
        ("mdl_halt_", "mdl_halt"),
        ("_start0_", "_start0"),
        ("_start3_", "_start3"),
        ("c6_default_", "c6_default"),
        ("int_default_", "int_default"),
    ]:
        if ow_sym in syms:
            f.write(f"                0x{syms[ow_sym][1]:016x}                {ld_sym}\n")
print(f"Built {TARGET}.bin successfully!")
