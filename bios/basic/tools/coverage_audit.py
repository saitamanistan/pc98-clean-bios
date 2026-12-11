#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Report ROM BASIC words that lack a current executable test fixture.

This is a lexical presence audit, not a semantic coverage proof. It scans
inventory words in each test's BASIC source and cold-start input, then reports
whether that case has an execution mode or LIST-only assertion.
"""
import collections
import pathlib
import re
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[3]
INVENTORY = ROOT / "spec/basic/inventory.md"
CASE_DIR = ROOT / "bios/basic/tests/cases"
EXEC_MODES = ("run", "cold", "serial", "memory")


def inventory_rows():
    rows = []
    for line in INVENTORY.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `"):
            continue
        fields = [field.strip() for field in line.strip("|").split("|")]
        if fields[1] == "ROM":
            rows.append((fields[0].strip("`"), fields[2]))
    return rows


def case_rows():
    rows = []
    paths = sorted(CASE_DIR.rglob("*.toml"))
    for path in paths:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        for case in data["case"]:
            parts = [case.get("source", "")]
            for mode in ("cold", "serial", "memory"):
                value = case.get(mode)
                if isinstance(value, dict):
                    parts.append(value.get("keys", ""))
            rows.append((case["name"], case, "\n".join(parts)))
    return paths, rows


def word_pattern(word):
    phrase = r"\s+".join(re.escape(part) for part in word.split())
    return re.compile(r"(?<![A-Za-z0-9_])" + phrase + r"(?![A-Za-z0-9_])",
                      re.IGNORECASE)


def main():
    words = inventory_rows()
    paths, cases = case_rows()
    without_execution = collections.defaultdict(list)
    list_only = collections.defaultdict(list)
    with_execution = collections.defaultdict(list)

    for word, kind in words:
        pattern = word_pattern(word)
        executable = []
        listed = []
        for name, case, fixture_text in cases:
            if not pattern.search(fixture_text):
                continue
            if any(mode in case for mode in EXEC_MODES):
                executable.append(name)
            if "list" in case:
                listed.append(name)
        if executable:
            with_execution[kind].append(word)
        elif listed:
            list_only[kind].append((word, listed))
        else:
            without_execution[kind].append(word)

    by_kind_status = collections.Counter()
    for kind, words_for_kind in with_execution.items():
        by_kind_status[(kind, "executable fixture")] = len(words_for_kind)
    for kind, words_for_kind in list_only.items():
        by_kind_status[(kind, "LIST only")] = len(words_for_kind)
    for kind, words_for_kind in without_execution.items():
        by_kind_status[(kind, "no fixture")] = len(words_for_kind)

    print(f"ROM reserved words: {len(words)}")
    print(f"Case files: {len(paths)}; case records: {len(cases)}")
    print("Word fixture presence (not semantic coverage):")
    for kind in ("statement", "function", "operator", "keyword"):
        values = [by_kind_status[(kind, status)] for status in
                  ("executable fixture", "LIST only", "no fixture")]
        if any(values):
            print(f"  {kind}: executable={values[0]}, list-only={values[1]}, "
                  f"none={values[2]}")
    print("Entries without an executable fixture:")
    for kind in ("statement", "function", "operator", "keyword"):
        if without_execution[kind]:
            print(f"  {kind}: {', '.join(without_execution[kind])}")
    print("Entries with LIST-only fixtures:")
    for kind in ("statement", "function", "operator", "keyword"):
        for word, names in list_only[kind]:
            print(f"  {word}: {', '.join(names)}")


if __name__ == "__main__":
    main()
