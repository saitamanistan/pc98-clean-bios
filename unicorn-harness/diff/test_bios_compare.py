# SPDX-License-Identifier: GPL-2.0-or-later
import unittest
import tempfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))


class CompareTests(unittest.TestCase):
    def test_observations(self):
        import bios_compare as b
        a = {"ax": 1, "flags": 2, "buffer": [1], "text": []}
        self.assertEqual(b.differences(a, a), {})
        self.assertEqual(b.differences(a, dict(a, ax=2)), {"ax": [1, 2]})
        self.assertIn("buffer", b.differences(a, dict(a, buffer=[0])))

    def test_incomplete(self):
        import bios_compare as b
        with tempfile.TemporaryDirectory() as tmp:
            result = b.run(Path(tmp), Path(tmp), "keyboard")
        self.assertEqual(result["status"], "unavailable")
        self.assertNotIn("equal", result)

    def test_reject_missing_handler(self):
        import bios_compare as b

        class Empty:
            def mem_read(self, address, size):
                return bytes(size)

        with self.assertRaisesRegex(RuntimeError, "vector"):
            b.probe(Empty(), None, 0x18, {"ax": 0x200})


if __name__ == "__main__":
    unittest.main()
