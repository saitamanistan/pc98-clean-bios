#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Load BASIC cases from the feature-organized TOML tests/cases directory."""
import os
import tomllib


def load_cases(directory):
    cases = []
    for parent, dirs, files in os.walk(directory):
        dirs.sort()
        for name in sorted(files):
            if name.endswith(".toml"):
                path = os.path.join(parent, name)
                with open(path, "rb") as stream:
                    file_cases = tomllib.load(stream)["case"]
                relative_parent = os.path.relpath(parent, directory)
                category = (os.path.basename(parent) if relative_parent != "."
                            else os.path.splitext(name)[0])
                for case in file_cases:
                    case.setdefault("category", category)
                cases.extend(file_cases)
    return cases
