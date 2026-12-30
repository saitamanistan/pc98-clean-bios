"""Reusable headless FreeDOS(98) application test support.

Requires this checkout's C-backed BIOS harness and an externally supplied
FreeDOS boot image and BIOS banks. No caller-supplied image is modified.
"""
import ctypes
from functools import lru_cache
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

# PC-98 make codes aligned with bios/src/bios/keyboard.c and gui/back_console.py.
_MODIFIERS = {
    'SHIFT': (0x70, 0xF0),
    'GRPH': (0x73, 0xF3),
    'CTRL': (0x74, 0xF4),
}
_SPECIAL_KEYS = {
    'ESC': 0x00,
    'ESCAPE': 0x00,
    'BS': 0x0E,
    'BACKSPACE': 0x0E,
    'TAB': 0x0F,
    'ENTER': 0x1C,
    'RETURN': 0x1C,
    'SPACE': 0x34,
    'ROLLUP': 0x36,
    'PAGEDOWN': 0x36,
    'ROLLDOWN': 0x37,
    'PAGEUP': 0x37,
    'INS': 0x38,
    'INSERT': 0x38,
    'DEL': 0x39,
    'DELETE': 0x39,
    'UP': 0x3A,
    'LEFT': 0x3B,
    'RIGHT': 0x3C,
    'DOWN': 0x3D,
    'HOME': 0x3E,
    'CLR': 0x3E,
    'HELP': 0x3F,
    **{'F{}'.format(i): 0x61 + i for i in range(1, 11)},
}
_KB_LO = (
    "\x1b1234567890-^\\\x08\t"
    "qwertyuiop@[\r"
    "asdfghjkl;:]"
    "zxcvbnm,./\\ "
)
_CHAR_CODES = {ch.upper(): idx for idx, ch in enumerate(_KB_LO) if ch >= ' '}


@lru_cache(maxsize=None)
def _load_module_cached(name, path_str):
    spec = importlib.util.spec_from_file_location(name, path_str)
    if spec is None or spec.loader is None:
        raise ImportError('cannot load ' + path_str)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _module(name, path):
    return _load_module_cached(name, str(Path(path).resolve()))


def _builder():
    return _module('pc98_freedos_image', HERE / 'make_image.py')


def _floppy_data_sectors(builder):
    return builder.TOTSEC - (
        builder.RSVD + builder.NFATS * builder.SPF + builder.ROOTN * 32 // builder.BPS
    )


def key_sequence(spec):
    """Translate a key name (e.g. 'ENTER', 'F1', 'CTRL+C', 'SHIFT+TAB') to make/break codes."""
    if not isinstance(spec, str) or not spec:
        raise ValueError('key specification must be a nonempty string')
    parts = [part.upper() for part in spec.split('+')]
    if any(not part for part in parts):
        raise ValueError('invalid key specification: ' + spec)
    *mods, key = parts
    prefix, suffix = [], []
    for mod in mods:
        if mod not in _MODIFIERS:
            raise ValueError('unknown modifier: ' + mod)
        make, brk = _MODIFIERS[mod]
        prefix.append(make)
        suffix.insert(0, brk)
    if key in _SPECIAL_KEYS:
        code = _SPECIAL_KEYS[key]
    elif len(key) == 1 and key in _CHAR_CODES:
        code = _CHAR_CODES[key]
    else:
        raise ValueError('unknown key: ' + spec)
    return prefix + [code] + suffix


def validate_files(files):
    builder = _builder()
    bps = builder.BPS
    max_data = _floppy_data_sectors(builder)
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
        size += max(1, (len(data) + bps - 1) // bps)
        result.append((name, data))
    # Reserve slots for the kernel, shell, license, FDCONFIG.SYS, and AUTOEXEC.BAT;
    # final size is rechecked with the actual base files in build_disk().
    if len(result) + len(_RESERVED) > builder.ROOTN or size > max_data:
        raise ValueError('files exceed floppy capacity')
    return result


def wait_for(read_screen, run_slice, expected, limit, step, *, diagnose=None):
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
            diag = ''
            if diagnose is not None:
                info = diagnose()
                if info:
                    diag = '\n' + info
            raise TimeoutError('timed out waiting for {!r}{}\n{}'.format(expected, diag, screen))
        budget = min(step, limit - used)
        run_slice(budget)
        used += budget


def extract_file(image_bytes, name):
    """Extract a root-directory file from FAT12 floppy image bytes."""
    if not isinstance(name, str) or not name:
        raise ValueError('file name must be a nonempty string')
    builder = _builder()
    return builder.extract(image_bytes, name.upper())


def build_disk(source, files, *, autoexec=None):
    builder = _builder()
    extra = validate_files(files)
    if autoexec is not None and not isinstance(autoexec, bytes):
        raise ValueError('autoexec must be bytes')
    raw = Path(source).read_bytes()
    geometry = (builder.BPS, builder.RSVD, builder.NFATS, builder.ROOTN, builder.SPF)
    if len(raw) != builder.TOTSEC * builder.BPS or builder.parse_bpb(raw) != geometry:
        raise ValueError('unsupported FreeDOS boot image geometry')
    base = [(name, builder.extract(raw, name)) for name in ('KERNEL.SYS', 'COMMAND.COM', 'COPYING')]
    autoexec_bytes = builder.AUTOEXEC if autoexec is None else autoexec
    base += [('FDCONFIG.SYS', builder.FDCONFIG), ('AUTOEXEC.BAT', autoexec_bytes)]
    all_files = base + extra
    clusters = sum(max(1, (len(data) + builder.BPS - 1) // builder.BPS) for _, data in all_files)
    if len(all_files) > builder.ROOTN or clusters > _floppy_data_sectors(builder):
        raise ValueError('files exceed floppy capacity')
    return builder.build(raw[:builder.BPS], all_files)


def _read_kbd_rx(machine):
    kbd_rx = getattr(machine, 'kbd_rx', None)
    if kbd_rx is None:
        return b''
    if isinstance(kbd_rx, (bytes, bytearray, memoryview)):
        return bytes(kbd_rx)
    if len(kbd_rx) == 0:
        return b''
    lib = getattr(machine, '_lib', None)
    peek = getattr(lib, 'pc98_kbd_peek', None) if lib is not None else None
    if peek is not None:
        if hasattr(peek, 'argtypes'):
            peek.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
            peek.restype = ctypes.c_uint32
        cap = len(kbd_rx)
        buf = ctypes.create_string_buffer(cap)
        n = peek(machine._c, buf, cap)
        return bytes(buf.raw[:n])
    raise RuntimeError(
        'cannot snapshot non-empty keyboard queue: C backend does not expose pc98_kbd_peek'
    )


def _write_kbd_rx(machine, data):
    kbd_rx = getattr(machine, 'kbd_rx', None)
    if kbd_rx is None:
        return
    if hasattr(kbd_rx, 'clear') and hasattr(kbd_rx, 'extend'):
        kbd_rx.clear()
        if data:
            kbd_rx.extend(data)
    else:
        machine.kbd_rx = bytes(data)


class DosSnapshot:
    """In-memory machine + private floppy snapshot for fast multi-test reuse."""
    def __init__(self, lib, raw_snap, disk_bytes, kbd_rx):
        self._lib = lib
        self._snap = raw_snap
        self.disk_bytes = disk_bytes
        self.kbd_rx = bytes(kbd_rx)

    def close(self):
        if self._snap:
            free = self._lib.pc98_snapshot_free
            if hasattr(free, 'argtypes'):
                free.argtypes = [ctypes.c_void_p]
            free(self._snap)
            self._snap = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


class DosSession:
    """Context-managed one-boot session. Use only on a private test floppy."""
    def __init__(
        self,
        banks,
        image,
        files,
        *,
        slice_instructions=1_000_000,
        autoexec=None,
        gfx_enabled=False,
        audio_enabled=False,
        log_ports=False,
    ):
        if slice_instructions <= 0:
            raise ValueError('slice must be positive')
        self.banks, self.image, self.files = Path(banks), Path(image), files
        self.slice_instructions = slice_instructions
        self.autoexec = autoexec
        self.gfx_enabled = bool(gfx_enabled)
        self.audio_enabled = bool(audio_enabled)
        self.log_ports = bool(log_ports)
        self._temp = None
        self._disk_path = None
        self.machine = None
        self._saved_backend = None
        self._added_sys_path = None

    def __enter__(self):
        self._saved_backend = os.environ.get('PC98_BIOS_BACKEND')
        os.environ['PC98_BIOS_BACKEND'] = 'c'
        bios_dir = str(ROOT / 'unicorn-harness' / 'bios')
        if bios_dir not in sys.path:
            sys.path.insert(0, bios_dir)
            self._added_sys_path = bios_dir
        try:
            self.boot = _module('pc98_freedos_boot', HERE / 'run_freedos_boot_unicorn.py')
            banks = self.boot.bios_harness.load_banks(str(self.banks))
            if banks is None:
                raise ValueError('incomplete BIOS bank set')
            disk_data = build_disk(self.image, self.files, autoexec=self.autoexec)
            self._temp = tempfile.TemporaryDirectory(prefix='pc98-dos-test-')
            self._disk_path = Path(self._temp.name) / 'test.img'
            self._disk_path.write_bytes(disk_data)
            self.machine = self.boot.bios_harness.CMachine(
                banks,
                media=None,
                gdc_vsync=True,
                gdc_vsync_period=200,
                gfx_enabled=self.gfx_enabled,
                log_ports=self.log_ports,
                audio_enabled=self.audio_enabled,
            )
            self.machine.load_fd_file(str(self._disk_path))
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
        self._disk_path = None
        if self._temp is not None:
            self._temp.cleanup()
            self._temp = None
        if self._saved_backend is None:
            os.environ.pop('PC98_BIOS_BACKEND', None)
        else:
            os.environ['PC98_BIOS_BACKEND'] = self._saved_backend
        self._saved_backend = None
        if self._added_sys_path is not None:
            try:
                sys.path.remove(self._added_sys_path)
            except ValueError:
                pass
            self._added_sys_path = None

    def _diagnose(self):
        if self.machine is None:
            return ''
        try:
            bh = self.boot.bios_harness
            uc = self.machine.uc
            cs = uc.reg_read(bh.UC_X86_REG_CS)
            ip = uc.reg_read(bh.UC_X86_REG_IP)
            ax = uc.reg_read(bh.UC_X86_REG_AX)
            bx = uc.reg_read(bh.UC_X86_REG_BX)
            cx = uc.reg_read(bh.UC_X86_REG_CX)
            dx = uc.reg_read(bh.UC_X86_REG_DX)
            return (
                'CS:IP={:04X}:{:04X} AX={:04X} BX={:04X} CX={:04X} DX={:04X}'
                .format(cs, ip, ax, bx, cx, dx)
            )
        except Exception:
            return ''

    def screen(self):
        return self.boot.screen_text(self.machine)

    def wait(self, expected, *, budget=200_000_000):
        return wait_for(
            self.screen,
            lambda n: self.boot.run_slice(self.machine, n),
            expected,
            budget,
            self.slice_instructions,
            diagnose=self._diagnose,
        )

    def command(self, text):
        self.boot.type_command(self.machine, text)

    def press(self, key_spec, *, step_instructions=100_000, settle_instructions=300_000):
        """Inject a named key or modifier combo (e.g. 'ENTER', 'UP', 'F1', 'CTRL+C')."""
        for code in key_sequence(key_spec):
            self.machine.kbd_rx += bytes([code])
            self.machine._intr_hook(self.machine.uc, 0x09, None)
            self.boot.run_slice(self.machine, step_instructions)
        if settle_instructions:
            self.boot.run_slice(self.machine, settle_instructions)

    def disk_bytes(self):
        """Return the current bytes of the private writable floppy image."""
        if self._disk_path is None:
            raise RuntimeError('session is not active')
        if self.machine is not None:
            lib = self.machine._lib
            save_fd = lib.pc98_fdc_save_file
            if hasattr(save_fd, 'argtypes'):
                save_fd.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
                save_fd.restype = ctypes.c_int
            save_fd(self.machine._c, None)
        return self._disk_path.read_bytes()

    def read_file(self, name):
        """Read a root-directory file back from the private writable floppy."""
        return extract_file(self.disk_bytes(), name)

    def snapshot(self):
        """Capture CPU, memory, device state, keyboard queue, and private floppy bytes."""
        if self.machine is None or self._disk_path is None:
            raise RuntimeError('session is not active')
        lib = self.machine._lib
        capture = lib.pc98_snapshot_capture
        if hasattr(capture, 'argtypes'):
            capture.argtypes = [ctypes.c_void_p]
            capture.restype = ctypes.c_void_p
        raw_snap = capture(self.machine._c)
        if not raw_snap:
            raise RuntimeError('pc98_snapshot_capture failed')
        try:
            kbd_rx = _read_kbd_rx(self.machine)
            disk = self.disk_bytes()
            return DosSnapshot(lib, raw_snap, disk, kbd_rx)
        except BaseException:
            free = lib.pc98_snapshot_free
            if hasattr(free, 'argtypes'):
                free.argtypes = [ctypes.c_void_p]
            free(raw_snap)
            raise

    def restore(self, snap):
        """Restore a snapshot captured by snapshot() without rebooting FreeDOS."""
        if self.machine is None or self._disk_path is None:
            raise RuntimeError('session is not active')
        if not snap._snap:
            raise RuntimeError('snapshot has been closed')
        lib = self.machine._lib
        restore = lib.pc98_snapshot_restore
        if hasattr(restore, 'argtypes'):
            restore.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            restore.restype = ctypes.c_int
        if restore(self.machine._c, snap._snap) != 0:
            raise RuntimeError('pc98_snapshot_restore failed')
        self._disk_path.write_bytes(snap.disk_bytes)
        self.machine.load_fd_file(str(self._disk_path))
        set_wp = lib.pc98_fdc_set_write_protect
        if hasattr(set_wp, 'argtypes'):
            set_wp.argtypes = [ctypes.c_void_p, ctypes.c_int]
        set_wp(self.machine._c, 0)
        _write_kbd_rx(self.machine, snap.kbd_rx)
