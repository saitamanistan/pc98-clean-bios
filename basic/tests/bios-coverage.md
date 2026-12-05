# BASIC machine-service coverage

This table tracks the current machine-layer routes used by the in-tree BASIC. It is separate
from [`../../spec/basic/genuine-basic-bios-calls.md`](../../spec/basic/genuine-basic-bios-calls.md),
which records the statically measured call surface of the reference BASIC ROM.
The contracts below are defined by the linked BIOS and BASIC SPEC sheets.

**Reference architecture gap:** the genuine BASIC sends drawing operations
through graph LIO vectors A0h–AFh, with supporting direct calls to BIOS
resident services. It does not use INT 18h AH=40h onward for its drawing
path. The in-tree routes listed below (including INT 18h AH=45h/46h) are
therefore current implementation behavior, not a verified match for the
genuine ROM. See [`graphics-lio.md`](../../spec/basic/graphics-lio.md);
the LIO and resident-service contracts are still being analyzed.

| BASIC operation | BIOS call | SPEC | BASIC test cases | `make test` path |
|---|---|---|---|---|
| Read a key | INT 18h AH=00h | [`spec/bios/minimal-boot.md` §5](../../spec/bios/minimal-boot.md) | `repl_basic`, `repl_edit`, `repl_bs`, `repl_err` | CPU MDL input model; BIOS service is tested separately by the `core` cases |
| Write a graphics pixel | INT 18h AH=45h | [`PSET`](../../spec/basic/statements/pset.md), [`PRESET`](../../spec/basic/statements/preset.md), [`INT 18h AH=45h`](../../spec/bios/spec-18-45.md) | `gfx_pset_point_readback`, `gfx_point_statement_step`, `gfx_preset_clears_pixel` | CPU MDL model and full ROM with the project BIOS bank and POST-installed IVT |
| Draw lines, outlines, and filled rectangles | INT 18h AH=47h, AH=45h for BF interior | [`LINE`](../../spec/basic/statements/line.md), [`INT 18h AH=47h`](../../spec/bios/spec-18-47.md), [`INT 18h AH=45h`](../../spec/bios/spec-18-45.md) | `gfx_line_horizontal_point_readback`, `gfx_line_omitted_start_uses_point`, `gfx_line_step_diagonal_and_endpoint`, `gfx_line_style_mask_repeats`, `gfx_line_rectangle_outline`, `gfx_line_filled_rectangle` | CPU MDL model and full ROM with the project BIOS bank and POST-installed IVT |
| Read a graphics pixel | INT 18h AH=46h | [`POINT`](../../spec/basic/functions/point.md), [`INT 18h AH=46h`](../../spec/bios/spec-18-46.md) | `gfx_pset_point_readback`, `gfx_point_statement_step`, `gfx_preset_clears_pixel` | CPU MDL model and full ROM with the project BIOS bank and POST-installed IVT |
| Apply COLOR's foreground default to drawing statements | INT 18h AH=45h / AH=47h | [`COLOR`](../../spec/basic/statements/color.md), [`PSET`](../../spec/basic/statements/pset.md), [`LINE`](../../spec/basic/statements/line.md) | `gfx_color_foreground_default` | Foreground state comes from COLOR; pixel output is written through the project BIOS in the full-ROM run |
| Clear the graphics viewport | Direct plane-memory clear in the MDL | [`CLS`](../../spec/basic/statements/cls.md), [`VIEW`](../../spec/basic/statements/view.md) | `gfx_cls_graphics_clear`, `gfx_cls_both_clear`, `gfx_view_cls_keeps_border` | CPU MDL and full ROM confirm viewport clearing and explicit border preservation; no BIOS graphics-clear service is used |
| Track and apply the viewport | INT 18h AH=45h for fill and AH=47h for border/line; core clipping on points and line dots | [`VIEW`](../../spec/basic/statements/view.md), [`VIEW(kind)`](../../spec/basic/functions/view.md) | `gfx_view_function_and_lp`, `gfx_view_fill_border_and_clip`, `gfx_view_clips_line`, `gfx_view_rejects_degenerate_rectangle`, `gfx_line_bf_respects_viewport` | Full ROM runs through project BIOS for fill/border and clipped drawing |
| Open, receive cassette bytes, close | INT 1Ah AH=00h, 01h, 04h | [`cassette-load.md`](../../spec/basic/statements/cassette-load.md), [`INT 1Ah cassette group`](../../spec/bios/spec-1a-cmt.md) | `cmt_load`, `cmt_load_run`, `cmt_load_trunc`, `cmt_verify_ok`, `cmt_verify_bad` | CPU MDL byte-stream model; BASIC-to-BIOS cassette integration is not yet in the full ROM suite |
| Open, write serial bytes, close | INT 19h AH=00h, 02h, 01h | [`COM`](../../spec/basic/statements/com.md), [`INT 19h`](../../spec/bios/bios-functions.md#int-19h--rs-232c) | `serial_print_text_and_number` | CPU MDL capture and full ROM through the project BIOS bank |
| Open, receive serial bytes, close | INT 19h AH=00h, 04h, 01h (AH=04h project assignment pending) | [`serial-input.md`](../../spec/basic/statements/serial-input.md), [`INT 19h AH=04h`](../../spec/bios/spec-19-04.md) | `serial_input_reads_numeric_value`, `serial_input_reads_multiple_values`, `serial_input_quoted_string_with_comma`, `serial_line_input_preserves_commas_and_spaces` (all deferred) | Bench UART is transmit-only; cases deferred until a bench serial-input stub exists. The closed-channel AH=04h return is pinned by the core case `CORE-RS232C-SET` |
| Write text and clear the text screen | Direct text VRAM / cursor work area; no BIOS call | [`console.md`](../../spec/basic/console.md), [`CLS`](../../spec/basic/statements/cls.md) | `hello`, `repl_basic`, `cls_text_default`, `cls_text_mode1` | CPU MDL capture and full ROM; graphics BIOS calls are not involved |

The full ROM path loads the bank set, boots through the BIOS POST, and executes
the in-tree BASIC ROM. Therefore the `gfx_*` results exercise the project's
INT 18h AH=45h/46h handlers. They verify the current implementation path only;
they do not exercise or verify the genuine ROM's graph-LIO architecture.
