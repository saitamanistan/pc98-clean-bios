#!/bin/sh
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
# Boot the project-built BASIC ROM under qemu-pc98 and run a numeric demo.
# QEMU is used as an external emulator; no QEMU implementation code is copied.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
BASIC_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
QEMU_BIN=${QEMU_BIN:-qemu-system-i386}
: "${QEMU_ROM_DIR:?Set QEMU_ROM_DIR to a qemu-pc98 ROM bundle directory}"
ROM_DIR=$(CDPATH= cd -- "$QEMU_ROM_DIR" && pwd)
ROM_IMAGE=${BASIC_ROM:-$BASIC_DIR/basic.bin}

[ -x "$QEMU_BIN" ] || { command -v "$QEMU_BIN" >/dev/null 2>&1 || {
    echo "QEMU executable not found: $QEMU_BIN" >&2; exit 1; }; }
[ -f "$ROM_IMAGE" ] || { echo "BASIC ROM not found: $ROM_IMAGE (run make -C basic)" >&2; exit 1; }
[ -f "$ROM_DIR/pc98bios.bin" ] || { echo "pc98bios.bin missing from QEMU ROM directory: $ROM_DIR" >&2; exit 1; }
[ -f "$ROM_DIR/pc98itf.bin" ] || { echo "pc98itf.bin missing from QEMU ROM directory: $ROM_DIR" >&2; exit 1; }
[ -d "$ROM_DIR/pc98bios-extended" ] || { echo "pc98bios-extended missing from QEMU ROM directory: $ROM_DIR" >&2; exit 1; }

WORK_DIR=$(mktemp -d "${TMPDIR:-/tmp}/pc98-basic-prompt.XXXXXX")
trap 'rm -rf "$WORK_DIR"' EXIT HUP INT TERM
ROM_COPY="$WORK_DIR/roms"
mkdir -p "$ROM_COPY"
cp "$ROM_DIR"/pc98*.bin "$ROM_COPY/"
cp -R "$ROM_DIR/pc98bios-extended" "$ROM_COPY/"
cp "$ROM_IMAGE" "$ROM_COPY/pc98basic.bin"

# The empty resident program enters the ROM's no-program cold-start path.
MKFD_SRC='' python3 "$SCRIPT_DIR/mkfd.py" "$WORK_DIR/empty.d88"

"$QEMU_BIN" -machine pc9821 -L "$ROM_COPY" \
    -drive "file=$WORK_DIR/empty.d88,if=floppy,format=d88,readonly=on" \
    -display none -qmp "unix:$WORK_DIR/qmp.sock,server,nowait" &
QEMU_PID=$!
trap 'kill "$QEMU_PID" 2>/dev/null || :; rm -rf "$WORK_DIR"' EXIT HUP INT TERM

python3 - "$WORK_DIR/qmp.sock" "$WORK_DIR/vram.bin" <<'PY'
import json, socket, sys, time
sock_path, vram_path = sys.argv[1:]
for _ in range(200):
    try:
        sock = socket.socket(socket.AF_UNIX)
        sock.settimeout(10)
        sock.connect(sock_path)
        break
    except OSError:
        sock.close()
        time.sleep(0.1)
else:
    raise SystemExit("QEMU QMP socket did not become ready")
stream = sock.makefile("rw")
json.loads(stream.readline())
def qmp(command):
    stream.write(json.dumps(command) + "\n")
    stream.flush()
    while True:
        response = json.loads(stream.readline())
        if "return" in response or "error" in response:
            if "error" in response:
                raise RuntimeError(response["error"])
            return response["return"]
qmp({"execute": "qmp_capabilities"})
time.sleep(5)
qmp({"execute": "send-key", "arguments": {"keys": [{"type": "qcode", "data": "3"}], "hold-time": 100}})
time.sleep(0.3)
qmp({"execute": "send-key", "arguments": {"keys": [{"type": "qcode", "data": "ret"}], "hold-time": 100}})
time.sleep(1)
def type_line(line):
    ordinary = {" ": "spc", ".": "dot", ",": "comma", "/": "slash",
                "-": "minus", "(": ["shift", "8"], ")": ["shift", "9"]}
    for key in line:
        codes = ordinary.get(key, key)
        if not isinstance(codes, list):
            codes = [codes]
        qmp({"execute": "send-key", "arguments": {
            "keys": [{"type": "qcode", "data": code} for code in codes],
            "hold-time": 100}})
        time.sleep(0.12)
    qmp({"execute": "send-key", "arguments": {
        "keys": [{"type": "qcode", "data": "ret"}], "hold-time": 100}})
    time.sleep(2)

# Exercise ROM tokenization, SCREEN mode selection, the BIOS-bank far-call
# drawing and numeric helpers, POINT readback, and program return.
type_line("5 cls")
type_line("8 print 8")
type_line("10 screen 3")
type_line("20 color ,,5")
type_line("30 line (10,10)-(20,10),3")
type_line("40 print point(10,10)")
type_line("50 print 7/2,3-1")
type_line("55 print pos(0)")
type_line("60 print 7/4,9/3")
type_line("70 randomize 7")
type_line("80 print rnd()")
type_line("85 print 85")
type_line("90 end")
type_line("cls")
type_line("run 10")
time.sleep(2)
qmp({"execute": "pmemsave", "arguments": {"val": 0xA0000, "size": 4000, "filename": vram_path}})
raw = open(vram_path, "rb").read()
rows = []
for row in range(25):
    chars = []
    for col in range(80):
        value = raw[(row * 80 + col) * 2]
        chars.append(chr(value) if 32 <= value < 127 else " ")
    rows.append("".join(chars).rstrip())
screen = "\n".join(rows)
print(screen)
if "Ok" not in screen:
    raise SystemExit("FAIL: BASIC Ok prompt not found in text VRAM")
compact = lambda row: " ".join(row.split()).lower()
demo_results = [compact(row) for row in rows]
if "3.5 2" not in demo_results:
    raise SystemExit("FAIL: real arithmetic/division results not found in text VRAM")
if "1.75 3" not in demo_results:
    raise SystemExit("FAIL: real arithmetic results not found in text VRAM")
if not any(row.strip() == "0" for row in rows):
    raise SystemExit("FAIL: POS current-column result not found in text VRAM")
if not any(row.strip().startswith("0.") for row in rows):
    raise SystemExit("FAIL: RND result not found in text VRAM")
if not any(row.strip() == "3" for row in rows):
    raise SystemExit("FAIL: SCREEN/LINE/POINT graphics demo did not print 3")
if sum(row.strip() == "85" for row in rows) != 1:
    raise SystemExit("FAIL: requested-line run did not reach line 85")
if any(row.strip() == "8" for row in rows):
    raise SystemExit("FAIL: RUN 10 executed the earlier line 8")
if not any(row.strip() == "Ok" for row in rows):
    raise SystemExit("FAIL: BASIC did not return to the Ok prompt")
print("PASS: BASIC ROM booted, ran arithmetic, RND, and graphics demos, and returned to Ok")
PY
