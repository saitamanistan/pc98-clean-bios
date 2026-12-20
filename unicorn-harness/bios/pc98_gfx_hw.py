# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared PC-98 GRCG and graphic uPD7220 GDC stub for Unicorn harnesses.

The device runs on one of two backends.  The default is the C fast path
(libpc98_gfx_hw.so, built from pc98_gfx_c.c) whose IN/OUT and VRAM hooks
run inside Unicorn without a Python callback per instruction; graphics
and BASIC runs spend most of their emulated time on those hooks.  The
pure-Python model below is kept as the reference implementation and as
the fallback when the shared library cannot be built (for example on
Windows, or with PC98_GFX_BACKEND=python).
"""

import ctypes
import os
import subprocess
import sys
import weakref

from unicorn import UC_HOOK_INSN, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.x86_const import UC_X86_INS_IN, UC_X86_INS_OUT

PLANE_BASES = (0xA8000, 0xB0000, 0xB8000, 0xE0000)
PLANE_SIZE = 0x8000

_DIR_MX = (0, 1, 1, 0, 0, -1, -1, 0)
_DIR_MY = (1, 0, 0, -1, -1, 0, 0, 1)
_DIR_DX = (1, 1, 1, 1, -1, -1, -1, -1)
_DIR_DY = (1, 1, -1, -1, -1, -1, 1, 1)

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORE_DIR = os.path.join(os.path.dirname(_HERE), "core")
_C_SOURCES = (
    os.path.join(_CORE_DIR, "pc98_gfx.c"),
    os.path.join(_CORE_DIR, "pc98_gfx.h"),
)
_C_LIBRARY = os.path.join(_CORE_DIR, "libunicorn_pc98.so")
_lib = None
_lib_checked = False


def _load_c_library():
    """Load (or build on demand) libpc98_gfx_hw.so, or return None.

    The library does not link libunicorn; the bundled libunicorn.so.2 is
    promoted to RTLD_GLOBAL first so its uc_* symbols resolve at load.
    """
    global _lib, _lib_checked
    if _lib_checked:
        return _lib
    _lib_checked = True
    if not sys.platform.startswith(("linux", "darwin")):
        return None
    try:
        if (not os.path.exists(_C_LIBRARY)
                or os.path.getmtime(_C_LIBRARY) < max(os.path.getmtime(s) for s in _C_SOURCES)):
            subprocess.run(
                ["make", "-C", _CORE_DIR, "PYTHON=" + sys.executable,
                 os.path.basename(_C_LIBRARY)],
                check=False, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
        if not os.path.exists(_C_LIBRARY):
            return None
        import unicorn
        pkg = os.path.dirname(unicorn.__file__)
        for name in ("libunicorn.so.2", "libunicorn.so"):
            path = os.path.join(pkg, "lib", name)
            if os.path.exists(path):
                ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
                break
        lib = ctypes.CDLL(_C_LIBRARY)
    except OSError:
        return None
    lib.gfx_create.restype = ctypes.c_void_p
    lib.gfx_create.argtypes = []
    lib.gfx_destroy.restype = None
    lib.gfx_destroy.argtypes = [ctypes.c_void_p]
    lib.gfx_attach.restype = None
    lib.gfx_attach.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
    lib.gfx_port_in.restype = ctypes.c_int
    lib.gfx_port_in.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                ctypes.POINTER(ctypes.c_uint32)]
    lib.gfx_port_out.restype = ctypes.c_int
    lib.gfx_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                 ctypes.c_uint32]
    lib.gfx_plane_read.restype = ctypes.c_uint32
    lib.gfx_plane_read.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_char_p,
                                   ctypes.c_uint32]
    lib.gfx_write_plane.restype = None
    lib.gfx_write_plane.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_uint32,
                                    ctypes.c_char_p, ctypes.c_uint32]
    lib.gfx_disp_bank.restype = ctypes.c_int
    lib.gfx_disp_bank.argtypes = [ctypes.c_void_p]
    lib.gfx_draw_bank.restype = ctypes.c_int
    lib.gfx_draw_bank.argtypes = [ctypes.c_void_p]
    lib.gfx_grcg_mode.restype = ctypes.c_int
    lib.gfx_grcg_mode.argtypes = [ctypes.c_void_p]
    lib.gfx_mode_68.restype = ctypes.c_int
    lib.gfx_mode_68.argtypes = [ctypes.c_void_p]
    lib.gfx_mode_6a.restype = ctypes.c_int
    lib.gfx_mode_6a.argtypes = [ctypes.c_void_p]
    lib.gfx_palette.restype = None
    lib.gfx_palette.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.gfx_vram_dirty.restype = ctypes.c_int
    lib.gfx_vram_dirty.argtypes = [ctypes.c_void_p, ctypes.c_int]
    _lib = lib
    return _lib


def _backend_request():
    return os.environ.get("PC98_GFX_BACKEND", "auto").strip().lower()


def available_backends():
    """Backend names Pc98GfxDevice can use, best first."""
    if _backend_request() == "python":
        return ("python",)
    if _load_c_library() is not None:
        return ("c", "python")
    return ("python",)


def _se14(v: int) -> int:
    v &= 0x3FFF
    return v - 0x4000 if (v & 0x2000) else v


def _vram_addr_to_plane(addr: int):
    for p, base in enumerate(PLANE_BASES):
        if base <= addr < base + PLANE_SIZE:
            return p, addr - base
    return None, 0


class Pc98GfxDevice:
    """Emulates PC-98 GRCG (7Ch/7Eh), graphic GDC (A0h/A2h), banks (A4h/A6h),
    mode (68h/6Ah), and digital palette (A8h..AEh) over Unicorn memory.

    backend="auto" uses the C fast path when available, "c" requires it,
    and "python" forces the reference model.  PC98_GFX_BACKEND overrides
    the default."""

    def __init__(self, backend=None, c_handle=None) -> None:
        self._uc = None
        self._mem_hooks = []
        self._finalizer = None
        self._c = None
        self._lib = None
        self._owns_c = True
        if c_handle is not None:
            lib = _load_c_library()
            if lib is None:
                raise RuntimeError("libunicorn_pc98.so is unavailable")
            self._lib = lib
            self._c = c_handle
            self._owns_c = False
            self.backend = "c"
            return
        choice = (backend or _backend_request()).lower()
        if choice not in ("auto", "c", "python"):
            raise ValueError("unknown gfx backend %r" % (backend,))
        if choice != "python":
            lib = _load_c_library()
            if lib is not None and choice in ("auto", "c"):
                self._lib = lib
                self._c = lib.gfx_create()
        if self._c is None and choice == "c":
            raise RuntimeError("PC-98 graphics C backend requested but "
                               "libpc98_gfx_hw.so is unavailable")
        if self._c is not None:
            self._finalizer = weakref.finalize(self, self._lib.gfx_destroy,
                                               self._c)
            self.backend = "c"
            return
        self.backend = "python"
        self.gvram = [[bytearray(PLANE_SIZE) for _ in range(4)]
                      for _ in range(2)]
        self._vram_dirty = [False, False, False, False]
        self._disp_bank = 0
        self._draw_bank = 0
        self._grcg_mode = 0
        self._grcg_tile = [0, 0, 0, 0]
        self._grcg_tile_idx = 0
        self._mode_68 = 0
        self._mode_6a = 0
        self._palette = [0, 0, 0, 0]
        self._gdc_cmd = 0
        self._gdc_params = [0] * 16
        self._gdc_param_cnt = 0
        self._gdc_ead = 0x4000
        self._gdc_dad = 0
        self._gdc_mod = 0
        self._gdc_mask = 0xFFFF
        self._gdc_pitch = 40
        self._gdc_pram = [0] * 16
        self._gdc_pram[8] = 0xFF
        self._gdc_pram[9] = 0xFF

    # -- state (read by harnesses, tests, and the interactive tool) ----
    @property
    def disp_bank(self) -> int:
        if self._c is not None:
            return self._lib.gfx_disp_bank(self._c)
        return self._disp_bank

    @property
    def draw_bank(self) -> int:
        if self._c is not None:
            return self._lib.gfx_draw_bank(self._c)
        return self._draw_bank

    @property
    def grcg_mode(self) -> int:
        if self._c is not None:
            return self._lib.gfx_grcg_mode(self._c)
        return self._grcg_mode

    @property
    def mode_68(self) -> int:
        if self._c is not None:
            return self._lib.gfx_mode_68(self._c)
        return self._mode_68

    @property
    def mode_6a(self) -> int:
        if self._c is not None:
            return self._lib.gfx_mode_6a(self._c)
        return self._mode_6a

    @property
    def palette(self):
        if self._c is not None:
            buf = ctypes.create_string_buffer(4)
            self._lib.gfx_palette(self._c, buf)
            return list(buf.raw)
        return self._palette

    @property
    def vram_dirty(self):
        if self._c is not None:
            return [bool(self._lib.gfx_vram_dirty(self._c, p))
                    for p in range(4)]
        return self._vram_dirty

    # -- hook registration ---------------------------------------------
    def attach(self, uc, attach_io: bool = False) -> None:
        """Register optional IN/OUT hooks and bind to uc (VRAM hooks are armed dynamically when GRCG is enabled)."""
        self._uc = uc
        if self._c is not None:
            self._lib.gfx_attach(self._c, uc._uch, 1 if attach_io else 0)
            if self._owns_c:
                # Keep the C model alive exactly as long as the engine whose
                # hooks may reference it.
                if self._finalizer is not None:
                    self._finalizer.detach()
                self._finalizer = weakref.finalize(
                    uc, self._lib.gfx_destroy, self._c)
            return
        if attach_io:
            uc.hook_add(UC_HOOK_INSN, self._on_in, None, 1, 0, UC_X86_INS_IN)
            uc.hook_add(UC_HOOK_INSN, self._on_out, None, 1, 0, UC_X86_INS_OUT)

    def _arm_vram_hooks(self, enable: bool) -> None:
        if self._uc is None:
            return
        if enable and not self._mem_hooks:
            bank = self._draw_bank & 1
            for p, base in enumerate(PLANE_BASES):
                self.gvram[bank][p][:] = self._uc.mem_read(base, PLANE_SIZE)
                self._vram_dirty[p] = False
            self._mem_hooks.append(self._uc.hook_add(UC_HOOK_MEM_WRITE, self._on_vram_write, None, 0xA8000, 0xBFFFF))
            self._mem_hooks.append(self._uc.hook_add(UC_HOOK_MEM_WRITE, self._on_vram_write, None, 0xE0000, 0xE7FFF))
            self._mem_hooks.append(self._uc.hook_add(UC_HOOK_MEM_READ, self._on_vram_read, None, 0xA8000, 0xBFFFF))
            self._mem_hooks.append(self._uc.hook_add(UC_HOOK_MEM_READ, self._on_vram_read, None, 0xE0000, 0xE7FFF))
        elif not enable and self._mem_hooks:
            self._sync_all_planes()
            for hh in self._mem_hooks:
                self._uc.hook_del(hh)
            self._mem_hooks.clear()

    # -- memory access --------------------------------------------------
    def plane_bytes(self, plane: int, bank: int | None = None) -> bytes:
        """Return a 32 KiB plane snapshot from the display (or given) bank."""
        if self._c is not None:
            buf = ctypes.create_string_buffer(PLANE_SIZE)
            b = -1 if bank is None else (bank & 1)
            n = self._lib.gfx_plane_read(self._c, plane, b, buf,
                                         PLANE_SIZE)
            return buf.raw[:n]
        b = self._disp_bank if bank is None else (bank & 1)
        if self._uc is not None and b == (self._draw_bank & 1) and not self._mem_hooks:
            return bytes(self._uc.mem_read(PLANE_BASES[plane], PLANE_SIZE))
        return bytes(self.gvram[b][plane])

    def write_plane(self, plane: int, offset: int, data: bytes,
                    bank: int | None = None) -> None:
        """Write bytes into a plane of the draw bank and to guest memory.

        This is the host-side test-card/pattern injection path: it never
        goes through the GRCG or the VRAM write hook."""
        b = self.draw_bank if bank is None else (bank & 1)
        data = bytes(data)
        if self._c is not None:
            self._lib.gfx_write_plane(self._c, plane, b, offset, data,
                                      len(data))
        else:
            self.gvram[b][plane][offset:offset + len(data)] = data
            if self._uc is not None and b == (self._draw_bank & 1):
                self._uc.mem_write(PLANE_BASES[plane] + offset, data)

    def _sync_all_planes(self) -> None:
        if self._uc is None:
            return
        bank = self._draw_bank & 1
        for p, base in enumerate(PLANE_BASES):
            self._uc.mem_write(base, bytes(self.gvram[bank][p]))
            self._vram_dirty[p] = False

    def _grcg_write_byte(self, off: int, cpu_val: int) -> None:
        if off >= PLANE_SIZE:
            return
        is_rmw = bool(self._grcg_mode & 0x40)
        bank = self._draw_bank & 1
        planes = self.gvram[bank]
        for p in range(4):
            if self._grcg_mode & (1 << p):
                continue
            if is_rmw:
                ov = planes[p][off]
                nv = (ov & ~cpu_val) | (self._grcg_tile[p] & cpu_val)
            else:
                nv = self._grcg_tile[p]
            nv &= 0xFF
            planes[p][off] = nv
            if self._uc is not None:
                self._uc.mem_write(PLANE_BASES[p] + off, bytes([nv]))
            self._vram_dirty[p] = True

    def _on_vram_write(self, _uc, _access, address, size, value, _ud) -> None:
        plane, off = _vram_addr_to_plane(address)
        if plane is None:
            return
        bank = self._draw_bank & 1
        for i in range(size):
            if off + i >= PLANE_SIZE:
                break
            b = (value >> (i * 8)) & 0xFF
            if self._grcg_mode & 0x80:
                self._grcg_write_byte(off + i, b)
            else:
                self.gvram[bank][plane][off + i] = b
                self._vram_dirty[plane] = False

    def _on_vram_read(self, _uc, _access, address, size, _value, _ud) -> None:
        plane, off = _vram_addr_to_plane(address)
        if plane is None or not self._vram_dirty[plane]:
            return
        bank = self._draw_bank & 1
        end = min(off + size, PLANE_SIZE)
        if end > off and self._uc is not None:
            self._uc.mem_write(
                PLANE_BASES[plane] + off,
                bytes(self.gvram[bank][plane][off:end]),
            )

    # -- graphic GDC ----------------------------------------------------
    def _gdc_plot_xy(self, x: int, y: int, pat_bit: int) -> None:
        if not pat_bit or x < 0 or x >= 640 or y < 0 or y >= 400:
            return
        off = y * 80 + (x >> 3)
        mask = 0x80 >> (x & 7)
        if self._grcg_mode & 0x80:
            self._grcg_write_byte(off, mask)
            return
        bank = self._draw_bank & 1
        ov = self.gvram[bank][0][off]
        mod = self._gdc_mod & 3
        if mod in (0, 3):
            nv = ov | mask
        elif mod == 1:
            nv = ov ^ mask
        else:
            nv = ov & ~mask
        nv &= 0xFF
        self.gvram[bank][0][off] = nv
        if self._uc is not None:
            self._uc.mem_write(PLANE_BASES[0] + off, bytes([nv]))

    def _gdc_exec_figd(self) -> None:
        fig = self._gdc_params[0] & 0xF8
        d_dir = self._gdc_params[0] & 0x07
        dc = self._gdc_params[1] | (self._gdc_params[2] << 8)
        d = _se14(self._gdc_params[3] | (self._gdc_params[4] << 8))
        d2 = _se14(self._gdc_params[5] | (self._gdc_params[6] << 8))
        d1 = _se14(self._gdc_params[7] | (self._gdc_params[8] << 8))
        dm = self._gdc_params[9] | (self._gdc_params[10] << 8)
        pat = self._gdc_pram[8] | (self._gdc_pram[9] << 8)
        word_off = self._gdc_ead & 0x3FFF
        pitch = self._gdc_pitch if self._gdc_pitch else 40
        x = (word_off % pitch) * 16 + (self._gdc_dad & 0x0F)
        y = word_off // pitch

        if (fig & 0x38) == 0x08:
            for i in range(dc + 1):
                self._gdc_plot_xy(x, y, (pat >> (i & 15)) & 1)
                if d < 0:
                    x += _DIR_MX[d_dir]
                    y += _DIR_MY[d_dir]
                    d += d1
                else:
                    x += _DIR_DX[d_dir]
                    y += _DIR_DY[d_dir]
                    d += d2
        elif (fig & 0x38) == 0x20:
            for i in range(dc + 1):
                if i >= dm:
                    self._gdc_plot_xy(x, y, (pat >> (i & 15)) & 1)
                d += d1
                d1 -= 2
                if d < 0:
                    x += _DIR_DX[d_dir]
                    y += _DIR_DY[d_dir]
                    d += d2
                    d2 -= 2
                else:
                    x += _DIR_MX[d_dir]
                    y += _DIR_MY[d_dir]
        elif fig == 0x00:
            self._gdc_plot_xy(x, y, pat & 1)

        if 0 <= x < 640 and 0 <= y < 400:
            self._gdc_ead = (0x4000 + y * pitch + (x >> 4)) & 0xFFFF
            self._gdc_dad = x & 0x0F

    def _gdc_write_cmd(self, cmd: int) -> None:
        self._gdc_cmd = cmd & 0xFF
        self._gdc_param_cnt = 0
        if (self._gdc_cmd & 0xFC) == 0x20:
            self._gdc_mod = self._gdc_cmd & 3
        elif self._gdc_cmd == 0x6C:
            self._gdc_exec_figd()

    def _gdc_write_param(self, val: int) -> None:
        val &= 0xFF
        idx = self._gdc_param_cnt
        if idx < len(self._gdc_params):
            self._gdc_params[idx] = val
        self._gdc_param_cnt += 1
        cmd = self._gdc_cmd
        if cmd == 0x49:
            if idx == 0:
                self._gdc_ead = (self._gdc_ead & 0xFF00) | val
            elif idx == 1:
                self._gdc_ead = (self._gdc_ead & 0x00FF) | (val << 8)
            elif idx == 2:
                self._gdc_dad = (val >> 4) & 0x0F
        elif cmd == 0x4A:
            if idx == 0:
                self._gdc_mask = (self._gdc_mask & 0xFF00) | val
            elif idx == 1:
                self._gdc_mask = (self._gdc_mask & 0x00FF) | (val << 8)
        elif (cmd & 0xF0) == 0x70:
            self._gdc_pram[((cmd & 0x0F) + idx) & 0x0F] = val

    # -- ports ----------------------------------------------------------
    def handle_port_in(self, port: int):
        """Return graphics port read value, or None if not handled here."""
        if self._c is not None:
            value = ctypes.c_uint32()
            if self._lib.gfx_port_in(self._c, port, ctypes.byref(value)):
                return value.value
            return None
        if port in (0x60, 0xA0):
            return 0x04  # GDC status: FIFO empty
        if port in (0x62, 0xA2):
            return 0x00  # GDC FIFO data: empty
        return None

    def handle_port_out(self, port: int, value: int) -> bool:
        """Handle graphics port write; return True if consumed."""
        if self._c is not None:
            return bool(self._lib.gfx_port_out(self._c, port, value))
        b = value & 0xFF
        if port == 0x68:
            self._mode_68 = b
            return True
        if port == 0x6A:
            self._mode_6a = b
            return True
        if port == 0x7C:
            self._grcg_mode = b
            self._grcg_tile_idx = 0
            self._arm_vram_hooks(bool(b & 0x80))
            return True
        if port == 0x7E:
            self._grcg_tile[self._grcg_tile_idx & 3] = b
            self._grcg_tile_idx = (self._grcg_tile_idx + 1) & 3
            return True
        if port == 0xA0:
            self._gdc_write_param(b)
            return True
        if port == 0xA2:
            self._gdc_write_cmd(b)
            return True
        if port == 0xA4:
            self._disp_bank = b & 1
            return True
        if port == 0xA6:
            nb = b & 1
            if nb != self._draw_bank:
                self._draw_bank = nb
                self._sync_all_planes()
            return True
        if port in (0xA8, 0xAA, 0xAC, 0xAE):
            self._palette[(port - 0xA8) >> 1] = b
            return True
        return False

    def _on_in(self, _uc, port, size, _ud):
        val = self.handle_port_in(port)
        if val is None:
            val = 0xFF
        return val & (0xFF if size == 1 else 0xFFFF)

    def _on_out(self, _uc, port, size, value, _ud):
        self.handle_port_out(port, value & (0xFF if size == 1 else 0xFFFF))
