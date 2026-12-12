#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Set or verify the project version across the tree.

``VERSION`` is the single source of truth.  The build and the harnesses
read the copies below, and this tool rewrites them together so they
cannot drift:

  pyproject.toml              [project] version (venv/uv metadata)
  uv.lock                     locked version of pc98-clean-bios-tools
  bios/src/bios/bios.h        BIOS_VERSION, shown by the POST banner
  bios/src/itf/itf.c          ITF banner literal
  spec/itf/spec-itf.md        recorded ITF banner text
  bios/basic/src/entry.c      BASIC banner and interpreter line
  bios/basic/tests/cases/*.toml  the same banner in the harness cases

The BIOS harness reads ``VERSION`` at run time, so the expected banner
text follows the version file with no test literal to edit.

Usage:
  tools/bump_version.py 0.1.1    set VERSION and rewrite the copies
  tools/bump_version.py --sync   rewrite the copies from VERSION
  tools/bump_version.py --check  verify the copies match VERSION (CI)
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = "VERSION"
SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")

# (relative path, regex containing a named group "v", exact match count)
# An exact count pins a single literal; None allows several (banner text
# repeated through the harness case files) and requires at least one.
TARGETS = (
    ("pyproject.toml", r'(?m)^version = "(?P<v>[^"]+)"', 1),
    ("uv.lock",
     r'(?m)^name = "pc98-clean-bios-tools"\r?\nversion = "(?P<v>[^"]+)"', 1),
    ("bios/src/bios/bios.h", r'#define BIOS_VERSION "(?P<v>[^"]+)"', 1),
    ("bios/src/itf/itf.c",
     r'PC-98 Clean-Room ITF  Ver (?P<v>\d+(?:\.\d+)+)', 1),
    ("spec/itf/spec-itf.md",
     r'PC-98 Clean-Room ITF  Ver (?P<v>\d+(?:\.\d+)+)', 1),
    ("bios/basic/src/entry.c",
     r'interpreter version (?P<v>\d+(?:\.\d+)+)', None),
    ("bios/basic/src/entry.c",
     r'Clean-Room BASIC  Ver (?P<v>\d+(?:\.\d+)+)', None),
    ("bios/basic/tests/cases/auto.toml",
     r'interpreter version (?P<v>\d+(?:\.\d+)+)', None),
    ("bios/basic/tests/cases/auto.toml",
     r'Clean-Room BASIC  Ver (?P<v>\d+(?:\.\d+)+)', None),
    ("bios/basic/tests/cases/boot-repl.toml",
     r'interpreter version (?P<v>\d+(?:\.\d+)+)', None),
    ("bios/basic/tests/cases/boot-repl.toml",
     r'Clean-Room BASIC  Ver (?P<v>\d+(?:\.\d+)+)', None),
    ("bios/basic/tests/cases/editor.toml",
     r'interpreter version (?P<v>\d+(?:\.\d+)+)', None),
    ("bios/basic/tests/cases/editor.toml",
     r'Clean-Room BASIC  Ver (?P<v>\d+(?:\.\d+)+)', None),
    ("bios/basic/tests/cases/error-display.toml",
     r'interpreter version (?P<v>\d+(?:\.\d+)+)', None),
    ("bios/basic/tests/cases/error-display.toml",
     r'Clean-Room BASIC  Ver (?P<v>\d+(?:\.\d+)+)', None),
)


def read_text(path: Path) -> str:
    # newline="" keeps CRLF checkouts byte-identical apart from the edit.
    with path.open("r", encoding="utf-8", newline="") as fh:
        return fh.read()


def write_text(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def substitute(text: str, pattern: str, version: str) -> tuple[str, int]:
    def repl(match: re.Match[str]) -> str:
        start = match.start("v") - match.start(0)
        end = match.end("v") - match.start(0)
        raw = match.group(0)
        return raw[:start] + version + raw[end:]

    return re.subn(pattern, repl, text)


def read_version(root: Path) -> str:
    path = root / VERSION_FILE
    try:
        version = read_text(path).strip()
    except OSError as exc:
        raise SystemExit(f"error: cannot read {path}: {exc}") from exc
    if not SEMVER_RE.match(version):
        raise SystemExit(
            f"error: {path} holds {version!r}, want MAJOR.MINOR.PATCH")
    return version


def sync(root: Path, version: str) -> list[str]:
    changed = []
    for rel, pattern, exact in TARGETS:
        path = root / rel
        try:
            text = read_text(path)
        except OSError as exc:
            raise SystemExit(f"error: cannot read {path}: {exc}") from exc
        new_text, count = substitute(text, pattern, version)
        if exact is None:
            if count == 0:
                raise SystemExit(
                    f"error: {rel}: no version literal found")
        elif count != exact:
            raise SystemExit(
                f"error: {rel}: expected {exact} version literal(s), "
                f"found {count}")
        if new_text != text:
            write_text(path, new_text)
            if rel not in changed:
                changed.append(rel)
    return changed


def check(root: Path, version: str) -> list[str]:
    problems = []
    for rel, pattern, exact in TARGETS:
        path = root / rel
        try:
            text = read_text(path)
        except OSError as exc:
            problems.append(f"{rel}: cannot read ({exc})")
            continue
        found = [m.group("v") for m in re.finditer(pattern, text)]
        if exact is not None and len(found) != exact:
            problems.append(
                f"{rel}: expected {exact} version literal(s), "
                f"found {len(found)}")
            continue
        if not found:
            problems.append(f"{rel}: no version literal found")
            continue
        stale = sorted({value for value in found if value != version})
        if stale:
            problems.append(f"{rel}: {', '.join(stale)} != {version}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Set or verify the project version across the tree.")
    parser.add_argument("version", nargs="?",
                        help="new version, e.g. 0.1.1")
    parser.add_argument("--sync", action="store_true",
                        help="rewrite the derived copies from VERSION")
    parser.add_argument("--check", action="store_true",
                        help="verify the derived copies match VERSION")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT,
                        help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    modes = [bool(args.version), args.sync, args.check]
    if sum(modes) != 1:
        parser.error("give a version, --sync, or --check (one of them)")

    if args.version is not None:
        if not SEMVER_RE.match(args.version):
            parser.error(f"{args.version!r} is not MAJOR.MINOR.PATCH")
        write_text(args.root / VERSION_FILE, args.version + "\n")
        version = args.version
        print(f"VERSION -> {version}")
        changed = sync(args.root, version)
        for rel in changed:
            print(f"  updated {rel}")
        return 0

    version = read_version(args.root)

    if args.sync:
        changed = sync(args.root, version)
        for rel in changed:
            print(f"  updated {rel}")
        if not changed:
            print(f"all copies already at {version}")
        return 0

    problems = check(args.root, version)
    if problems:
        print(f"version mismatch against VERSION={version}:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print("run 'make bump VERSION=<version>' to resync", file=sys.stderr)
        return 1

    print(f"all copies match VERSION={version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
