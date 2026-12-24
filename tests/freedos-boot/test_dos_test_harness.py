import importlib.util
from pathlib import Path
import unittest
import tempfile

spec = importlib.util.spec_from_file_location('dos_test_harness', Path(__file__).with_name('dos_test_harness.py'))
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)


class WaitTests(unittest.TestCase):
    def test_immediate_and_alternative(self):
        self.assertEqual(harness.wait_for(lambda: 'ready', lambda _: self.fail(), ('no', 'ready'), 5, 2), 0)

    def test_final_short_slice(self):
        steps = []
        self.assertEqual(harness.wait_for(lambda: 'ready' if sum(steps)==5 else '', steps.append, 'ready', 5, 3), 5)
        self.assertEqual(steps, [3, 2])

    def test_timeout_and_invalid_budget(self):
        with self.assertRaisesRegex(TimeoutError, '(?s)missing.*last screen'):
            harness.wait_for(lambda: 'last screen', lambda _: None, 'missing', 0, 1)
        for limit, step in ((-1, 1), (1, 0)):
            with self.assertRaises(ValueError):
                harness.wait_for(lambda: '', lambda _: None, 'x', limit, step)

    def test_build_disk_keeps_input_unchanged(self):
        builder = harness._module('fixture_builder', Path(__file__).with_name('make_image.py'))
        source = builder.build(bytes(builder.BPS), [('KERNEL.SYS', b'kernel'), ('COMMAND.COM', b'shell'), ('COPYING', b'license')])
        # The fixture builder keeps the supplied boot sector; add a matching BPB.
        boot = bytearray(source)
        import struct
        struct.pack_into('<H', boot, 11, builder.BPS)
        struct.pack_into('<H', boot, 14, builder.RSVD)
        boot[16] = builder.NFATS
        struct.pack_into('<H', boot, 17, builder.ROOTN)
        struct.pack_into('<H', boot, 22, builder.SPF)
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / 'source.img'
            image.write_bytes(boot)
            output = harness.build_disk(image, {'SAMPLE.TXT': b'hello'})
            self.assertEqual(image.read_bytes(), boot)
            self.assertEqual(builder.extract(output, 'SAMPLE.TXT'), b'hello')
            self.assertEqual(builder.extract(output, 'KERNEL.SYS'), b'kernel')

    def test_file_names_and_capacity(self):
        for name in ('KERNEL.SYS', 'bad/name', 'A\\B', 'A[1', 'TOOLONGNM.X', 'A.', '.A', 'A.B.C', ''):
            with self.subTest(name=name), self.assertRaises(ValueError):
                harness.validate_files({name: b'x'})
        with self.assertRaises(ValueError):
            harness.validate_files({'A': b'x', 'a': b'y'})
        with self.assertRaises(ValueError):
            harness.validate_files({'BIG.BIN': b'x' * (2 * 1024 * 1024)})
        self.assertEqual(harness.validate_files({'sample.txt': b'x'}), [('SAMPLE.TXT', b'x')])


if __name__ == '__main__':
    unittest.main()
