# Handoff

Updated: 2026-12-07

## Purpose and Current State

This repository contains a clean-room PC-98 firmware implementation (BIOS and ROM BASIC).

### IDE BIOS Status
- **Implemented:** IDE POST primary-master `IDENTIFY` detection and `INT 1Bh` services: `INITIALIZE`, `SENSE`, extended `SENSE`, and 512-byte LBA/CHS PIO sector `READ`/`WRITE` for classes `00h`/`80h` and unit 0.
- **Not implemented:** `FORMAT` and fixed-disk IPL.

### Latest BASIC Compatibility Checkpoint (2026-12-07)
- **Live genuine-ROM comparison:** **39 matches, 5 mismatches, 0 runner errors** out of 44 programs (including `mt05_pi` and `st17_on_err_fn`). The 5 remaining corpus differences lie outside error handling, `CVD`, and `mt05` rounding.
- **Standard test suite:** 327 CPU harness cases and 268 packaged-ROM cases pass, with 13 skips each.
- **Image layout:** The packaged BASIC body is 65,370 bytes, leaving 166 bytes free in its executable window and 3,660 bytes free after its cold code in bank 7. (The standalone `basic_gfx_ext.bin` build has fixed-section overlaps reproduced on the parent commit, but the packaged ROM uses the linked BASIC image and does not require that standalone build.)

---

## BASIC Compatibility Milestones (2026-12-07)

1. **Cold-start repair & `.venv` restoration:**
   - Restored the shared `.venv` inside WSL (Python 3.12.3, Unicorn 2.1.4) after a Windows-side `uv sync` broke it.
   - Implemented the `Disk version` identifier (later omitted from the console boot banner at the owner's request while keeping the work-area record) and the no-program `How many files(0-15)?` prompt in `basic/src/entry.c` (`spec/basic/repl.md`, `basic/tests/cases/boot-repl.toml`).
   - Full Unicorn corpus rerun: 18 matches, 20 mismatches, 0 runner errors (see [basic-compatibility.md](basic-compatibility.md) and [Measured BASIC compatibility regressions](../spec/basic/unicorn-regressions.md)).

2. **Exponentiation, division by zero, strings, and `FOR`/fractions:**
   - Fixed left-associative exponentiation and the sign of real division-by-zero saturation (`st16_logic_bits` and `st11_divzero_real` pass).
   - Fixed string `+` concatenation and variable-led string comparisons (`mt10_digits`, `st04_if`, `st05_strings` match).
   - Folded the sine kernel into the central quadrant (`COS(1)` passes; `ops_funcs` still differed on `TAN(.5)`).
   - Added zero-trip `FOR`, ordinary multi-variable `NEXT`, and leading-point fractions in the host tokenizer (`st01_for_next` and `edge/ed02_for_while_flow` match). Note: a zero-trip `FOR` whose closing `NEXT` list also names an enclosing active loop still needs a regression and continuation handling.

3. **`OPTION BASE`, `RETURN`, `DATA` decimals, radix, `TAN(.5)`, `MID$`/`INSTR`:**
   - `OPTION BASE` now sets the lower bound for numeric arrays (including cached accesses) and resets on `CLEAR` and `RUN` (`st07_option_base` matches).
   - Standalone `RETURN` reports `RETURN without GOSUB in <line>` for stored programs.
   - `DATA` scanner classifies signed decimal fractions and converts them via decimal `VAL` while preserving raw strings (`mt09_poly` passes; exponent notation in `DATA` remains unverified).
   - Added signed 16-bit hex/octal evaluation, octal token `0Bh`, and canonical `LIST` prefix `&O` (`edge/ed05_int_div_logic` matches; 30/44).
   - Fixed `TAN(.5)` precision by evaluating the sine of the complementary angle directly in the cosine path.
   - Added `MID$` assignment (supporting forward copy when source and destination share a variable), `INSTR`, and string-expression entry whitespace handling (`edge/ed04_string_funcs`, `edge/ed06_print_using_math`, and `ops/ops_convert` match; 32/44).

4. **`PRINT USING`:**
   - Implemented from 23 one-line probe programs measured against the genuine ROM (`spec/basic/statements/print-using.md`, `basic/tests/cases/print-using.toml`).
   - Covers `!` and `@` string fields (literal `&` and single `\`), `\\` numeric backslash field, `#`/`.` runs with half-away-from-zero rounding, leading-zero units, `$$`, `**`, leading `+`, trailing `-`, comma groups surviving overflow, `^^^^`, `%` overflow marker, `_` escapes, and repeating patterns. Brought live comparison to 33/44.

5. **Double-precision printing, literal typing, and `DRAW`:**
   - Implemented literal typing (<=7 digits single, >=8 digits double; `#`/`D` double, `!` single, `%` integer) and 16-digit double `PRINT` formatting over the `-17..+15` fixed window (`-7..+5` for single), plus isolated nested double evaluation state (`spec/basic/numeric-model.md`, `basic/tests/cases/double-precision.toml`). Brought live comparison to 34/44.
   - Structural boundary noted: genuine ROM uses a 55-bit MBF double mantissa vs. in-tree 53-bit IEEE storage, causing last-digit differences on non-dyadic double division (`ops_arith_lit`, `ops_arith_mix`, `ops_arith_var`).
   - Measured `DRAW` on the genuine ROM: it reports `Feature not available in <line>` in every mode (`spec/basic/statements/draw.md`), so `DRAW` cases remain deferred.

6. **Subnormal literal flush, `DEF`-type/`SWAP`, `DEF FN`, `mt05_pi`, `CVD`, and `ON ERROR GOTO`:**
   - Measured subnormal single literals (`<= 4.0E-39` flushes to 0; `>= 4.1E-39` survives; exact boundary in `(4.0E-39, 4.1E-39]` `UNVERIFIED`, with non-monotonic behavior observed across spellings). Tokenize-time flush fixed `st13_underflow` (35/44).
   - Relocated `PRINT USING` numeric rendering to BIOS bank 7 (`F800:4000`), restored `DEF`-type and scalar `SWAP` (`st14_type_conv` and `st15_deftype_swap` match; 37/44), and moved MBF double encode/decode helpers (`F800:4004`, `F800:4008`) and single formatter (`F800:400C`) to bank 7.
   - Added stored numerical `DEF FN` with multiple single-precision parameters, shadowing, free-variable lookup, and redefinition.
   - Fixed `mt05_pi` display rounding by performing decimal scaling at double precision (38/44).
   - Preserved decoded double operands for compound `CVD` arithmetic while avoiding double evaluation of string operands.
   - Implemented `ON ERROR GOTO`, `ERROR`, `ERR`/`ERL`, and `RESUME` (`0`, `NEXT`, line number, disabled trapping, handler errors, missing handlers) with scanner and error strings in bank 7 at `F800:4014` and `F800:401C`, matching `st17_on_err_fn` (39/44).

---

## IDE BIOS & Emulator Verification

### Environment and Boundaries
Local repository work, builds, tests, and emulator verification are authorized. On the Windows host without native `ia16-elf-gcc`, WSL execution previously encountered `E_ACCESSDENIED` in one turn. QEMU-pc98 TCG was run from a verified temporary package, and NP21W MCP checks used isolated profiles and cloned media. Do not commit credentials, machine-specific paths, reference ROM bytes, or test disk images.

### Evidence
- **Unicorn:** `spec/bios/spec-1b-ide.md` and `src/bios/ide.c` implement bounded `IDENTIFY` probing, IDE class registration, geometry reporting, and ATA PIO sector transfers. Eight IDE Unicorn cases cover LBA/CHS boundary reads, mock-sector writes, invalid requests, `ATA ERR`, and stuck-`BSY` handling; the core suite passed all 66 declared expectations.
- **NP21W:** Read-only checks showed project BIOS bytes loaded at `E8000h`, but NP21W rewrote reset to `FD80:0000`, `INT 1Bh` to `FD80:A800`, and the IDE class table to `D800h`, executing its HLE paths instead of project ROM handlers.
- **QEMU-pc98 TCG:** Executed project reset and IDE handler against a temporary raw copy of the supplied HDI payload: POST published the disk, `AH=84h` returned 512-byte sectors and QEMU geometry `203/16/63`, and `AH=06h` returned sector 0 byte-for-byte with an unchanged payload hash. The checked-in `MB-IDE-READ` GAS probe could not be rebuilt during the Windows-only turn, though an equivalent temporary probe passed earlier. DOS has not yet reached a verified prompt, and `FORMAT` target enumeration remains unverified.

---

## Next Actions

1. **IDE / DOS:** Rebuild and run `MB-IDE-READ` with a working `gcc-ia16` toolchain and fix any mismatch in the checked-in probe path.
2. **IDE / DOS:** Diagnose DOS startup under QEMU TCG to reach a verified DOS prompt.
3. **IDE / FORMAT:** Measure `FORMAT`'s `INT 1Bh` calls and target-list requirements using cloned media; stop before issuing any formatting command.
4. **BASIC:** Close the remaining 5 corpus differences (including `ed01_var_names_arrays`, `st18_matrix_all_types`, and the MBF/IEEE precision boundary cases). See [basic-compatibility.md](basic-compatibility.md).
