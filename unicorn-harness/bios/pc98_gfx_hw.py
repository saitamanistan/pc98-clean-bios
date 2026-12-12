# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared PC-98 GRCG and graphic uPD7220 GDC stub for Unicorn harnesses."""

from unicorn import UC_HOOK_INSN, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.x86_const import UC_X86_INS_IN, UC_X86_INS_OUT

PLANE_BASES = (0xA8000, 0xB0000, 0xB8000, 0xE0000)
PLANE_SIZE = 0x8000

_DIR_MX = (0, 1, 1, 0, 0, -1, -1, 0)
_DIR_MY = (1, 0, 0, -1, -1, 0, 0, 1)
_DIR_DX = (1, 1, 1, 1, -1, -1, -1, -1)
_DIR_DY = (1, 1, -1, -1, -1, -1, 1, 1)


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
    mode (68h/6Ah), and digital palette (A8h..AEh) over Unicorn memory."""

    def __init__(self) -> None:
        self.gvram = [[bytearray(PLANE_SIZE) for _ in range(4)] for _ in range(2)]
        self.vram_dirty = [False, False, False, False]
        self.disp_bank = 0
        self.draw_bank = 0
        self.grcg_mode = 0
        self.grcg_tile = [0, 0, 0, 0]
        self.grcg_tile_idx = 0
        self.mode_68 = 0
        self.mode_6a = 0
        self.palette = [0, 0, 0, 0]
        self.gdc_cmd = 0
        self.gdc_params = [0] * 16
        self.gdc_param_cnt = 0
        self.gdc_ead = 0x4000
        self.gdc_dad = 0
        self.gdc_mod = 0
        self.gdc_mask = 0xFFFF
        self.gdc_pitch = 40
        self.gdc_pram = [0] * 16
        self.gdc_pram[8] = 0xFF
        self.gdc_pram[9] = 0xFF
        self._uc = None
        self._mem_hooks = []

    def attach(self, uc, attach_io: bool = False) -> None:
        """Register optional IN/OUT hooks and bind to uc (VRAM hooks are armed dynamically when GRCG is enabled)."""
        self._uc = uc
        if attach_io:
            uc.hook_add(UC_HOOK_INSN, self._on_in, None, 1, 0, UC_X86_INS_IN)
            uc.hook_add(UC_HOOK_INSN, self._on_out, None, 1, 0, UC_X86_INS_OUT)

    def _arm_vram_hooks(self, enable: bool) -> None:
        if self._uc is None:
            return
        if enable and not self._mem_hooks:
            bank = self.draw_bank & 1
            for p, base in enumerate(PLANE_BASES):
                self.gvram[bank][p][:] = self._uc.mem_read(base, PLANE_SIZE)
                self.vram_dirty[p] = False
            self._mem_hooks.append(self._uc.hook_add(UC_HOOK_MEM_WRITE, self._on_vram_write, None, 0xA8000, 0xBFFFF))
            self._mem_hooks.append(self._uc.hook_add(UC_HOOK_MEM_WRITE, self._on_vram_write, None, 0xE0000, 0xE7FFF))
            self._mem_hooks.append(self._uc.hook_add(UC_HOOK_MEM_READ, self._on_vram_read, None, 0xA8000, 0xBFFFF))
            self._mem_hooks.append(self._uc.hook_add(UC_HOOK_MEM_READ, self._on_vram_read, None, 0xE0000, 0xE7FFF))
        elif not enable and self._mem_hooks:
            self._sync_all_planes()
            for hh in self._mem_hooks:
                self._uc.hook_del(hh)
            self._mem_hooks.clear()

    def plane_bytes(self, plane: int, bank: int | None = None) -> bytes:
        """Return a 32 KiB plane snapshot from the display (or given) bank."""
        b = self.disp_bank if bank is None else (bank & 1)
        if self._uc is not None and b == (self.draw_bank & 1) and not self._mem_hooks:
            return bytes(self._uc.mem_read(PLANE_BASES[plane], PLANE_SIZE))
        return bytes(self.gvram[b][plane])

    def _sync_all_planes(self) -> None:
        if self._uc is None:
            return
        bank = self.draw_bank & 1
        for p, base in enumerate(PLANE_BASES):
            self._uc.mem_write(base, bytes(self.gvram[bank][p]))
            self.vram_dirty[p] = False

    def _grcg_write_byte(self, off: int, cpu_val: int) -> None:
        if off >= PLANE_SIZE:
            return
        is_rmw = bool(self.grcg_mode & 0x40)
        bank = self.draw_bank & 1
        planes = self.gvram[bank]
        for p in range(4):
            if self.grcg_mode & (1 << p):
                continue
            if is_rmw:
                ov = planes[p][off]
                nv = (ov & ~cpu_val) | (self.grcg_tile[p] & cpu_val)
            else:
                nv = self.grcg_tile[p]
            nv &= 0xFF
            planes[p][off] = nv
            if self._uc is not None:
                self._uc.mem_write(PLANE_BASES[p] + off, bytes([nv]))
            self.vram_dirty[p] = True

    def _on_vram_write(self, _uc, _access, address, size, value, _ud) -> None:
        plane, off = _vram_addr_to_plane(address)
        if plane is None:
            return
        bank = self.draw_bank & 1
        for i in range(size):
            if off + i >= PLANE_SIZE:
                break
            b = (value >> (i * 8)) & 0xFF
            if self.grcg_mode & 0x80:
                self._grcg_write_byte(off + i, b)
            else:
                self.gvram[bank][plane][off + i] = b
                self.vram_dirty[plane] = False

    def _on_vram_read(self, _uc, _access, address, size, _value, _ud) -> None:
        plane, off = _vram_addr_to_plane(address)
        if plane is None or not self.vram_dirty[plane]:
            return
        bank = self.draw_bank & 1
        end = min(off + size, PLANE_SIZE)
        if end > off and self._uc is not None:
            self._uc.mem_write(
                PLANE_BASES[plane] + off,
                bytes(self.gvram[bank][plane][off:end]),
            )

    def _gdc_plot_xy(self, x: int, y: int, pat_bit: int) -> None:
        if not pat_bit or x < 0 or x >= 640 or y < 0 or y >= 400:
            return
        off = y * 80 + (x >> 3)
        mask = 0x80 >> (x & 7)
        if self.grcg_mode & 0x80:
            self._grcg_write_byte(off, mask)
            return
        bank = self.draw_bank & 1
        ov = self.gvram[bank][0][off]
        mod = self.gdc_mod & 3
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
        fig = self.gdc_params[0] & 0xF8
        d_dir = self.gdc_params[0] & 0x07
        dc = self.gdc_params[1] | (self.gdc_params[2] << 8)
        d = _se14(self.gdc_params[3] | (self.gdc_params[4] << 8))
        d2 = _se14(self.gdc_params[5] | (self.gdc_params[6] << 8))
        d1 = _se14(self.gdc_params[7] | (self.gdc_params[8] << 8))
        dm = self.gdc_params[9] | (self.gdc_params[10] << 8)
        pat = self.gdc_pram[8] | (self.gdc_pram[9] << 8)
        word_off = self.gdc_ead & 0x3FFF
        pitch = self.gdc_pitch if self.gdc_pitch else 40
        x = (word_off % pitch) * 16 + (self.gdc_dad & 0x0F)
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
            self.gdc_ead = (0x4000 + y * pitch + (x >> 4)) & 0xFFFF
            self.gdc_dad = x & 0x0F

    def _gdc_write_cmd(self, cmd: int) -> None:
        self.gdc_cmd = cmd & 0xFF
        self.gdc_param_cnt = 0
        if (self.gdc_cmd & 0xFC) == 0x20:
            self.gdc_mod = self.gdc_cmd & 3
        elif self.gdc_cmd == 0x6C:
            self._gdc_exec_figd()

    def _gdc_write_param(self, val: int) -> None:
        val &= 0xFF
        idx = self.gdc_param_cnt
        if idx < len(self.gdc_params):
            self.gdc_params[idx] = val
        self.gdc_param_cnt += 1
        cmd = self.gdc_cmd
        if cmd == 0x49:
            if idx == 0:
                self.gdc_ead = (self.gdc_ead & 0xFF00) | val
            elif idx == 1:
                self.gdc_ead = (self.gdc_ead & 0x00FF) | (val << 8)
            elif idx == 2:
                self.gdc_dad = (val >> 4) & 0x0F
        elif cmd == 0x4A:
            if idx == 0:
                self.gdc_mask = (self.gdc_mask & 0xFF00) | val
            elif idx == 1:
                self.gdc_mask = (self.gdc_mask & 0x00FF) | (val << 8)
        elif (cmd & 0xF0) == 0x70:
            self.gdc_pram[((cmd & 0x0F) + idx) & 0x0F] = val

    def handle_port_in(self, port: int):
        """Return graphics port read value, or None if not handled here."""
        if port in (0x60, 0xA0):
            return 0x04  # GDC status: FIFO empty
        if port in (0x62, 0xA2):
            return 0x00  # GDC FIFO data: empty
        return None

    def handle_port_out(self, port: int, value: int) -> bool:
        """Handle graphics port write; return True if consumed."""
        b = value & 0xFF
        if port == 0x68:
            self.mode_68 = b
            return True
        if port == 0x6A:
            self.mode_6a = b
            return True
        if port == 0x7C:
            self.grcg_mode = b
            self.grcg_tile_idx = 0
            self._arm_vram_hooks(bool(b & 0x80))
            return True
        if port == 0x7E:
            self.grcg_tile[self.grcg_tile_idx & 3] = b
            self.grcg_tile_idx = (self.grcg_tile_idx + 1) & 3
            return True
        if port == 0xA0:
            self._gdc_write_param(b)
            return True
        if port == 0xA2:
            self._gdc_write_cmd(b)
            return True
        if port == 0xA4:
            self.disp_bank = b & 1
            return True
        if port == 0xA6:
            nb = b & 1
            if nb != self.draw_bank:
                self.draw_bank = nb
                self._sync_all_planes()
            return True
        if port in (0xA8, 0xAA, 0xAC, 0xAE):
            self.palette[(port - 0xA8) >> 1] = b
            return True
        return False

    def _on_in(self, _uc, port, size, _ud):
        val = self.handle_port_in(port)
        if val is None:
            val = 0xFF
        return val & (0xFF if size == 1 else 0xFFFF)

    def _on_out(self, _uc, port, size, value, _ud):
        self.handle_port_out(port, value & (0xFF if size == 1 else 0xFFFF))
