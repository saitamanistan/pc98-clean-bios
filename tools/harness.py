#!/usr/bin/env python3
"""Headless CPU+ROM harness (spec layer 0): Unicorn 16-bit, stubbed MDL.
Cases are data (tests/cases.json): BASIC source -> project tokenizer ->
tokenized image in RAM at segment 1000; entry at the harness LIST/RUN
trampolines; output captured from the stub buffer.  One process runs
all cases; exit status is nonzero on any failure.
Debug: --break LABEL stops at that symbol and dumps registers."""
import json, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tokenize import tokenize
from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SS,
    UC_X86_REG_SP, UC_X86_REG_IP, UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CX,
    UC_X86_REG_DX, UC_X86_REG_SI, UC_X86_REG_DI, UC_X86_REG_BP)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANK = os.path.join(ROOT, "basic_harness.bin")
MAPF = os.path.join(ROOT, "basic_harness.map")
OUT_LEN, OUT_BUF = 0x30000, 0x30010

def symbols():
    syms = {}
    for line in open(MAPF):
        m = re.match(r"^\s+0x([0-9a-f]+)\s+(\w+)\s*$", line)
        if m: syms[m.group(2)] = int(m.group(1), 16)
    return syms

def run_case(bank, syms, image, entry, break_at=None, count=4000000):
    uc = Uc(UC_ARCH_X86, UC_MODE_16)
    uc.mem_map(0, 0x100000)
    uc.mem_write(0xE8000, bank)
    uc.mem_write(0x10000, image)
    uc.reg_write(UC_X86_REG_CS, 0xE800)
    uc.reg_write(UC_X86_REG_DS, 0x0060)
    uc.reg_write(UC_X86_REG_SS, 0x0060)
    uc.reg_write(UC_X86_REG_SP, 0xF000)
    state = {}
    if break_at is not None:
        def hook(uc, address, size, _):
            if address == break_at:
                for name, reg in (("AX", UC_X86_REG_AX), ("BX", UC_X86_REG_BX),
                                  ("CX", UC_X86_REG_CX), ("DX", UC_X86_REG_DX),
                                  ("SI", UC_X86_REG_SI), ("DI", UC_X86_REG_DI),
                                  ("BP", UC_X86_REG_BP), ("IP", UC_X86_REG_IP)):
                    state[name] = uc.reg_read(reg)
                uc.emu_stop()
        uc.hook_add(UC_HOOK_CODE, hook)
    uc.emu_start(0xE8000 + entry, 0xE8000 + syms["mdl_halt"], count=count)
    n = struct.unpack("<H", uc.mem_read(OUT_LEN, 2))[0]
    return uc.mem_read(OUT_BUF, n), state

def main():
    break_label = None
    args = sys.argv[1:]
    if "--break" in args:
        i = args.index("--break"); break_label = args[i + 1]
    bank = open(BANK, "rb").read()
    syms = symbols()
    if "--list-image" in args:
        # local verification aid: LIST an existing tokenized image file
        # (e.g. a genuine specimen) and write the raw output bytes.
        path = args[args.index("--list-image") + 1]
        image = open(path, "rb").read()
        out, _ = run_case(bank, syms, image, syms["harness_list"], count=200000000)
        sys.stdout.buffer.write(out)
        return 0
    cases = json.load(open(os.path.join(ROOT, "tests", "cases.json")))
    total = passed = 0
    for case in cases:
        image = tokenize(case["source"])
        for mode in ("list", "run"):
            if mode not in case: continue
            total += 1
            entry = syms["harness_list" if mode == "list" else "harness_run"]
            bk = 0xE8000 + syms[break_label] if break_label else None
            got, regs = run_case(bank, syms, image, entry, bk)
            got = got.decode("ascii", "replace")
            ok = got == case[mode]
            passed += ok
            print("%s %s/%s" % ("PASS" if ok else "FAIL", case["name"], mode))
            if regs: print("  break regs:", regs)
            if not ok:
                print("  expected: %r" % case[mode])
                print("  got:      %r" % got)
    print("%d/%d passed" % (passed, total))
    return 0 if passed == total else 1

if __name__ == "__main__":
    sys.exit(main())
