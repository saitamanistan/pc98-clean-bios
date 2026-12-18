#!/bin/sh
# @saitamanistan - build GDCINIT.COM and GDCINIT.FDI
set -e
SRC=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$SRC/../.." && pwd)
export WATCOM=$ROOT/.tools/watcom
export PATH=$WATCOM/binl64:$PATH
export INCLUDE=$WATCOM/h
export LIB=$WATCOM/lib286
WORK=${GDCWORK:-/tmp/gdcwork}
mkdir -p "$WORK"
cd "$WORK"
cp "$SRC/gdcinit.c" "$SRC/recio.asm" .
wcl -mt -q -fe=GDCINIT.COM gdcinit.c recio.asm
python3 "$SRC/build_fdi.py" "$WORK/GDCINIT.FDI"
