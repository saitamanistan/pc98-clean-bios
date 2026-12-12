#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build the integration test FD (D88): track 0 holds one 1024-byte
sector with the test IPL (which embeds the tokenized hello program)."""
import os, shutil, struct, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tokenize import tokenize
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.environ.get("MKFD_SRC", '10 PRINT "HELLO, WORLD"\n20 END')

def main(out_path):
    work = os.path.join(ROOT, "build-ipl")
    os.makedirs(work, exist_ok=True)
    open(os.path.join(work, "program.bin"), "wb").write(tokenize(SRC))
    env = dict(os.environ)
    def tool(env_name, command):
        selected = os.environ.get(env_name) or shutil.which(command)
        if not selected:
            raise SystemExit("missing %s; put %s on PATH or set %s" %
                             (command, command, env_name))
        return selected
    assembler = tool("IA16_AS", "ia16-elf-as")
    linker = tool("IA16_LD", "ia16-elf-ld")
    objcopy = tool("IA16_OBJCOPY", "ia16-elf-objcopy")
    subprocess.run([assembler,
                    os.path.join(ROOT, "tools", "ipl.S"),
                    "-o", os.path.join(work, "ipl.o")],
                   check=True, env=env, cwd=work)
    subprocess.run([linker, "-Ttext=0x0",
                    os.path.join(work, "ipl.o"),
                    "-o", os.path.join(work, "ipl.elf")],
                   check=True, env=env, cwd=work)
    subprocess.run([objcopy, "-O", "binary",
                    os.path.join(work, "ipl.elf"), os.path.join(work, "ipl.bin")],
                   check=True, env=env)
    ipl = open(os.path.join(work, "ipl.bin"), "rb").read()
    assert len(ipl) <= 1024, "IPL+program too big: %d" % len(ipl)
    sector = ipl + bytes(1024 - len(ipl))
    track = struct.pack("<BBBBH", 0, 0, 1, 3, 1) + bytes([0, 0, 0]) + \
            bytes(5) + struct.pack("<H", 1024) + sector
    hdr = bytearray(688)
    hdr[0:16] = b"BASICROM" + bytes(8)
    hdr[0x1B] = 0x20                       # media: 2HD
    struct.pack_into("<I", hdr, 0x20, 688) # track 0 offset
    total = 688 + len(track)
    struct.pack_into("<I", hdr, 0x1C, total)
    open(out_path, "wb").write(bytes(hdr) + track)
    print("test fd: %s (%d bytes, IPL %d)" % (out_path, total, len(ipl)))

if __name__ == "__main__":
    main(sys.argv[1])
