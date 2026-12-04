/* The extension executes at F000:0000 from BIOS bank 6. */
ENTRY(mdl_gfx_draw_ext)
SECTIONS {
  . = 0;
  .text : { *(.text.entry) *(.text) }
  .rodata : { *(.rodata*) }
  .data : { *(.data*) }
  . = 0x1000;
  .harness_entry : { *(.text.harness_entry) }
  . = 0x1400;
  .rnd_entry : { *(.text.rnd_entry) }
  . = 0x1500;
  .strcmp_entry : { *(.text.strcmp_entry) }
  . = 0x1700;
  .relop_entry : { *(.text.relop_entry) }
  . = 0x1a00;
  .kwtab : { *(.kwtab) }
  . = 0x1d00;
  .functab : { *(.functab) }
  . = 0x2000;
  .array_ref : { *(.text.array_ref) }
  . = 0x2200;
  .array_dim : { *(.text.array_dim) }
  . = 0x2600;
  .dim_statement : { *(.text.dim_statement) }
  . = 0x2a00;
  .input_parse : { *(.text.input_parse) }
  . = 0x2d00;
  .resident_table : { KEEP(*(.resident_table)) }
  . = 0x2e00;
  .paint_engine : { *(.text.paint_engine) }
  . = 0x3000;
  .fill_engine : { *(.text.fill_engine) }
  . = 0x3200;
  .clear_engine : { *(.text.clear_engine) }
  ASSERT(SIZEOF(.array_ref) <= 0x200, "array reference helper exceeds its slot")
  ASSERT(SIZEOF(.array_dim) <= 0x200, "array DIM helper exceeds its slot")
  ASSERT(SIZEOF(.kwtab) <= 0x300, "keyword table exceeds its BIOS-bank slot")
  ASSERT(ADDR(.functab) + SIZEOF(.functab) <= 0x8000,
         "function table exceeds BIOS bank 6")
  ASSERT(SIZEOF(.resident_table) == 28, "resident library table size changed")
  ASSERT(SIZEOF(.fill_engine) <= 0x200, "fill services exceed their slot")
  ASSERT(SIZEOF(.clear_engine) <= 0x200, "clear service exceeds its slot")
  ASSERT(SIZEOF(.paint_engine) <= 0x200, "PAINT service exceeds its slot")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
