#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
set -e
cd "$(dirname "$0")/.."
root="$PWD/.tools/watcom-mac"
rev=75ddd90037b0491ab0085a76d547771611c29786
if [ "$(cat "$root/revision" 2>/dev/null)" = "$rev-$(uname -m)" ] &&
   [ -x "$root/bin/wcc" ] && [ -x "$root/bin/wasm" ] &&
   [ -x "$root/bin/wlink" ] && [ -f "$root/h/stdint.h" ]; then
    exit 0
fi
mkdir -p "$root/bin"
src=$(mktemp -d /tmp/pc98ow.XXXXXXXX)
trap 'rm -rf "$src"' EXIT
(
    cd "$src"
    git init -q
    git fetch --depth=1 https://github.com/open-watcom/open-watcom-v2.git "$rev"
    git checkout -q --detach FETCH_HEAD
    . ./setvars.sh
    export OWTOOLS=CLANG OWGUINOBUILD=1 OWDOCBUILD=0
    ./build.sh boot
    cd bld/hdr
    builder rel
)
for tool in wcc wasm wlink; do
    cp "$src/build/binbuild/b$tool" "$root/bin/$tool"
done
mkdir -p "$root/h"
cp -R "$src/rel/h/." "$root/h/"
test -f "$root/h/stdint.h"
echo "$rev-$(uname -m)" > "$root/revision"
