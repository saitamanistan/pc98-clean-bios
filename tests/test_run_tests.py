import importlib.util
import os
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "run_tests.py")
SPEC = importlib.util.spec_from_file_location("matrix_runner", SCRIPT)
RUNNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)


class BasicCategoryParsingTests(unittest.TestCase):
    def test_counts_results_under_each_category_heading(self):
        output = """[Language]
PASS hello/run
FAIL arithmetic/run
  expected: '1'
[Graphics]
PASS pset/run
/repo/basic/tools/rom_test_suite.py
[Graphics]
FAIL pset/run
"""

        self.assertEqual(RUNNER.parse_basic_categories(output), {
            "BASIC CPU / Language": (1, 2),
            "BASIC CPU / Graphics": (1, 1),
            "BASIC + BIOS ROM / Graphics": (0, 1),
        })


if __name__ == "__main__":
    unittest.main()
