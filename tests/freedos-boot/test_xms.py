import unittest
import run_freedos_boot_unicorn as runner


class XmsTest(unittest.TestCase):
    def test_mem_requires_result_and_return(self):
        row = "Extended (XMS) 15,199K 0K 15,199K"
        self.assertFalse(runner.mem_ok(runner.PROMPT + "MEM " + row))
        self.assertFalse(runner.mem_ok("Extended (XMS) 0K 0K 0K " + runner.PROMPT))
        self.assertTrue(runner.mem_ok(row + " " + runner.PROMPT))

    def test_guest_result(self):
        prompt = runner.PROMPT
        check = runner.xms_ok
        self.assertFalse(check("bytes extended memory detected" + prompt))
        self.assertFalse(check(prompt + "XMS=3BC0"))
        self.assertFalse(check("XMS=1000 " + prompt))
        self.assertTrue(check("XMS=3BC0 " + prompt))


if __name__ == "__main__":
    unittest.main()
