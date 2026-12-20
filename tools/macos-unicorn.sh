#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Optional x86-only Unicorn for restricted Apple Silicon environments.
set -eu
cd "$(dirname "$0")/.."
test "$(uname -sm)" = "Darwin arm64"
src=$(mktemp -d /tmp/pc98uc.XXXXXXXX)
trap 'rm -rf "$src"' EXIT
git -C "$src" init -q
git -C "$src" fetch --depth=1 https://github.com/unicorn-engine/unicorn.git 8028ec436f2d9376525352dd38ed9ed6b9f6be10
git -C "$src" checkout -q --detach FETCH_HEAD
# If hw.cachelinesize is denied, use Unicorn's fallback instead of reading
# CTR_EL0. Darwin already uses sys_icache_invalidate for generated code.
sed -i '' 's/^#if defined(__aarch64__)$/#if defined(__aarch64__) \&\& !defined(__APPLE__)/' "$src/qemu/util/cacheinfo.c"
export ARCHFLAGS="-arch arm64"
cmake -S "$src" -B "$src/build-mac" -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    -DUNICORN_ARCH=x86 -DUNICORN_BUILD_TESTS=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build "$src/build-mac" -j 4
mkdir -p .tools/unicorn-mac
cp "$src/build-mac/libunicorn.2.dylib" .tools/unicorn-mac/
