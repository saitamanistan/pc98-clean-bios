import ctypes
import unittest
from test_gui_core_abi import _load_lib


class TextGdcAreaTest(unittest.TestCase):
    def test_split_display_uses_second_area(self):
        lib = _load_lib()
        lib.gfx_create.restype = ctypes.c_void_p
        lib.gfx_destroy.argtypes = [ctypes.c_void_p]
        lib.gfx_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        lib.gfx_render_rgb24.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                        ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        lib.gfx_render_rgb24.restype = ctypes.c_uint32
        g = lib.gfx_create()
        mem = (ctypes.c_uint8 * 0x100000)()
        font = (ctypes.c_uint8 * 0x1800)()
        rgb = (ctypes.c_uint8 * (640 * 400 * 3))()
        # The normal final screen row is blank. Area 1 points to a separate cell.
        mem[0xa0000 + 0x800 * 2] = 65
        mem[0xa2000 + 0x800 * 2] = 0xe1
        for i in range(16):
            font[0x800 + 65 * 16 + i] = 0xff
        def area(slot, start, lines):
            lib.gfx_port_out(g, 0x62, 0x70 + slot * 4)
            for b in (start & 255, start >> 8, (lines << 4) & 255, ((lines << 4) >> 8) | 0x40):
                lib.gfx_port_out(g, 0x60, b)
        try:
            area(0, 0, 384)
            area(1, 0x800, 16)
            lib.gfx_render_rgb24(g, mem, font, len(font), rgb, len(rgb), 1)
            self.assertEqual(bytes(rgb[384 * 640 * 3:384 * 640 * 3 + 3]), b"\xff\xff\xff")
            self.assertEqual(bytes(rgb[0:3]), b"\x00\x00\x00")
        finally:
            lib.gfx_destroy(g)

    def test_40_column_text_doubles_pixels_and_skips_odd_cells(self):
        lib = _load_lib()
        lib.gfx_create.restype = ctypes.c_void_p
        lib.gfx_destroy.argtypes = [ctypes.c_void_p]
        lib.gfx_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        lib.gfx_render_rgb24.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
        ]
        gfx = lib.gfx_create()
        self.addCleanup(lib.gfx_destroy, gfx)
        mem = (ctypes.c_uint8 * 0x100000)()
        font = (ctypes.c_uint8 * 0x1800)()
        rgb = (ctypes.c_uint8 * (640 * 400 * 3))()
        for cell in (0, 1, 2, 80):
            mem[0xA0000 + cell * 2] = 65
            mem[0xA2000 + cell * 2] = 0xE1
        font[0x800 + 65 * 16] = 0x80

        lib.gfx_port_out(gfx, 0x68, 0x05)
        lib.gfx_render_rgb24(gfx, mem, font, len(font), rgb, len(rgb), 1)
        self.assertEqual(bytes(rgb[:9]), b"\xff" * 6 + b"\0" * 3)
        self.assertEqual(bytes(rgb[24:27]), b"\0" * 3)
        self.assertEqual(bytes(rgb[48:54]), b"\xff" * 6)
        self.assertEqual(bytes(rgb[16 * 640 * 3:16 * 640 * 3 + 6]), b"\xff" * 6)

    def test_graphic_attribute_bit4_renders_simple_graph_pattern(self):
        lib = _load_lib()
        lib.gfx_create.restype = ctypes.c_void_p
        lib.gfx_destroy.argtypes = [ctypes.c_void_p]
        lib.gfx_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        lib.gfx_render_rgb24.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
        ]
        lib.gfx_render_rgb24.restype = ctypes.c_uint32
        gfx = lib.gfx_create()
        self.addCleanup(lib.gfx_destroy, gfx)
        mem = (ctypes.c_uint8 * 0x100000)()
        font = (ctypes.c_uint8 * 0x1800)()
        rgb = (ctypes.c_uint8 * (640 * 400 * 3))()
        # Make the glyph for 0x33 solid so rendering the font would be obvious.
        for i in range(16):
            font[0x800 + 0x33 * 16 + i] = 0xFF
        # ATRSEL=1 (68h command 01h): attribute bit 4 selects simple graph.
        lib.gfx_port_out(gfx, 0x68, 0x01)
        mem[0xA0000] = 0x33
        mem[0xA2000] = 0xF1
        mem[0xA0000 + 2] = 0xCC
        mem[0xA2000 + 2] = 0xF1

        lib.gfx_render_rgb24(gfx, mem, font, len(font), rgb, len(rgb), 1)

        white = b"\xff\xff\xff"
        black = b"\x00\x00\x00"
        # 0x33 lights rows 0-1 (top half of the 8x16 cell); 0xCC rows 2-3.
        self.assertEqual(bytes(rgb[0:3]), white)
        self.assertEqual(bytes(rgb[(4 * 640 + 4) * 3:(4 * 640 + 4) * 3 + 3]), white)
        self.assertEqual(bytes(rgb[(8 * 640) * 3:(8 * 640) * 3 + 3]), black)
        self.assertEqual(bytes(rgb[(0 * 640 + 8) * 3:(0 * 640 + 8) * 3 + 3]), black)
        self.assertEqual(bytes(rgb[(8 * 640 + 8) * 3:(8 * 640 + 8) * 3 + 3]), white)
        self.assertEqual(bytes(rgb[(15 * 640 + 15) * 3:(15 * 640 + 15) * 3 + 3]), white)

    def test_csrform_dc_controls_cursor_visibility(self):
        lib = _load_lib()
        lib.gfx_create.restype = ctypes.c_void_p
        lib.gfx_destroy.argtypes = [ctypes.c_void_p]
        lib.gfx_port_out.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        lib.gfx_render_rgb24.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                        ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        lib.gfx_render_rgb24.restype = ctypes.c_uint32
        g = lib.gfx_create()
        mem = (ctypes.c_uint8 * 0x100000)()
        font = (ctypes.c_uint8 * 0x1800)()
        rgb = (ctypes.c_uint8 * (640 * 400 * 3))()
        # Even if [053Eh] is non-zero, CSRFORM DC=0 hides the cursor and DC=1 shows it.
        mem[0x053E] = 1
        try:
            lib.gfx_port_out(g, 0x62, 0x4B)
            for b in (0x0F, 0x00, 0x7B):
                lib.gfx_port_out(g, 0x60, b)
            lib.gfx_render_rgb24(g, mem, font, len(font), rgb, len(rgb), 1)
            self.assertEqual(bytes(rgb[0:3]), b"\x00\x00\x00")

            lib.gfx_port_out(g, 0x62, 0x4B)
            for b in (0x8F, 0x00, 0x7B):
                lib.gfx_port_out(g, 0x60, b)
            lib.gfx_render_rgb24(g, mem, font, len(font), rgb, len(rgb), 1)
            self.assertEqual(bytes(rgb[0:3]), b"\xff\xff\xff")
        finally:
            lib.gfx_destroy(g)

    def test_text_color_palette_and_color4_not_reverse(self):
        """Verify all PC-98 text color attributes render exact RGB pixels (COLOR 4 = green, not reverse)."""
        lib = _load_lib()
        lib.gfx_create.restype = ctypes.c_void_p
        lib.gfx_destroy.argtypes = [ctypes.c_void_p]
        lib.gfx_render_rgb24.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
        ]
        lib.gfx_render_rgb24.restype = ctypes.c_uint32
        gfx = lib.gfx_create()
        self.addCleanup(lib.gfx_destroy, gfx)
        mem = (ctypes.c_uint8 * 0x100000)()
        font = (ctypes.c_uint8 * 0x1800)()
        rgb = (ctypes.c_uint8 * (640 * 400 * 3))()
        # Leftmost pixel lit, second pixel unlit in char 'A'.
        font[0x800 + 65 * 16] = 0x80
        expected = {
            1: (0x21, b"\x00\x00\xff"),  # blue
            2: (0x41, b"\xff\x00\x00"),  # red
            3: (0x61, b"\xff\x00\xff"),  # magenta
            4: (0x81, b"\x00\xff\x00"),  # green (NOT 0xE5 white reverse)
            5: (0xA1, b"\x00\xff\xff"),  # cyan
            6: (0xC1, b"\xff\xff\x00"),  # yellow
            7: (0xE1, b"\xff\xff\xff"),  # white
        }
        for col, (attr, _) in expected.items():
            mem[0xA0000 + col * 2] = 65
            mem[0xA2000 + col * 2] = attr
        lib.gfx_render_rgb24(gfx, mem, font, len(font), rgb, len(rgb), 1)
        for col, (_, fg_rgb) in expected.items():
            px0 = (col * 8) * 3
            px1 = (col * 8 + 1) * 3
            self.assertEqual(bytes(rgb[px0:px0 + 3]), fg_rgb)
            self.assertEqual(bytes(rgb[px1:px1 + 3]), b"\x00\x00\x00")
        # Reverse video (0xE5 = white + RV bit 2): lit dot becomes black, unlit becomes white.
        mem[0xA0000 + 8 * 2] = 65
        mem[0xA2000 + 8 * 2] = 0xE5
        lib.gfx_render_rgb24(gfx, mem, font, len(font), rgb, len(rgb), 1)
        px0 = (8 * 8) * 3
        px1 = (8 * 8 + 1) * 3
        self.assertEqual(bytes(rgb[px0:px0 + 3]), b"\x00\x00\x00")
        self.assertEqual(bytes(rgb[px1:px1 + 3]), b"\xff\xff\xff")


if __name__ == "__main__":
    unittest.main()
