import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('dos_test_harness', Path(__file__).with_name('dos_test_harness.py'))
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)


def _make_sample_boot_image(builder):
    source = builder.build(
        bytes(builder.BPS),
        [('KERNEL.SYS', b'kernel'), ('COMMAND.COM', b'shell'), ('COPYING', b'license')],
    )
    boot = bytearray(source)
    struct.pack_into('<H', boot, 11, builder.BPS)
    struct.pack_into('<H', boot, 14, builder.RSVD)
    boot[16] = builder.NFATS
    struct.pack_into('<H', boot, 17, builder.ROOTN)
    struct.pack_into('<H', boot, 22, builder.SPF)
    return bytes(boot)


class WaitTests(unittest.TestCase):
    def test_immediate_and_alternative(self):
        self.assertEqual(harness.wait_for(lambda: 'ready', lambda _: self.fail(), ('no', 'ready'), 5, 2), 0)

    def test_final_short_slice(self):
        steps = []
        self.assertEqual(harness.wait_for(lambda: 'ready' if sum(steps) == 5 else '', steps.append, 'ready', 5, 3), 5)
        self.assertEqual(steps, [3, 2])

    def test_timeout_and_invalid_budget(self):
        with self.assertRaisesRegex(TimeoutError, '(?s)missing.*last screen'):
            harness.wait_for(lambda: 'last screen', lambda _: None, 'missing', 0, 1)
        for limit, step in ((-1, 1), (1, 0)):
            with self.assertRaises(ValueError):
                harness.wait_for(lambda: '', lambda _: None, 'x', limit, step)

    def test_timeout_includes_diagnostics(self):
        with self.assertRaisesRegex(TimeoutError, '(?s)missing.*CS:IP=0060:0100.*last screen'):
            harness.wait_for(
                lambda: 'last screen',
                lambda _: None,
                'missing',
                0,
                1,
                diagnose=lambda: 'CS:IP=0060:0100',
            )

    def test_default_slice_instructions(self):
        session = harness.DosSession('banks', 'source.img', {})
        self.assertEqual(session.slice_instructions, 1_000_000)

    def test_default_minimal_ci_flags_and_opt_in(self):
        minimal = harness.DosSession('banks', 'source.img', {})
        self.assertFalse(minimal.gfx_enabled)
        self.assertFalse(minimal.audio_enabled)
        self.assertFalse(minimal.log_ports)

        full = harness.DosSession(
            'banks',
            'source.img',
            {},
            gfx_enabled=True,
            audio_enabled=True,
            log_ports=True,
        )
        self.assertTrue(full.gfx_enabled)
        self.assertTrue(full.audio_enabled)
        self.assertTrue(full.log_ports)

    def test_snapshot_and_restore_roundtrip_without_reboot(self):
        events = []

        class FakeLib:
            def pc98_snapshot_capture(self, ptr):
                events.append(('capture', ptr))
                return 0x1234

            def pc98_snapshot_restore(self, ptr, snap):
                events.append(('restore', ptr, snap))
                return 0

            def pc98_snapshot_free(self, snap):
                events.append(('free', snap))

            def pc98_fdc_save_file(self, ptr, path):
                events.append(('save_fd', ptr, path))
                return 0

            def pc98_fdc_set_write_protect(self, ptr, wp):
                events.append(('wp', ptr, wp))

        class FakeMachine:
            def __init__(self):
                self._lib = FakeLib()
                self._c = 0x5678
                self.kbd_rx = b'AB'

            def load_fd_file(self, path):
                events.append(('load_fd', path))

        with tempfile.TemporaryDirectory() as temp:
            disk = Path(temp) / 'test.img'
            disk.write_bytes(b'clean-disk')
            session = harness.DosSession('banks', 'source.img', {})
            session._disk_path = disk
            session.machine = FakeMachine()

            snap = session.snapshot()
            disk.write_bytes(b'dirty-disk')
            session.machine.kbd_rx = b'ZZ'

            session.restore(snap)
            self.assertEqual(disk.read_bytes(), b'clean-disk')
            self.assertEqual(session.machine.kbd_rx, b'AB')

            snap.close()
            self.assertIn(('capture', 0x5678), events)
            self.assertIn(('restore', 0x5678, 0x1234), events)
            self.assertIn(('load_fd', str(disk)), events)
            self.assertIn(('wp', 0x5678, 0), events)
            self.assertIn(('free', 0x1234), events)

    def test_snapshot_and_restore_with_queue_proxy_empty_and_nonempty(self):
        class QueueProxy:
            def __init__(self, initial=b''):
                self.buf = bytearray(initial)

            def append(self, val):
                self.buf.append(val & 0xFF)

            def extend(self, data):
                self.buf.extend(data)

            def clear(self):
                self.buf.clear()

            def __len__(self):
                return len(self.buf)

            def __bool__(self):
                return len(self.buf) > 0

        class FakeLib:
            def __init__(self, with_peek=False):
                self.with_peek = with_peek
                self.freed = []
                if with_peek:
                    self.pc98_kbd_peek = self._peek

            def _peek(self, ptr, out_buf, cap):
                data = bytes(self._queue.buf)[:cap]
                out_buf[:len(data)] = data
                return len(data)

            def pc98_snapshot_capture(self, ptr):
                return 0x2222

            def pc98_snapshot_restore(self, ptr, snap):
                return 0

            def pc98_snapshot_free(self, snap):
                self.freed.append(snap)

            def pc98_fdc_save_file(self, ptr, path):
                return 0

            def pc98_fdc_set_write_protect(self, ptr, wp):
                pass

        class FakeMachine:
            def __init__(self, lib, proxy):
                self._lib = lib
                self._c = 0x1111
                self.kbd_rx = proxy
                lib._queue = proxy

            def load_fd_file(self, path):
                pass

        with tempfile.TemporaryDirectory() as temp:
            disk = Path(temp) / 'test.img'
            disk.write_bytes(b'clean')

            # Empty _ByteQueueProxy without peek must succeed and keep proxy on restore.
            proxy = QueueProxy(b'')
            lib = FakeLib(with_peek=False)
            session = harness.DosSession('banks', 'source.img', {})
            session._disk_path = disk
            session.machine = FakeMachine(lib, proxy)

            snap = session.snapshot()
            self.assertEqual(snap.kbd_rx, b'')
            proxy.extend(b'\x1C')
            session.restore(snap)
            self.assertIs(session.machine.kbd_rx, proxy)
            self.assertEqual(bytes(proxy.buf), b'')
            snap.close()
            self.assertEqual(lib.freed, [0x2222])

            # Non-empty proxy without peek must fail clearly and free the captured snapshot.
            proxy_nonempty = QueueProxy(b'\x1C\x3A')
            lib_no_peek = FakeLib(with_peek=False)
            session.machine = FakeMachine(lib_no_peek, proxy_nonempty)
            with self.assertRaises(RuntimeError):
                session.snapshot()
            self.assertEqual(lib_no_peek.freed, [0x2222])

            # Non-empty proxy WITH peek saves and restores exact bytes without replacing proxy.
            proxy_peek = QueueProxy(b'\x1C\x3A')
            lib_peek = FakeLib(with_peek=True)
            session.machine = FakeMachine(lib_peek, proxy_peek)
            snap2 = session.snapshot()
            self.assertEqual(snap2.kbd_rx, b'\x1C\x3A')
            proxy_peek.clear()
            proxy_peek.extend(b'\x00')
            session.restore(snap2)
            self.assertIs(session.machine.kbd_rx, proxy_peek)
            self.assertEqual(bytes(proxy_peek.buf), b'\x1C\x3A')
            snap2.close()
            self.assertEqual(lib_peek.freed, [0x2222])

    def test_snapshot_frees_raw_handle_on_disk_error(self):
        freed = []

        class FakeLib:
            def pc98_snapshot_capture(self, ptr):
                return 0x9999

            def pc98_snapshot_free(self, snap):
                freed.append(snap)

            def pc98_fdc_save_file(self, ptr, path):
                raise OSError('disk read failed')

        class FakeMachine:
            def __init__(self):
                self._lib = FakeLib()
                self._c = 0x1111
                self.kbd_rx = b''

        with tempfile.TemporaryDirectory() as temp:
            disk = Path(temp) / 'test.img'
            disk.write_bytes(b'data')
            session = harness.DosSession('banks', 'source.img', {})
            session._disk_path = disk
            session.machine = FakeMachine()
            with self.assertRaises(OSError):
                session.snapshot()
            self.assertEqual(freed, [0x9999])


class DiskAndKeyTests(unittest.TestCase):
    def test_build_disk_keeps_input_unchanged(self):
        builder = harness._module('fixture_builder', Path(__file__).with_name('make_image.py'))
        boot = _make_sample_boot_image(builder)
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / 'source.img'
            image.write_bytes(boot)
            output = harness.build_disk(image, {'SAMPLE.TXT': b'hello'})
            self.assertEqual(image.read_bytes(), boot)
            self.assertEqual(builder.extract(output, 'SAMPLE.TXT'), b'hello')
            self.assertEqual(builder.extract(output, 'KERNEL.SYS'), b'kernel')

    def test_build_disk_custom_autoexec(self):
        builder = harness._module('fixture_builder', Path(__file__).with_name('make_image.py'))
        boot = _make_sample_boot_image(builder)
        custom = b'@ECHO OFF\r\nTEST.COM\r\n\x1a'
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / 'source.img'
            image.write_bytes(boot)
            output = harness.build_disk(image, {'TEST.COM': b'\xC3'}, autoexec=custom)
            self.assertEqual(image.read_bytes(), boot)
            self.assertEqual(harness.extract_file(output, 'AUTOEXEC.BAT'), custom)
            self.assertEqual(harness.extract_file(output, 'TEST.COM'), b'\xC3')
            with self.assertRaises(ValueError):
                harness.extract_file(output, 'MISSING.TXT')
            with self.assertRaises(ValueError):
                harness.build_disk(image, {}, autoexec='not bytes')

    def test_file_names_and_capacity(self):
        for name in ('KERNEL.SYS', 'bad/name', 'A\\B', 'A[1', 'TOOLONGNM.X', 'A.', '.A', 'A.B.C', ''):
            with self.subTest(name=name), self.assertRaises(ValueError):
                harness.validate_files({name: b'x'})
        with self.assertRaises(ValueError):
            harness.validate_files({'A': b'x', 'a': b'y'})
        with self.assertRaises(ValueError):
            harness.validate_files({'BIG.BIN': b'x' * (2 * 1024 * 1024)})
        self.assertEqual(harness.validate_files({'sample.txt': b'x'}), [('SAMPLE.TXT', b'x')])

    def test_module_loader_caches(self):
        path = Path(__file__).with_name('make_image.py')
        first = harness._module('pc98_freedos_image', path)
        second = harness._module('pc98_freedos_image', path)
        self.assertIs(first, second)

    def test_key_sequence_special_and_modifiers(self):
        self.assertEqual(harness.key_sequence('ENTER'), [0x1C])
        self.assertEqual(harness.key_sequence('ESC'), [0x00])
        self.assertEqual(harness.key_sequence('BS'), [0x0E])
        self.assertEqual(harness.key_sequence('BACKSPACE'), [0x0E])
        self.assertEqual(harness.key_sequence('UP'), [0x3A])
        self.assertEqual(harness.key_sequence('DOWN'), [0x3D])
        self.assertEqual(harness.key_sequence('LEFT'), [0x3B])
        self.assertEqual(harness.key_sequence('RIGHT'), [0x3C])
        self.assertEqual(harness.key_sequence('F1'), [0x62])
        self.assertEqual(harness.key_sequence('F10'), [0x6B])
        self.assertEqual(harness.key_sequence('ROLLUP'), [0x36])
        self.assertEqual(harness.key_sequence('PAGEDOWN'), [0x36])
        self.assertEqual(harness.key_sequence('ROLLDOWN'), [0x37])
        self.assertEqual(harness.key_sequence('PAGEUP'), [0x37])
        self.assertEqual(harness.key_sequence('SHIFT+TAB'), [0x70, 0x0F, 0xF0])
        self.assertEqual(harness.key_sequence('CTRL+C'), [0x74, 0x2B, 0xF4])
        self.assertEqual(harness.key_sequence('GRPH+UP'), [0x73, 0x3A, 0xF3])
        for bad in ('', 'UNKNOWN_KEY', 'META+A', 'CTRL+'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                harness.key_sequence(bad)


if __name__ == '__main__':
    unittest.main()
