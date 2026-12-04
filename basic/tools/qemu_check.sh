#!/bin/bash
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# QEMU integration check (spec layer 2): install basic.bin as the
# pc98basic bank in a scratch ROM dir, boot synthetic test FDs, and
# verify the text screen.  Two boots: the Phase 2 hello program
# (LIST output + HELLO, WORLD) and a control-flow program (FOR loop,
# GOTO skip) whose RUN output must appear as whole screen lines --
# whole-line matching keeps the LIST text from false-matching.
set -u
cd "$(dirname "$0")/.."
WORK=~/basic-rom/qemu-it
ROMS=$WORK/roms
mkdir -p "$WORK" "$ROMS"
BUNDLE=~/qemu-pc98/build/qemu-bundle/usr/local/share/qemu
cp "$BUNDLE"/pc98*.bin "$ROMS/" 2>/dev/null
cp -r "$BUNDLE"/pc98bios-extended "$ROMS/" 2>/dev/null
cp basic.bin "$ROMS/pc98basic.bin"
export LD_LIBRARY_PATH="$HOME/qemu-deps/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

boot_check() {
    # $1 = fd image, $2 = check mode (hello|ctrl)
    rm -f "$WORK/mon.sock"
    ~/qemu-pc98/build/qemu-system-i386 -machine pc9821 -L "$ROMS" \
      -drive file="$1",if=floppy,format=d88,readonly=on \
      -display none -qmp "unix:$WORK/mon.sock,server,nowait" &
    QPID=$!
    sleep 5
    python3 - "$WORK/mon.sock" "$WORK/vram.bin" "$2" <<'PYEOF'
import json, socket, sys
s = socket.socket(socket.AF_UNIX)
s.connect(sys.argv[1]); s.settimeout(5)
f = s.makefile("rw")
def cmd(obj):
    f.write(json.dumps(obj) + "\n"); f.flush()
    while True:
        line = f.readline()
        if not line: raise RuntimeError("qmp closed")
        msg = json.loads(line)
        if "return" in msg or "error" in msg: return msg
cmd({"execute": "qmp_capabilities"})
r = cmd({"execute": "pmemsave", "arguments":
         {"val": 0xA0000, "size": 4000, "filename": sys.argv[2]}})
assert "return" in r, r
cmd({"execute": "quit"})
bs = open(sys.argv[2], "rb").read()
chars = []
for cell in range(2000):
    b = bs[cell * 2] if cell * 2 < len(bs) else 0
    chars.append(chr(b) if 32 <= b < 127 else " ")
lines = ["".join(chars[r * 80:(r + 1) * 80]).rstrip() for r in range(25)]
screen = "\n".join(lines)
print("---- text screen ----")
print(screen)
print("---------------------")
if sys.argv[3] == "hello":
    ok = "HELLO, WORLD" in screen and "PRINT" in screen
else:
    ok = all(x in lines for x in ("LOOP1", "LOOP2", "LOOP3", "DONE")) \
         and "SKIPPED" not in lines
print("QEMU integration (%s):" % sys.argv[3], "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
PYEOF
    RC=$?
    kill $QPID 2>/dev/null
    return $RC
}

python3 tools/mkfd.py "$WORK/test.d88" || exit 1
boot_check "$WORK/test.d88" hello || exit 1

CTRL_SRC='10 FOR I=1 TO 3
20 PRINT "LOOP";I
30 NEXT I
40 GOTO 60
50 PRINT "SKIPPED"
60 PRINT "DONE"
70 END'
MKFD_SRC="$CTRL_SRC" python3 tools/mkfd.py "$WORK/test2.d88" || exit 1
boot_check "$WORK/test2.d88" ctrl || exit 1
echo "QEMU integration: all PASS"
