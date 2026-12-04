#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Load BASIC cases from the feature-organized tests/cases directory."""
import json
import os


def load_cases(directory):
    cases = []
    for parent, dirs, files in os.walk(directory):
        dirs.sort()
        for name in sorted(files):
            if name.endswith(".json"):
                path = os.path.join(parent, name)
                with open(path, encoding="utf-8") as stream:
                    cases.extend(json.load(stream))
    return cases
