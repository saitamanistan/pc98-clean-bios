/* The extension executes at F000:0000 from BIOS bank 6. */
ENTRY(mdl_gfx_draw_ext)
SECTIONS {
  . = 0;
  .text_entry : { *(.text.entry) }
  . = 0x02c2;
  .numeric_math_entry : { *(.numeric_math_entry) }
  .numeric_math_body : { *(.numeric_math_body) }
  . = 0x0c00;
  .numeric_slow : { *(.numeric_slow) }
  . = 0x4000;
  .text : { *(.text) }
  .rodata : { *(.rodata*) }
  .data : { *(.data*) }
  . = 0x6360;
  .com_load_ext : { *(.text.com_load_ext) }
  . = 0x6452;
  .double_api : { *(.double_api) }
  .double_eval : { *(.double_eval) }
  .numeric_format_helpers : { *(.numeric_format_helpers) }
  . = 0x7520;
  .val_radix : { *(.text.val_radix) }
  . = 0x1000;
  .harness_entry : { *(.text.harness_entry) }
  . = 0x1220;
  .input_parse : { *(.text.input_parse) }
  . = 0x1400;
  .rnd_entry : { *(.text.rnd_entry) }
  . = 0x1500;
  .strcmp_entry : { *(.text.strcmp_entry) }
  . = 0x1700;
  .relop_entry : { *(.text.relop_entry) }
  . = 0x1800;
  .numeric_shift : { *(.text.rint_ashlsi3) *(.text.rint_lshrsi3) }
  . = 0x1890;
  .radix_str : { *(.text.radix_str) }
  . = 0x1a00;
  .kwtab : { *(.kwtab) }
  . = 0x1d00;
  .functab : { *(.functab) }
  . = 0x2000;
  .array_ref : { *(.text.array_ref) }
  . = 0x2200;
  .array_dim : { *(.text.array_dim) }
  . = 0x2300;
  .control_else : { *(.control_else) }
  . = 0x2490;
  .gfx_map : { *(.text.gfx_map) }
  . = 0x2600;
  .dim_statement : { *(.text.dim_statement) }
  . = 0x2a00;
  .control_scan : { *(.control_scan) *(.control_wend) }
  . = 0x2d00;
  .resident_table : { KEEP(*(.resident_table)) }
  . = 0x2e00;
  .paint_engine : { *(.text.paint_engine) }
  . = 0x3000;
  .fill_engine : { *(.text.fill_engine) }
  . = 0x3200;
  .clear_engine : { *(.text.clear_engine) }
  . = 0x3400;
  .numeric_memcpy : { *(.numeric_memcpy) }
  . = 0x3500;
  .numeric_runtime : { *(.numeric_runtime) }
  . = 0x35f0;
  .val_ext : { *(.text.val_ext) }
  . = 0x3800;
  .numeric_store : { *(.numeric_store) }
  . = 0x3900;
  .console_ext : { *(.text.console_ext) }
  . = 0x3a00;
  .numeric_format : { *(.numeric_format) }
  . = 0x3da0;
  .mbf_ext : { *(.text.mbf_ext) }
  . = 0x7700;
  .kanji_ext : { *(.text.kanji_gate) *(.text.kanji_ext) }
  ASSERT(SIZEOF(.array_ref) <= 0x200, "array reference helper exceeds its slot")
  ASSERT(SIZEOF(.array_dim) <= 0x200, "array DIM helper exceeds its slot")
  ASSERT(ADDR(.control_else) + SIZEOF(.control_else) <= 0x2490,
         "ELSE scan exceeds its slot")
  ASSERT(ADDR(.gfx_map) + SIZEOF(.gfx_map) <= 0x2600,
         "gfx_map exceeds its slot")
  ASSERT(mdl_basic_control_scan == 0x2a00 &&
         ADDR(.control_scan) + SIZEOF(.control_scan) <= 0x2d00,
         "control scan exceeds its slot")
  ASSERT(SIZEOF(.kwtab) <= 0x300, "keyword table exceeds its BIOS-bank slot")
  ASSERT(ADDR(.functab) + SIZEOF(.functab) <= 0x8000,
         "function table exceeds BIOS bank 6")
  ASSERT(SIZEOF(.resident_table) == 28, "resident library table size changed")
  ASSERT(SIZEOF(.fill_engine) <= 0x200, "fill services exceed their slot")
  ASSERT(SIZEOF(.clear_engine) <= 0x200, "clear service exceeds its slot")
  ASSERT(SIZEOF(.numeric_runtime) <= 0x100, "numeric runtime exceeds its slot")
  ASSERT(ADDR(.val_ext) + SIZEOF(.val_ext) <= 0x3800, "val_ext exceeds its slot")
  ASSERT(ADDR(.numeric_shift) + SIZEOF(.numeric_shift) <= 0x1890,
         "numeric shift exceeds its slot")
  ASSERT(ADDR(.radix_str) + SIZEOF(.radix_str) <= 0x1a00,
         "radix_str exceeds its slot")
  ASSERT(ADDR(.numeric_slow) + SIZEOF(.numeric_slow) <= 0x1000,
         "numeric rounding exceeds its slot")
  ASSERT(ADDR(.input_parse) + SIZEOF(.input_parse) <= 0x1400,
         "input parse exceeds its slot")
  ASSERT(SIZEOF(.numeric_store) <= 0x100, "numeric store exceeds its slot")
  ASSERT(ADDR(.console_ext) + SIZEOF(.console_ext) <= 0x3a00, "console_ext exceeds its slot")
  ASSERT(ADDR(.com_load_ext) + SIZEOF(.com_load_ext) <= 0x6452, "com_load_ext exceeds its slot")
  ASSERT(SIZEOF(.numeric_format) <= 0x3a0, "numeric formatter exceeds its slot")
  ASSERT(ADDR(.mbf_ext) + SIZEOF(.mbf_ext) <= 0x4000, "mbf_ext exceeds its slot")
  ASSERT(SIZEOF(.numeric_format_helpers) <= 0x0500,
         "numeric formatter helpers exceed extension space")
  ASSERT(ADDR(.kanji_ext) == 0x7700 &&
         SIZEOF(.kanji_ext) <= 0x900,
         "kanji/data extension service exceeds its slot")
  ASSERT(basic_kanji_data_ext == 0x7700,
         "kanji/data extension gate moved from its fixed address")
  ASSERT(SIZEOF(.numeric_math_entry) <= 0x100,
         "numeric math gate exceeds its slot")
  ASSERT(ADDR(.numeric_math_entry) == 0x02c2 &&
         mdl_numeric_math_ext == 0x02c2 &&
         ADDR(.numeric_math_body) == 0x033e &&
         ADDR(.numeric_math_body) + SIZEOF(.numeric_math_body) <= 0x1000,
         "numeric math kernels exceed the reserved low-bank gap")
  ASSERT(SIZEOF(.numeric_math_body) <= 0x800,
         "numeric math kernels exceed extension space")
  ASSERT(SIZEOF(.double_api) <= 0x800, "double evaluator entry exceeds its slot")
  ASSERT(SIZEOF(.double_eval) <= 0x2000, "double evaluator exceeds its slot")
  ASSERT(SIZEOF(.numeric_memcpy) <= 0x100, "runtime memcpy exceeds its slot")
  ASSERT(mdl_numeric_operation_ext == 0x3500,
         "numeric operation gate address changed")
  ASSERT(mdl_numeric_store_double_ext == 0x3800,
         "numeric store gate address changed")
  ASSERT(mdl_numeric_format_ext == 0x3a00,
         "numeric formatter gate address changed")
  ASSERT(mdl_numeric_eval_ext == 0x6452,
         "double evaluator gate address changed")
  ASSERT(ADDR(.numeric_format_helpers) + SIZEOF(.numeric_format_helpers) <= 0x7520,
         "packed extension sections exceed val_radix gate at 0x7520")
  ASSERT(ADDR(.val_radix) + SIZEOF(.val_radix) <= 0x7700,
         "val_radix exceeds its slot")
  ASSERT(SIZEOF(.paint_engine) <= 0x200, "PAINT service exceeds its slot")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
