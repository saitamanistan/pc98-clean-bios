#!/bin/bash
# QEMU integration check (spec layer 2): install basic.bin as the
# pc98basic bank in a scratch ROM dir, boot the synthetic test FD,
# and verify the LIST output and HELLO, WORLD reach the text screen.
set -u
cd "$(dirname "$0")/.."
WORK=~/basic-rom/qemu-it
ROMS=$WORK/roms
mkdir -p "$WORK" "$ROMS"
BUNDLE=~/qemu-pc98/build/qemu-bundle/usr/local/share/qemu
cp "$BUNDLE"/pc98*.bin "$ROMS/" 2>/dev/null
cp -r "$BUNDLE"/pc98bios-extended "$ROMS/" 2>/dev/null
cp basic.bin "$ROMS/pc98basic.bin"
python3 tools/mkfd.py "$WORK/test.d88" || exit 1
export LD_LIBRARY_PATH="$HOME/qemu-deps/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
rm -f "$WORK/mon.sock"
~/qemu-pc98/build/qemu-system-i386 -machine pc9821 -L "$ROMS" \
  -drive file="$WORK/test.d88",if=floppy,format=d88,readonly=on \
  -display none -qmp "unix:$WORK/mon.sock,server,nowait" &
QPID=$!
sleep 5
python3 - "$WORK/mon.sock" "$WORK/vram.bin" <<'PYEOF'
import json, socket, sys, time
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
screen = "\n".join("".join(chars[r * 80:(r + 1) * 80]).rstrip() for r in range(25))
print("---- text screen ----")
print(screen)
print("---------------------")
ok = "HELLO, WORLD" in screen and "PRINT" in screen
print("QEMU integration:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
PYEOF
RC=$?
kill $QPID 2>/dev/null
exit $RC
