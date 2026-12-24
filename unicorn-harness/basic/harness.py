#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Headless CPU+ROM harness (spec layer 0): Unicorn 16-bit, stubbed MDL.
Cases are data (tests/cases/): BASIC source -> project tokenizer ->
tokenized image in RAM at segment 1000; entry at the harness LIST/RUN
trampolines; output captured from the stub buffer.  One process runs
all cases; exit status is nonzero on any failure.
Debug: --break LABEL stops at that symbol and dumps registers.

Cold-start cases ("cold" key) instead enter at the bank head (offset
0 = boot service, 3 = disk IPL) with preset segment-0 switch bytes
and assert the published work-area cells, the captured output and,
for the resident-system case, the INT C6h/INT B4h call sequence
recorded by fake in-RAM handlers (log count word at linear 40000h,
entries from 40010h)."""
import atexit, ctypes, importlib.util, json, os, re, signal, struct, sys, threading
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_BASIC_TOOLS_DIR = os.path.join(_REPO_ROOT, "bios", "basic", "tools")
if _BASIC_TOOLS_DIR not in sys.path:
    sys.path.insert(0, _BASIC_TOOLS_DIR)
_BIOS_HARNESS_DIR = os.path.join(_REPO_ROOT, "unicorn-harness", "bios")
if _BIOS_HARNESS_DIR not in sys.path:
    sys.path.insert(0, _BIOS_HARNESS_DIR)
from case_loader import load_cases
from pc98_c_backend import (
    load_core_library as _load_core_lib,
    Pc98BasicRunReq as _BasicReq,
    Pc98BasicRunRes as _BasicRes,
)
from pc98_gfx_hw import Pc98GfxDevice
_tokenizer_spec = importlib.util.spec_from_file_location(
    "pc98_basic_tokenize", os.path.join(_BASIC_TOOLS_DIR, "tokenize.py"))
_tokenizer_module = importlib.util.module_from_spec(_tokenizer_spec)
_tokenizer_spec.loader.exec_module(_tokenizer_module)
tokenize = _tokenizer_module.tokenize
from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UC_HOOK_CODE, UC_HOOK_INTR, \
    UC_HOOK_INSN, UC_HOOK_MEM_WRITE
from unicorn.x86_const import (UC_X86_REG_CS, UC_X86_REG_DS, UC_X86_REG_SS,
    UC_X86_REG_SP, UC_X86_REG_IP, UC_X86_REG_AX, UC_X86_REG_BX, UC_X86_REG_CX,
    UC_X86_INS_OUT,
    UC_X86_REG_DX, UC_X86_REG_SI, UC_X86_REG_DI, UC_X86_REG_BP,
    UC_X86_REG_EFLAGS, UC_X86_INS_OUT)

ROOT = os.path.join(_REPO_ROOT, "bios", "basic")
BANK = os.path.join(ROOT, "basic_harness.bin")
GFX_EXT = os.path.join(ROOT, "basic_gfx_ext.bin")
COLD_BANK = os.path.join(ROOT, "basic_cold.bin")
KANJI_EXT_BANK = os.path.join(ROOT, "basic_kanji_ext.bin")
NUM_EXT_BANK = os.path.join(ROOT, "basic_num_ext.bin")
MAPF = os.path.join(ROOT, "basic_harness.map")
OUT_LEN, OUT_BUF = 0xC0000, 0xC0010
KEY_PTR, KEY_BUF = 0xC8000, 0xC8010
CMT_PTR = 0xCA000
CMT_LEN = 0xCA002
CMT_BUF = 0xCA010
SER_LEN, SER_BUF = 0xCC000, 0xCC010
SER_RX_PTR, SER_RX_LEN, SER_RX_BUF = 0xCE000, 0xCE002, 0xCE010
# The project font image, loaded at segment D000h as the MDL's
# CG source for graphics-screen console plotting
# (spec/basic/kanji-display.md); absent = glyphs fetch blank.
FONT_PHYS = 0x100000
FONT_IMAGE = os.path.join(_REPO_ROOT, "dist", "font", "pc98font.bin")


def frame_cmt(files):
    """The bench byte supply (spec/basic/cassette-load.md):
    per file, leader (10 x 0xD3), the 6-byte name block
    (00h-padded), the tokenized image, the 1Ah terminator
    and zero padding."""
    out = bytearray()
    for f in files:
        out += b"\xd3" * 10
        name = f["name"].encode("ascii")
        out += name + b"\x00" * (6 - len(name))
        out += tokenize(f["source"])
        out += b"\x1a\x00\x00\x00\x00"
    return bytes(out)
LOG_CNT, LOG_BUF = 0x50000, 0x50010

# Fake resident-system handlers for cold-start cases.  The C6h handler
# appends DI to the log at segment 5000h and answers AL=3 (file count)
# for service 002Dh, AL=0 otherwise.  The B4h handler appends B400h.
C6_HANDLER = bytes([
    0x53,                   # push bx
    0x06,                   # push es
    0xBB, 0x00, 0x50,       # mov bx, 5000h
    0x8E, 0xC3,             # mov es, bx
    0x26, 0x8B, 0x1E, 0x00, 0x00,  # mov bx, es:[0]   (log count)
    0xC1, 0xE3, 0x01,       # shl bx, 1
    0x81, 0xC3, 0x10, 0x00, # add bx, 10h
    0x26, 0x89, 0x3F,       # mov es:[bx], di
    0x26, 0xFF, 0x06, 0x00, 0x00,  # inc word es:[0]
    0x81, 0xFF, 0x2D, 0x00, # cmp di, 002Dh
    0x74, 0x04,             # je -> mov al,3
    0xB0, 0x00,             # mov al, 0
    0xEB, 0x02,             # jmp -> pop es
    0xB0, 0x03,             # mov al, 3
    0x07,                   # pop es
    0x5B,                   # pop bx
    0xCF,                   # iret
])
# Variant used by the disk-boot handover regression: when the resident
# service is called with DI=002Eh, call the machine-language loader at
# 1600:0000 from the resident code, as the real DISK-BASIC overlay does.
C6_HANDLER_1600 = C6_HANDLER.replace(
    bytes([0x26, 0xFF, 0x06, 0x00, 0x00]),
    bytes([0x26, 0xFF, 0x06, 0x00, 0x00,
           0x83, 0xFF, 0x2E, 0x75, 0x05, 0x9A, 0x00, 0x00, 0x00, 0x16]))
B4_HANDLER = bytes([
    0x53,                   # push bx
    0x06,                   # push es
    0xBB, 0x00, 0x50,       # mov bx, 5000h
    0x8E, 0xC3,             # mov es, bx
    0x26, 0x8B, 0x1E, 0x00, 0x00,  # mov bx, es:[0]
    0xC1, 0xE3, 0x01,       # shl bx, 1
    0x81, 0xC3, 0x10, 0x00, # add bx, 10h
    0x26, 0xC7, 0x07, 0x00, 0xB4,  # mov word es:[bx], B400h
    0x26, 0xFF, 0x06, 0x00, 0x00,  # inc word es:[0]
    0x07,                   # pop es
    0x5B,                   # pop bx
    0xCF,                   # iret
])

def symbols(map_path=MAPF):
    syms = {}
    for line in open(map_path):
        m = re.match(r"^\s+0x([0-9a-f]+)\s+(\w+)\s*$", line)
        if m: syms[m.group(2)] = int(m.group(1), 16)
    return syms

_CTX_CACHE = {}
_STATIC_ASSETS = None


def _get_static_assets():
    global _STATIC_ASSETS
    if _STATIC_ASSETS is None:
        kanji = open(KANJI_EXT_BANK, "rb").read() if os.path.exists(KANJI_EXT_BANK) else None
        num = open(NUM_EXT_BANK, "rb").read() if os.path.exists(NUM_EXT_BANK) else None
        font = open(FONT_IMAGE, "rb").read() if os.path.exists(FONT_IMAGE) else None
        _STATIC_ASSETS = (kanji, num, font)
    return _STATIC_ASSETS


def _get_basic_ctx(core_lib, bank, gfx_ext_image, cold_image):
    key = (bank, gfx_ext_image, cold_image)
    entry = _CTX_CACHE.get(key)
    if entry is not None:
        return entry
    ctx = core_lib.pc98_basic_ctx_create()
    if not ctx:
        return None
    kanji, num, font = _get_static_assets()
    core_lib.pc98_basic_ctx_write_rom(ctx, 0xE8000, bank, len(bank))
    if kanji is not None:
        core_lib.pc98_basic_ctx_write_rom(ctx, 0xF8000 + 0x3000, kanji, len(kanji))
    if num is not None:
        core_lib.pc98_basic_ctx_write_rom(ctx, 0xF8000, num, len(num))
    core_lib.pc98_basic_ctx_write_rom(ctx, 0xFC000, cold_image, len(cold_image))
    if gfx_ext_image is not None:
        core_lib.pc98_basic_ctx_write_rom(ctx, 0xF0000, gfx_ext_image, len(gfx_ext_image))
    if font is not None:
        core_lib.pc98_basic_ctx_write_rom(ctx, FONT_PHYS, font, len(font))
    atexit.register(core_lib.pc98_basic_ctx_destroy, ctx)
    _CTX_CACHE[key] = ctx
    return ctx


def run_case(bank, syms, image, entry, break_at=None, count=4000000,
             memory=None, keys=None, serial_input=None, gfx_ext_path=GFX_EXT,
             gfx_ext_image=None, capture_vram=False, execute=None,
             cold_image=None):
    core_lib = _load_core_lib()
    if execute is None and core_lib is not None:
        if cold_image is None:
            with open(COLD_BANK, "rb") as cold:
                cold_image = cold.read()
        if len(bank) <= 0x8000 and gfx_ext_image is None:
            with open(gfx_ext_path, "rb") as gfx_f:
                gfx_ext_image = gfx_f.read()
        ctx = _get_basic_ctx(core_lib, bank, gfx_ext_image, cold_image)
        if ctx is not None:
            req = _BasicReq()
            req.image = image
            req.image_len = len(image)
            req.entry_off = entry
            req.halt_off = syms["mdl_halt"]
            req.break_at = break_at or 0
            req.count = count
            if keys is not None:
                kb = keys.encode("latin-1")
                req.keys = kb
                req.keys_len = len(kb)
                req.has_keys = 1
            if serial_input is not None:
                req.serial_in = serial_input
                req.serial_in_len = len(serial_input)
                req.has_serial_in = 1
            if memory:
                n_p = len(memory)
                addrs = (ctypes.c_uint32 * n_p)(*(a for a, _ in memory))
                vals = (ctypes.c_uint8 * n_p)(*(v & 0xFF for _, v in memory))
                req.patch_addrs = addrs
                req.patch_vals = vals
                req.n_patches = n_p
            req.capture_vram = 1 if capture_vram else 0

            out_buf = ctypes.create_string_buffer(0x8000)
            ser_buf = ctypes.create_string_buffer(0x2000)
            vram_buf = ctypes.create_string_buffer(0x20000) if capture_vram else None
            res = _BasicRes()
            res.out_buf = ctypes.cast(out_buf, ctypes.c_char_p)
            res.out_cap = 0x8000
            res.ser_buf = ctypes.cast(ser_buf, ctypes.c_char_p)
            res.ser_cap = 0x2000
            if capture_vram:
                res.vram_buf = ctypes.cast(vram_buf, ctypes.c_char_p)

            core_lib.pc98_basic_ctx_run(ctx, ctypes.byref(req), ctypes.byref(res))
            state = {}
            if res.has_break:
                for idx, name in enumerate(("AX", "BX", "CX", "DX", "SI", "DI", "BP", "IP")):
                    state[name] = res.regs[idx]
            state["halted"] = bool(res.halted)
            out_bytes = out_buf.raw[:res.out_len]
            ser_bytes = ser_buf.raw[:res.ser_len]
            if capture_vram:
                return (out_bytes, state, ser_bytes, vram_buf.raw, res.c0002)
            return (out_bytes, state, ser_bytes)

    uc = Uc(UC_ARCH_X86, UC_MODE_16)
    uc.mem_map(0, 0x180000)
    uc.mem_write(0xE8000, bank)
    if os.path.exists(KANJI_EXT_BANK):
        # The bank-2 kanji / DATA module: the flat model
        # pre-maps it in the F8000h window, where the
        # resident gate's pager enters it; the cold image
        # written next still owns F800:4000 on, exactly as
        # in the paged ROM layout.
        uc.mem_write(0xF8000 + 0x3000,
                     open(KANJI_EXT_BANK, "rb").read())
    if os.path.exists(NUM_EXT_BANK):
        # The bank-2 numeric module: the flat model pre-maps it
        # in the F8000h window, where mdl_bank_call enters it;
        # the cold image written next still owns F800:4000 on,
        # exactly as in the paged ROM layout.
        uc.mem_write(0xF8000, open(NUM_EXT_BANK, "rb").read())
    if cold_image is None:
        with open(COLD_BANK, "rb") as cold:
            cold_image = cold.read()
    uc.mem_write(0xFC000, cold_image)
    if len(bank) <= 0x8000:
        if gfx_ext_image is None:
            gfx_ext_image = open(gfx_ext_path, "rb").read()
        uc.mem_write(0xF0000, gfx_ext_image)
    if os.path.exists(FONT_IMAGE):
        uc.mem_write(FONT_PHYS, open(FONT_IMAGE, "rb").read())
    uc.mem_write(0x10000, image)
    if keys is not None:
        uc.mem_write(KEY_PTR, struct.pack("<H", 0))
        uc.mem_write(KEY_BUF, keys.encode("latin-1") + b"\x00")
    if serial_input is not None:
        uc.mem_write(SER_RX_PTR, struct.pack("<H", 0))
        uc.mem_write(SER_RX_LEN, struct.pack("<H", len(serial_input)))
        if serial_input:
            uc.mem_write(SER_RX_BUF, serial_input)
    for address, value in memory or ():
        uc.mem_write(address, bytes([value & 0xFF]))
    core_lib = _load_core_lib()
    if core_lib is not None:
        core_lib.pc98_basic_attach_intr(uc._uch)
    else:
        uc.hook_add(UC_HOOK_INTR, _intr_hook)
    gfx = Pc98GfxDevice()
    gfx.attach(uc, attach_io=True)
    uc.reg_write(UC_X86_REG_CS, 0xE800)
    uc.reg_write(UC_X86_REG_DS, 0x0060)
    uc.reg_write(UC_X86_REG_SS, 0x0060)
    uc.reg_write(UC_X86_REG_SP, 0xF000)
    state = {}
    if break_at is not None:
        def hook(uc, address, size, _):
            if address == break_at:
                for name, reg in (("AX", UC_X86_REG_AX), ("BX", UC_X86_REG_BX),
                                  ("CX", UC_X86_REG_CX), ("DX", UC_X86_REG_DX),
                                  ("SI", UC_X86_REG_SI), ("DI", UC_X86_REG_DI),
                                  ("BP", UC_X86_REG_BP), ("IP", UC_X86_REG_IP)):
                    state[name] = uc.reg_read(reg)
                uc.emu_stop()
        uc.hook_add(UC_HOOK_CODE, hook, None, break_at, break_at)
    start, end = 0xE8000 + entry, 0xE8000 + syms["mdl_halt"]
    interrupted = False
    is_main = threading.current_thread() is threading.main_thread()
    prev_sigint = None
    if is_main:
        def _on_sigint(_signum, _frame):
            nonlocal interrupted
            interrupted = True
            uc.emu_stop()
        prev_sigint = signal.signal(signal.SIGINT, _on_sigint)
    try:
        if execute is None:
            uc.emu_start(start, end, count=count)
        else:
            execute(uc, start, end, count)
    finally:
        if is_main and prev_sigint is not None:
            signal.signal(signal.SIGINT, prev_sigint)
    if interrupted:
        raise KeyboardInterrupt
    pc = uc.reg_read(UC_X86_REG_CS) * 16 + uc.reg_read(UC_X86_REG_IP)
    state["halted"] = (pc == end)
    n = struct.unpack("<H", uc.mem_read(OUT_LEN, 2))[0]
    sn = struct.unpack("<H", uc.mem_read(SER_LEN, 2))[0]
    result = (uc.mem_read(OUT_BUF, n), state, uc.mem_read(SER_BUF, sn))
    if capture_vram:
        result += (uc.mem_read(0xA0000, 0x20000),
                   uc.mem_read(0xC0002, 1)[0])
    return result

def _intr_hook(uc, intno, _):
    """Unicorn does not dispatch real-mode software interrupts (the
    int instruction raises UC_ERR_EXCEPTION), so emulate the IVT
    dispatch: push FLAGS/CS/IP (IP in the hook is the return
    address), clear IF/TF, and jump through the vector.  The
    handler's iret is a plain instruction and runs natively."""
    if intno == 0xA8:
        # CPU-only graph-LIO model for GCIRCLE.  DS:BX names the
        # chapter-6 parameter list; the real ROM path is handled by
        # the BIOS LIO vector installed by POST.
        ds = uc.reg_read(UC_X86_REG_DS)
        bx = uc.reg_read(UC_X86_REG_BX)
        raw = bytes(uc.mem_read(ds * 16 + bx, 19))
        cx, cy, rx, ry = struct.unpack_from("<hhhh", raw, 0)
        colour, flags = raw[8], raw[9]
        sx, sy, ex, ey = struct.unpack_from("<hhhh", raw, 10)
        fill = raw[18]

        def put(x, y, c):
            if not (0 <= x < 640 and 0 <= y < 400):
                return
            off = y * 80 + (x >> 3)
            mask = 0x80 >> (x & 7)
            for plane in range(3):
                addr = (0xA800 + plane * 0x800) * 16 + off
                old = uc.mem_read(addr, 1)[0]
                value = old | mask if c & (1 << plane) else old & ~mask
                uc.mem_write(addr, bytes([value & 0xFF]))

        def in_arc(x, y):
            if not flags & 1:
                return True
            if flags & 0x10 and (sx, sy) == (ex, ey):
                return (x, y) == (sx, sy)
            ax, ay = sx - cx, cy - sy
            bx, by = ex - cx, cy - ey
            px, py = x - cx, cy - y
            c1, c2 = ax * py - ay * px, px * by - py * bx
            return (c1 >= 0 or c2 >= 0) if ax * by - ay * bx < 0 \
                   else (c1 >= 0 and c2 >= 0)

        if flags & 0x20:
            for yy in range(-ry, ry + 1):
                for xx in range(-rx, rx + 1):
                    if ((xx * xx * ry * ry + yy * yy * rx * rx <
                         rx * rx * ry * ry) and
                        in_arc(cx + xx, cy + yy)):
                        put(cx + xx, cy + yy, fill)

        if rx == ry:
            x, y, d = rx, 0, 1 - rx
            while x >= y:
                points = ((cx+x,cy+y),(cx+y,cy+x),(cx-y,cy+x),(cx-x,cy+y),
                          (cx-x,cy-y),(cx-y,cy-x),(cx+y,cy-x),(cx+x,cy-y))
                for px, py in points:
                    if in_arc(px, py):
                        put(px, py, colour)
                y += 1
                if d <= 0:
                    d += 2 * y + 1
                else:
                    x -= 1
                    d += 2 * (y - x) + 1
        else:
            # Ellipse edge sampling is sufficient for the injected MDL;
            # pixel selection is verified against the ROM LIO separately.
            import math
            def round_dot(value):
                return int(value + .5 if value >= 0 else value - .5)
            for degree in range(3600):
                angle = degree * math.pi / 1800.0
                px = cx + round_dot(rx * math.cos(angle))
                py = cy - round_dot(ry * math.sin(angle))
                if in_arc(px, py):
                    put(px, py, colour)
        if flags & 2:
            steps = max(abs(sx-cx), abs(sy-cy), 1)
            for i in range(steps + 1):
                put(cx+(sx-cx)*i//steps, cy+(sy-cy)*i//steps, colour)
        if flags & 8:
            steps = max(abs(ex-cx), abs(ey-cy), 1)
            for i in range(steps + 1):
                put(cx+(ex-cx)*i//steps, cy+(ey-cy)*i//steps, colour)
        return

    ss = uc.reg_read(UC_X86_REG_SS)
    sp = uc.reg_read(UC_X86_REG_SP)
    def push(v):
        nonlocal sp
        sp = (sp - 2) & 0xFFFF
        uc.mem_write(ss * 16 + sp, struct.pack("<H", v & 0xFFFF))
    push(uc.reg_read(UC_X86_REG_EFLAGS))
    push(uc.reg_read(UC_X86_REG_CS))
    push(uc.reg_read(UC_X86_REG_IP))
    uc.reg_write(UC_X86_REG_SP, sp)
    uc.reg_write(UC_X86_REG_EFLAGS,
                 uc.reg_read(UC_X86_REG_EFLAGS) & ~0x300)
    off, seg = struct.unpack("<HH", uc.mem_read(4 * intno, 4))
    uc.reg_write(UC_X86_REG_CS, seg)
    uc.reg_write(UC_X86_REG_IP, off)

def run_cold(bank, syms, cfg):
    """Run the real cold start from a bank-head entry and collect the
    observable state: captured output plus the Uc for assertions."""
    uc = Uc(UC_ARCH_X86, UC_MODE_16)
    uc.mem_map(0, 0x180000)
    core_lib = _load_core_lib()
    if core_lib is not None:
        core_lib.pc98_basic_attach_intr(uc._uch)
    else:
        uc.hook_add(UC_HOOK_INTR, _intr_hook)
    gfx = Pc98GfxDevice()
    gfx.attach(uc, attach_io=True)
    uc.mem_write(0xE8000, bank)
    if os.path.exists(KANJI_EXT_BANK):
        kanji_bytes = open(KANJI_EXT_BANK, "rb").read()
        uc.mem_write(0xF8000 + 0x3000, kanji_bytes[:0x1000])
    else:
        kanji_bytes = b""
    if os.path.exists(NUM_EXT_BANK):
        uc.mem_write(0xF8000, open(NUM_EXT_BANK, "rb").read())
    with open(COLD_BANK, "rb") as cold:
        cold_bytes = cold.read()
        uc.mem_write(0xFC000, cold_bytes)

    def _bank_out_hook(uc_inst, port, size, value, _):
        if port == 0x043F:
            if value == 0xE4 and kanji_bytes:
                uc_inst.mem_write(0xFB000, kanji_bytes)
                uc_inst.ctl_remove_cache(0xFB000, 0xFE200)
            elif value == 0xEE:
                uc_inst.mem_write(0xFC000, cold_bytes)
                uc_inst.ctl_remove_cache(0xFB000, 0xFE200)

    uc.hook_add(UC_HOOK_INSN, _bank_out_hook, None, 1, 0, UC_X86_INS_OUT)
    if len(bank) <= 0x8000:
        uc.mem_write(0xF0000, open(GFX_EXT, "rb").read())
    for off, val in cfg.get("seg0", {}).items():
        uc.mem_write(int(off, 16), bytes([val]))
    if cfg.get("resident"):
        disk_ext_path = os.path.join(os.path.dirname(BANK), "..", "..", "disk-basic", "disk_ext.bin")
        if not cfg.get("no_disk_ext") and os.path.exists(disk_ext_path):
            with open(disk_ext_path, "rb") as disk_ext_f:
                uc.mem_write(0x14000, disk_ext_f.read())
        # segment 1000h: registration table for INT B4h + its handler
        # (the genuine segment-1000 table also lists INT B0h, which is
        # not implemented in-tree)
        uc.mem_write(0x10000, struct.pack("<HHHH", 1, 0, 0xB4, 0x0100))
        uc.mem_write(0x10100, B4_HANDLER)
        # segment 1200h: one registration table in the genuine form,
        # listing the resident INT C6h handler at 1200:0100 and, when
        # the extension module is built, INT C7h at 1200:10C2 (the
        # ext1200 image sits at segment offset 1000h and its handler
        # is at +00C2h inside the module)
        ext1200_path = os.path.join(os.path.dirname(BANK), "..", "..", "disk-basic", "ext1200.bin")
        if os.path.exists(ext1200_path):
            uc.mem_write(0x12000, struct.pack("<HHHHHH", 2,
                                              cfg.get("resident_reserved", 0),
                                              0xC6, 0x0100, 0xC7, 0x10C2))
            with open(ext1200_path, "rb") as ext1200_f:
                uc.mem_write(0x13000, ext1200_f.read())
        else:
            uc.mem_write(0x12000, struct.pack("<HHHH", 1,
                                              cfg.get("resident_reserved", 0),
                                              0xC6, 0x0100))
        uc.mem_write(0x12100,
                     C6_HANDLER_1600 if cfg.get("resident_calls_1600")
                     else C6_HANDLER)
        if "disk_file_source" in cfg or "disk_binary_hex" in cfg:
            # Synthetic resident C6 service: start, open, byte read, close.
            # File bytes use the protected-record encoding seen on the test disk.
            handler = bytes.fromhex(
                "83ff2d740d83ff00740c83ff06741831c0cfb80300cf807f01497507c647"
                "0fa031c0cfb80040cf531ebb00508edb8b1e00018a870201ff06000130e4"
                "3c1a7502b4371f5bcf")
            if cfg.get("c6_clobber_152c"):
                # Emulate commercial DISK-BASIC DI=0005h doing `mov word ptr [152Bh], ax`,
                # which writes AH=00h into 0060:152Ch (first byte of filename).
                handler = bytes.fromhex("83ff057506a32b1531c0cf") + handler
                # Adjust nothing: all internal branches in `handler` are relative.
            if "disk_binary_hex" in cfg:
                handler = handler.replace(bytes.fromhex("c6470fa0"),
                                          bytes.fromhex("c6470f01"))
            elif cfg.get("disk_plain_basic"):
                handler = handler.replace(bytes.fromhex("c6470fa0"),
                                          bytes.fromhex("c6470f80"))
            uc.mem_write(0xB0A, struct.pack("<H", 0x8000))
            if "disk_binary_hex" in cfg:
                payload = bytes.fromhex(cfg["disk_binary_hex"])
            else:
                program = tokenize(cfg["disk_file_source"])[:-2]
                if cfg.get("disk_raw_labels"):
                    program = program.replace(b"\xf5", b"\x2a")
                payload = (program if cfg.get("disk_plain_basic") else
                           bytes(((x >> 1) | (x << 7)) & 0xff for x in program))
            # Signal EOF by position, not by byte value: 1Ah can also be
            # a legitimate record-length byte inside the file.
            handler = handler.replace(bytes.fromhex("3c1a7502b437"),
                                      bytes.fromhex("813e0001") +
                                      struct.pack("<H", len(payload) + 1) +
                                      bytes.fromhex("7502b437"))
            uc.mem_write(0x12100, handler)
            uc.mem_write(0x50100, b"\0\0" + payload + b"\x1a")
    if "loader_1600" in cfg:
        uc.mem_write(0x16000, bytes.fromhex(cfg["loader_1600"]))
    if "startup_command" in cfg:
        uc.mem_write(0x802, cfg["startup_command"].encode("ascii") + b"\x00")
    if "source" in cfg:
        uc.mem_write(0x10000, tokenize(cfg["source"]))
    for address, data in cfg.get("patches", ()):
        uc.mem_write(address, bytes(data))
    uc.mem_write(KEY_PTR, struct.pack("<H", 0))
    uc.mem_write(KEY_BUF, cfg.get("keys", "").encode("latin-1") + b"\x00")
    if "cmt_files" in cfg or "cmt_raw" in cfg:
        if "cmt_raw" in cfg:
            stream = bytes.fromhex(cfg["cmt_raw"])
        else:
            stream = frame_cmt(cfg["cmt_files"])
        uc.mem_write(CMT_PTR, struct.pack("<HH", 0, len(stream)))
        uc.mem_write(CMT_BUF, stream)
    if "out" in cfg:
        # Stop as soon as the expected output is complete: the
        # no-program cold path now ends in the interactive REPL,
        # which never reaches mdl_halt.
        target = len(cfg["out"].encode("ascii"))
        if core_lib is not None:
            core_lib.pc98_basic_set_out_stop(uc._uch, OUT_LEN, target)
        else:
            def _out_hook(uc, access, address, size, value, _):
                if value >= target:
                    uc.emu_stop()
            uc.hook_add(UC_HOOK_MEM_WRITE, _out_hook,
                        begin=OUT_LEN, end=OUT_LEN + 1)
    uc.reg_write(UC_X86_REG_CS, 0xE800)
    uc.reg_write(UC_X86_REG_DS, 0x0000)
    uc.reg_write(UC_X86_REG_SS, 0x0000)
    uc.reg_write(UC_X86_REG_SP, 0x7C00)
    # the cold start copies the image to RAM segment 9000h and runs
    # there, so the halt address is in the RAM copy
    uc.emu_start(0xE8000 + cfg.get("entry", 0), 0x90000 + syms["mdl_halt"],
                 count=4000000)
    n = struct.unpack("<H", uc.mem_read(OUT_LEN, 2))[0]
    return uc, uc.mem_read(OUT_BUF, n)

def gfx_pixel(snapshot, x, y):
    """Colour value of a graphics pixel in a VRAM snapshot
    (planes at A8000h/B0000h/B8000h, 80 bytes per line)."""
    off = y * 80 + (x >> 3)
    mask = 0x80 >> (x & 7)
    colour = 0
    for plane, base in enumerate((0x8000, 0x10000, 0x18000)):
        if snapshot[base + off] & mask:
            colour |= 1 << plane
    return colour


def check_vram(spec, snapshot):
    """Assert a case's "vram" expectations against a VRAM
    snapshot (run_case with capture_vram=True):
      text_words: [cell-in-row, word] pairs - some row of the
        text screen must carry exactly these code words at
        these cells (the row is not pinned: the packaged leg
        prints below its REPL banner);
      gfx_set / gfx_clear: [x, y] pixels that must be plotted
        (nonzero colour) / untouched (colour 0)."""
    problems = []
    words = spec.get("text_words", [])
    if words:
        found = False
        for row in range(25):
            base = row * 80
            if all(struct.unpack_from("<H", snapshot,
                                      (base + cell) * 2)[0] == word
                   for cell, word in words):
                found = True
                break
        if not found:
            problems.append("text words %s not found at a row start"
                            % (words,))
    for x, y in spec.get("gfx_set", []):
        if gfx_pixel(snapshot, x, y) == 0:
            problems.append("gfx pixel (%d,%d) not plotted" % (x, y))
    for x, y in spec.get("gfx_clear", []):
        if gfx_pixel(snapshot, x, y) != 0:
            problems.append("gfx pixel (%d,%d) plotted, want clear"
                            % (x, y))
    return problems


def check_cold(case, bank, syms):
    cfg = case["cold"]
    uc, out = run_cold(bank, syms, cfg)
    out = out.decode("ascii", "replace")
    problems = []
    if "out" in cfg and out != cfg["out"]:
        problems.append("output: expected %r got %r" % (cfg["out"], out))
    if "out_contains" in cfg and cfg["out_contains"] not in out:
        problems.append("output contains: expected %r got %r"
                        % (cfg["out_contains"], out))
    for addr, size, want in cfg.get("mem", []):
        if isinstance(want, str) and want.startswith("sym:"):
            if want[4:] not in syms:
                problems.append("missing symbol %s" % want[4:])
                continue
            want = syms[want[4:]]
        got = int.from_bytes(uc.mem_read(addr, size), "little")
        if got != want:
            problems.append("mem[%#06x] (%dB): want %#x got %#x"
                            % (addr, size, want, got))
    for addr, want in cfg.get("memstr", []):
        got = uc.mem_read(addr, len(want)).decode("ascii", "replace")
        if got != want:
            problems.append("memstr[%#06x]: want %r got %r" % (addr, want, got))
    for row, want in cfg.get("screen", []):
        raw = uc.mem_read(0xA0000 + row * 160, 160)
        got = "".join(chr(raw[i * 2]) if 0x20 <= raw[i * 2] < 0x7F
                      else " " for i in range(80)).rstrip()
        if got != want.rstrip():
            problems.append("screen row %d: want %r got %r"
                            % (row, want.rstrip(), got))
    if "log" in cfg:
        n = int.from_bytes(uc.mem_read(LOG_CNT, 2), "little")
        got = [int.from_bytes(uc.mem_read(LOG_BUF + 2 * i, 2), "little")
               for i in range(n)]
        if got != cfg["log"]:
            problems.append("call log: want %s got %s"
                            % (["%#x" % v for v in cfg["log"]],
                               ["%#x" % v for v in got]))
    return problems

def main():
    break_label = None
    args = sys.argv[1:]
    if "--break" in args:
        i = args.index("--break"); break_label = args[i + 1]
    bank = open(BANK, "rb").read()
    syms = symbols()
    if "--list-image" in args:
        # local verification aid: LIST an existing tokenized image file
        # (e.g. a genuine specimen) and write the raw output bytes.
        path = args[args.index("--list-image") + 1]
        image = open(path, "rb").read()
        out, _, _ = run_case(bank, syms, image, syms["harness_list"], count=200000000)
        sys.stdout.buffer.write(out)
        return 0
    cases = load_cases(os.path.join(ROOT, "tests", "cases"))
    total = passed = skipped = 0
    active_category = None
    for case in cases:
        category = case.get("category", "other")
        if category != active_category:
            active_category = category
            print("\n[%s]" % category.replace("-", " ").title())
        if case.get("deferred") or case.get("skip"):
            skipped += 1
            reason = case.get("deferred_reason", "deferred")
            print("SKIP %s (%s)" % (case["name"], reason))
            continue
        if "cold" in case:
            total += 1
            problems = check_cold(case, bank, syms)
            ok = not problems
            passed += ok
            print("%s %s/cold" % ("PASS" if ok else "FAIL", case["name"]))
            for p in problems: print("  " + p)
            continue
        if "vram" in case:
            total += 1
            image = tokenize(case["source"])
            got, regs, serial, vram, mode = run_case(
                bank, syms, image, syms["harness_run"],
                capture_vram=True)
            problems = check_vram(case["vram"], vram)
            ok = not problems
            passed += ok
            print("%s %s/run" % ("PASS" if ok else "FAIL", case["name"]))
            for p in problems: print("  " + p)
            continue
        image = tokenize(case["source"])
        for mode in ("list", "run"):
            if mode not in case: continue
            total += 1
            entry = syms["harness_list" if mode == "list" else "harness_run"]
            bk = 0xE8000 + syms[break_label] if break_label else None
            serial_in_text = case.get("serial_input", case.get("serial_in"))
            got, regs, serial = run_case(
                bank, syms, image, entry, bk, memory=case.get("memory"),
                keys=case.get("keys"),
                serial_input=(serial_in_text.encode("latin-1")
                              if serial_in_text is not None else None))
            got = got.decode("latin-1")
            ok = got == case[mode]
            passed += ok
            print("%s %s/%s" % ("PASS" if ok else "FAIL", case["name"], mode))
            if regs: print("  break regs:", regs)
            if not ok:
                print("  expected: %r" % case[mode])
                print("  got:      %r" % got)
            if "serial" in case:
                serial = serial.decode("ascii", "replace")
                serial_ok = serial == case["serial"]
                total += 1; passed += serial_ok
                print("%s %s/serial" % ("PASS" if serial_ok else "FAIL", case["name"]))
                if not serial_ok: print("  expected: %r\n  got:      %r" % (case["serial"], serial))
    failed = total - passed
    if skipped:
        print("%s (%d/%d failed, %d skipped)" % ("FAIL" if failed else "PASS", failed, total, skipped))
    else:
        print("%s (%d/%d failed)" % ("FAIL" if failed else "PASS", failed, total))
    return 0 if passed == total else 1

if __name__ == "__main__":
    sys.exit(main())
