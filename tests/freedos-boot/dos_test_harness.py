"""Reusable headless FreeDOS(98) application test support.

Requires this checkout's C-backed BIOS harness and an externally supplied
FreeDOS boot image and BIOS banks. No caller-supplied image is modified.
"""
import ctypes
import importlib.util
import os
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
_RESERVED = {'KERNEL.SYS', 'COMMAND.COM', 'COPYING', 'FDCONFIG.SYS', 'AUTOEXEC.BAT'}
_NAME = re.compile(r"[A-Z0-9_$%'@\-~`!(){}^#&]{1,8}(?:\.[A-Z0-9_$%'@\-~`!(){}^#&]{1,3})?\Z")


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError('cannot load ' + str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_files(files):
    result, names, size = [], set(_RESERVED), 0
    for name, data in files.items():
        if not isinstance(name, str):
            raise ValueError('file name must be a string')
        name = name.upper()
        if not _NAME.fullmatch(name) or name in names:
            raise ValueError('invalid or duplicate 8.3 file name: ' + name)
        if not isinstance(data, bytes):
            raise ValueError('file contents must be bytes')
        names.add(name)
        size += max(1, (len(data) + 1023) // 1024)
        result.append((name, data))
    # Leave room for the kernel and shell; final size is checked with actual files.
    if len(result) + len(_RESERVED) > 192 or size > 1221:
        raise ValueError('files exceed floppy capacity')
    return result


def wait_for(read_screen, run_slice, expected, limit, step):
    if limit < 0 or step <= 0:
        raise ValueError('invalid instruction budget')
    choices = (expected,) if isinstance(expected, str) else tuple(expected)
    if not choices or any(not isinstance(x, str) or not x for x in choices):
        raise ValueError('expected text must be nonempty')
    used = 0
    while True:
        screen = read_screen()
        if any(item in screen for item in choices):
            return used
        if used >= limit:
            raise TimeoutError('timed out waiting for {!r}\n{}'.format(expected, screen))
        budget = min(step, limit - used)
        run_slice(budget)
        used += budget


def build_disk(source, files):
    builder = _module('pc98_freedos_image', HERE / 'make_image.py')
    extra = validate_files(files)
    raw = Path(source).read_bytes()
    geometry = (builder.BPS, builder.RSVD, builder.NFATS, builder.ROOTN, builder.SPF)
    if len(raw) != builder.TOTSEC * builder.BPS or builder.parse_bpb(raw) != geometry:
        raise ValueError('unsupported FreeDOS boot image geometry')
    # extract() raises SystemExit on a missing file; expose a regular exception.
    try:
        base = [(name, builder.extract(raw, name)) for name in ('KERNEL.SYS', 'COMMAND.COM', 'COPYING')]
    except SystemExit as exc:
        raise ValueError(str(exc)) from exc
    base += [('FDCONFIG.SYS', builder.FDCONFIG), ('AUTOEXEC.BAT', builder.AUTOEXEC)]
    all_files = base + extra
    clusters = sum(max(1, (len(data) + builder.BPS - 1) // builder.BPS) for _, data in all_files)
    data_sectors = builder.TOTSEC - (builder.RSVD + builder.NFATS * builder.SPF + builder.ROOTN * 32 // builder.BPS)
    if len(all_files) > builder.ROOTN or clusters > data_sectors:
        raise ValueError('files exceed floppy capacity')
    return builder.build(raw[:builder.BPS], all_files)


class DosSession:
    """Context-managed one-boot session. Use only on a private test floppy."""
    def __init__(self, banks, image, files, *, slice_instructions=250000):
        if slice_instructions <= 0:
            raise ValueError('slice must be positive')
        self.banks, self.image, self.files = Path(banks), Path(image), files
        self.slice_instructions = slice_instructions
        self._temp = None
        self.machine = None

    def __enter__(self):
        os.environ['PC98_BIOS_BACKEND'] = 'c'
        sys.path.insert(0, str(ROOT / 'unicorn-harness' / 'bios'))
        self.boot = _module('pc98_freedos_boot', HERE / 'run_freedos_boot_unicorn.py')
        banks = self.boot.bios_harness.load_banks(str(self.banks))
        if banks is None:
            raise ValueError('incomplete BIOS bank set')
        disk_data = build_disk(self.image, self.files)
        self._temp = tempfile.TemporaryDirectory(prefix='pc98-dos-test-')
        try:
            disk = Path(self._temp.name) / 'test.img'
            disk.write_bytes(disk_data)
            self.machine = self.boot.bios_harness.CMachine(banks, media=None, gdc_vsync=True, gdc_vsync_period=200)
            self.machine.load_fd_file(str(disk))
            lib = self.machine._lib
            lib.pc98_fdc_set_write_protect.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib.pc98_fdc_set_write_protect(self.machine._c, 0)
            self.machine.run(0xF800, 0x7FF0, budget=self.slice_instructions)
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, exc_type, exc, tb):
        self.machine = None
        if self._temp is not None:
            self._temp.cleanup()
            self._temp = None

    def screen(self):
        return self.boot.screen_text(self.machine)

    def wait(self, expected, *, budget=200000000):
        return wait_for(self.screen, lambda n: self.boot.run_slice(self.machine, n),
                        expected, budget, self.slice_instructions)

    def command(self, text):
        self.boot.type_command(self.machine, text)
