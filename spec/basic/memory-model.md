# Memory model and 640 KB expansion

This sheet specifies the conventional-RAM memory layout and area
partitioning for the clean-room N88-BASIC(86) interpreter, targeting full
utilization of 640 KB conventional memory within the 16-bit `gcc-ia16`
segmented build (`DS=SS=0060h`, `__far` pointers without native `huge`
arithmetic).

## 1. Conventional RAM map

Conventional RAM size is determined at cold start from `SYS8(0x0501) & 7`:

$$\text{buffer\_end\_seg} = \text{0x2000} \times (1 + (\text{switches} \mathbin{\&} 7))$$

For a 640 KB machine (`switches & 7 == 4`), `buffer_end_seg` is `A000h`.

The following conventional-RAM regions are reserved:

- `0000h:0000`–`0060h:FFFF`: IVT, BIOS work areas, and BASIC `DS=SS`
  segment (`0060h`) containing C `.rodata`/`.data`/`.bss`, the paint
  workspace, and the runtime stack (`06A8h`–`06ACh`).
- `1000h:0000`–`15FFh:FFFF` (optional): Resident/disk system area when
  `SYS8(0x0500) & 0x40` is set, shifting `prog_seg` from `1000h` to `1600h`.
- `9000h:0000`–`9FFFh:FFFF` (when `buffer_end_seg > 9000h`): RAM copy of
  the BASIC ROM bank copied by `entry_boot.S`.

Accordingly, the usable conventional-RAM ceiling segment for BASIC
storage is:

$$\text{ram\_end\_seg} = \min(\text{buffer\_end\_seg}, \text{9000h})$$

On a 640 KB machine, `ram_end_seg = 9000h` (576 KB physical ceiling),
yielding 512 KB of usable RAM from `1000h` (or 488 KB from `1600h`).

> **Note (`basic_harness` CPU test environment):** `mdl_harness.c` and
> `unicorn-harness/basic/harness.py` reserve stub buffers at `3000h`–`5FFFh`
> unless relocated. In the packaged ROM (`basic.bin` / `pc98bank6.bin`),
> `1000h`–`8FFFh` is contiguous free RAM.

## 2. Partitioned areas (N88-BASIC(86) model)

Consistent with [`statements/clear.md`](statements/clear.md) and
[`functions/fre.md`](functions/fre.md), conventional RAM is partitioned
into three independent areas rather than a single flat 640 KB text space:

1. **Program area (`FRE(1)`) — up to 64 KB**
   - Starts at `g_prog_seg:0000` (`1000h` or `1600h`).
   - Occupies at most one 64 KB segment (`<= FFF0h` bytes, minus reserve;
     published in `0060:1582` and `0060:1580`).
   - `prog_cap()` uses the full published byte capacity (up to `F7F0h`),
     without an artificial `0xE000 -> 0x2000` fallback cap.
   - `FRE(1)` returns `prog_cap() - prog_used()` (unused bytes in the
     program area).

2. **Variables and string area (`FRE(0)`) — up to 62–64 KB**
   - Placed in a dedicated segment (separate from `0060h` `DS=SS` and
     `g_prog_seg`), so scalar variables, string variables, the string
     pool, and the string-array pool do not consume `0060h` C static RAM.
   - `FRE(0)` returns the unused bytes in the variable/string area.
   - `FRE(2)` returns `FRE(0) + FRE(1)`.

3. **Array data area (`FRE(3)`) — remaining RAM up to `ram_end_seg`**
   - Allocated dynamically in 16-byte paragraphs from `array_heap_base_seg`
     up to `ram_end_seg` (`9000h` on a 640 KB machine, yielding several
     hundred KB).
   - Each `DIM` or implicit array allocates
     $\lceil \text{count} \times \text{elem\_size} / 16 \rceil$ paragraphs.
   - Element addressing uses 20-bit linear offset normalization so a single
     array may exceed 64 KB:
     - `seg = base_seg + (uint16_t)(byte_offset >> 4)`
     - `off = (uint16_t)(byte_offset & 0x0Fu)`
   - If an allocation would exceed `ram_end_seg`, `DIM` / implicit array
     creation raises `Out of memory` (`?OM`).
   - `ERASE` frees the array's allocation (at minimum reclaiming tail
     allocations when the most recently allocated array is erased).
   - `FRE(3)` returns the unused bytes in the array data area as a
     non-negative integer/numeric value (which may exceed 65,535 on 512 KB
     and 640 KB machines).

## 3. `FRE` and `CLEAR` interactions

- `FRE(0)` returns unused bytes in the variable/string area.
- `FRE(1)` returns unused bytes in the program area.
- `FRE(2)` returns `FRE(0) + FRE(1)`.
- `FRE(3)` returns unused bytes in the array data area (in bytes,
  `>= 65536` on a 640 KB machine before large allocations).
- `FRE(n)` for `n < 0` or `n > 3` raises `Illegal function call`.
- `CLEAR` resets all scalar and string variables, clears all arrays and
  restores `array_heap_cur_seg = array_heap_base_seg`, resets `DEF FN`,
  `DEF SEG`, `DEFINT`-family type defaults, and `RND` state.

## 4. Compatibility with `gcc-ia16`

- `DS=SS=0060h` remains unchanged; `0060h` holds only fixed-size
  interpreter metadata and the runtime stack.
- Large areas live in far segments accessed via `__far` pointers.
- Cross-64 KB array indexing computes `uint32_t` byte offsets and
  normalizes `(seg, off)` with `off < 16` before dereferencing, avoiding
  16-bit `__far` pointer wrap-around.
- Cassette `LOAD` staging (`CMT_STAGE_SEG`) must not overlap active
  program, variable/string, or allocated array segments (e.g., staging at
  the top of free RAM below `ram_end_seg`).

## 5. Verification

Tests covering this specification live in:
- `bios/basic/tests/cases/functions/fre.toml` — `FRE(0)`, `FRE(1)`,
  `FRE(2)`, `FRE(3)` behavior, large array allocation (`> 64 KB`),
  `ERASE` / `CLEAR` reclamation, and `Out of memory` boundary.
- `bios/basic/tests/cases/dim.toml` — large `DIM` exceeding the old
  2,816-cell / 64 KB limit.
