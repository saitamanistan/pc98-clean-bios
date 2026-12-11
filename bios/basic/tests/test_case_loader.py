# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
import importlib.util
import os
import tempfile
import unittest

TOOLS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "tools"))
SPEC = importlib.util.spec_from_file_location(
    "basic_case_loader", os.path.join(TOOLS, "case_loader.py"))
CASE_LOADER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CASE_LOADER)
load_cases = CASE_LOADER.load_cases


class CaseLoaderTests(unittest.TestCase):
    def test_loads_toml_cases_with_multiline_basic_and_sorted_files(self):
        with tempfile.TemporaryDirectory() as directory:
            os.makedirs(os.path.join(directory, "nested"))
            with open(os.path.join(directory, "nested", "second.toml"), "w",
                      encoding="utf-8") as stream:
                stream.write("""[[case]]
name = "second"
source = '''10 PRINT 2
20 END'''
run = ''' 2 
'''
""")
            with open(os.path.join(directory, "first.toml"), "w",
                      encoding="utf-8") as stream:
                stream.write("""[[case]]
name = "first"
source = '''10 PRINT 1
20 END'''
run = ''' 1 
'''
""")

            cases = load_cases(directory)

        self.assertEqual([case["name"] for case in cases], ["first", "second"])
        self.assertEqual(cases[0]["source"], "10 PRINT 1\n20 END")
        self.assertEqual(cases[1]["source"], "10 PRINT 2\n20 END")
        self.assertEqual(cases[0]["run"], " 1 \n")
        self.assertEqual(cases[1]["run"], " 2 \n")

    def test_assigns_display_category_from_case_file_group(self):
        with tempfile.TemporaryDirectory() as directory:
            os.makedirs(os.path.join(directory, "functions"))
            with open(os.path.join(directory, "control-flow.toml"), "w",
                      encoding="utf-8") as stream:
                stream.write('[[case]]\nname = "branch"\n')
            with open(os.path.join(directory, "functions", "left.toml"), "w",
                      encoding="utf-8") as stream:
                stream.write('[[case]]\nname = "left"\n')

            cases = load_cases(directory)

        self.assertEqual([case["category"] for case in cases],
                         ["control-flow", "functions"])


if __name__ == "__main__":
    unittest.main()
