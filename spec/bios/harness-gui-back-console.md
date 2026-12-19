# SPEC: Unicorn Harness GUI Back Console & Interactive Debugger

Updated: 2026-12-13
Tracking issue: [#43](https://github.com/saitamanistan/pc98-clean-bios/issues/43)
Companion specs: [`harness-fm-sound.md`](harness-fm-sound.md) ([#41](https://github.com/saitamanistan/pc98-clean-bios/issues/41)), [`harness-video-capture.md`](harness-video-capture.md) ([#42](https://github.com/saitamanistan/pc98-clean-bios/issues/42))

Status: **test-system specification** (specification & UI mockup; implementation pending).

## Scope & Constraints

- **All emulation stays in C (`unicorn-harness/core/libunicorn_pc98.so`):** The GUI runs as a separate frontend (e.g. C/C++ + Dear ImGui/SDL2 with Docking, or Python + PySide6 `QDockWidget`) calling lightweight inspection, control, and debug C APIs.
- **Zero headless overhead:** Heatmap, breakpoint, and activity-counter hooks are opt-in (`debug_enabled` / `heatmap_enabled`) so headless `make test` runs suffer no performance regression.
- **Dockable, Tabifiable & Draggable Panels:** All inspection/debugger panes (`Live View`, `Special Keys`, `Memory Map`, `Disassembly`, `HEX Dump`, `File View / Edit`, `Serial Dump`, `Disk Explorer`, and `FM FFT`) can be dragged, re-docked, **tabified (merged into arbitrary tab groups by dropping onto another pane)**, **split vertically or horizontally (e.g. splitting the right-half dock area vertically or stacking top/bottom while keeping tab groups in each split)**, floated as separate/PiP windows, resized, and saved/restored as user layouts.

## 1. Main Screen, Machine Controls & PC-98 Special Keys

- **Live View (`640×400`) with Display Layer Tabs:**
  - Tabs directly above the screen switch the live view mode without moving the screen pane:
    - **`Composite (Default)`:** Standard TVRAM + GVRAM + palette composited output via `pc98_render_frame_rgb24(m, ..., include_tvram=true)`.
    - **`TVRAM`:** Text VRAM layer (`0xA0000–0xA3FFF`, 80×25 characters & attributes) only.
    - **`GVRAM`:** Graphics VRAM layer (`A8000h/B0000h/B8000h/E0000h`, `disp_bank` 0/1) only (`include_tvram=false`).
- **Machine Controls:** `BOOT`, `RESET`, `STOP / PAUSE`, `RESUME`.
- **Single-Step Execution:**
  - **Step Into (`STEP IN`):** Execute exactly 1 instruction (`uc_emu_start(..., count=1)`).
  - **Step Over (`OVER`):** For `CALL`, `INT`, or `REP` instructions, place a temporary execution breakpoint at the next sequential instruction and run; otherwise behaves as Step Into.
  - **Step Out (`OUT`):** Place a temporary execution breakpoint at the return address on the stack (`RET` / `IRET` target) and run.
- **Media Swap:** Insert, eject, and hot-swap floppy (`.img` / `.fdi` / `.d88` / `.nfd`) and HDD (`.hdi` / `.nhd`) images at runtime.
- **PC-98 Special Keys:** Clickable buttons & keyboard shortcuts injecting PC-98 scan codes:
  `STOP`, `COPY`, `VF1`–`VF5`, `F1`–`F10`, `HELP`, `XFER`, `NFER`, `KANA`, `CAPS`, `GRPH`, `ROLL UP`, `ROLL DOWN`, `HOME CLR`, `INS`, `DEL`.

The SHIFT, GRPH, KANA, CAPS and CTRL buttons latch on click and release on the next click, allowing combinations with other special keys. Active buttons are highlighted; BIOS shift-state bits also highlight physically held modifiers. CAPS is scan code 71h and GRPH is 73h. Host CTRL and SHIFT map to their PC-98 counterparts; host ALT maps to XFER (35h), with make and break sent on press and release.

- **Bus Mouse Input (`Pc98Screen`):** Moving or clicking the host pointer over the main screen (`Pc98Screen`) forwards relative `(dx, dy)` pixel deltas and button state (`bit 0 = left`, `bit 1 = right`, `bit 2 = middle`) to `pc98_mouseif_move(m, dx, dy, buttons)`. Leaving the screen resets the previous pointer position so re-entry does not inject a jump.
- **4:3 CRT Aspect Ratio (`View -> 4:3 CRT Aspect Ratio`):** Toggles display scaling between square-pixel `640×400` (16:10, default) and `640×480` (4:3 CRT proportions, scaled to fit the screen widget if smaller).

Text rendering follows the text GDC PRAM display areas (ports 62h/60h, commands 70h–7Fh). Each area selects a text-VRAM start address and raster-line length; areas are displayed in slot order. The current renderer supports 80 and 40 columns with 16 raster lines per text row, and resolves user-defined gaiji rows `76h`–`77h` (`lo == 56h`/`57h`) from the CG gaiji RAM written via ports `A1h`/`A3h`/`A5h`/`A9h`. When no area is configured, it uses the existing linear 80x25 fallback. In 40-column mode (`68h` command `05h`), the renderer uses every other text VRAM cell and doubles each glyph pixel horizontally. With mode register 1 ATRSEL set (`68h` command `01h`) and text attribute bit 4 (`10h`) set, an ANK cell is rendered as a simple-graphic pattern instead of a font glyph: the low character-code byte supplies a 2-column x 4-row pattern (bits 0-3 left column top-to-bottom, bits 4-7 right column top-to-bottom), each dot expanded to 4x4 pixels within the 8x16 cell (8x4 in 40-column mode), using the attribute foreground colour and the normal visibility/reverse rules. Other text modes and non-row-aligned area lengths remain unverified.

## 2. Access Lamps (Activity Counters)

The C core maintains monotonic activity counters polled by the GUI each frame (with visual decay):
- **Storage:** `FDD1`, `FDD2`, `IDE/HDD`, `CMT`
- **Serial (RS-232C / COM1):** `TX` and `RX`
- **Audio:** `FM OPN/OPNA` (port `0x188`–`0x18E` register writes & `IRQ12`). The audio output pump (`OpnaAudioOutput.pump`) pre-fills `QAudioSink` with `bufferSize() // 2` bytes (4-byte frame-aligned) on stream start and reads `pc98_read_opna_pcm` directly under OPNA's internal mutex without waiting on the CPU/frame execution lock, preventing buffer underruns while the emulator runs. The `FM / OPNA` dock displays FM 1–6, SSG A–C, Rhythm (`BD`, `SD`, `TOP`, `HH`, `TOM`, `RIM` per-voice boxes whose color scales with channel level `18h`–`1Dh` and Total Level `11h` when triggered via Bank 0 `10h`), and ADPCM-B playback state (Bank 1 registers `00h`–`0Bh`: Play/Repeat/Stop, L/R pan, Delta-N, Level); the `Volume` slider spans `0%–600%` (default `400%`, direct `percent / 100.0` PCM gain) and `FM`/`SSG` mix sliders span `0%–150%` (default `100%`).
- **Input:** `KBD` (scan code / `IRQ1`)

## 3. Live Memory Map (Write Heatmap)

- Tracks memory Read / Write / Execute activity across `1 MiB` (`0x00000`–`0xFFFFF`, including `VRAM` `A0000h–E7FFFh` and `ROM` `E8000h–FFFFFh`) and extended RAM in fixed-size blocks (e.g., `4 KiB` or `1 KiB` cells).
- Each cell changes color on write/read/exec and decays over frames in the GUI.

## 4. Debugger & Breakpoints

- **CPU Registers & Disassembly (`CS:IP`):**
  - Displays `AX..DX`, `SI`, `DI`, `BP`, `SP`, `CS..SS`, `IP`, `FLAGS`, and live 16-bit x86 disassembly around `CS:IP`.
  - Disassembly gutter supports click-to-toggle red breakpoint dots (`●`).
- **Execution Breakpoints:**
  - Implemented via address-scoped `UC_HOOK_CODE` (`[addr, addr]`) for minimal overhead when not hit.
- **Memory Watchpoints:**
  - Implemented via `UC_HOOK_MEM_READ` / `UC_HOOK_MEM_WRITE` on a specified physical address range.
- **I/O Port Breakpoints:**
  - Checked inside the existing `UC_HOOK_INSN` (`IN` / `OUT`) dispatch handler in `unicorn-harness/core/` (no extra per-instruction hook needed).
  - Supports **port / port range** (e.g., `0x90`/`0x92` FDC, `0x188` FM OPNA, `0x30` RS-232C), **direction** (`IN`, `OUT`, or `RW`), and **optional value + mask filter**.
  - On match, stops emulation via `uc_emu_stop()` with `CS:IP`, `DX` (port), and `AL`/`AX` (value) preserved for immediate single-step inspection.

## 5. Tabbed HEX Dump / File View & Edit / Serial Dump + Disk Explorer

- **Middle-Right Tabbed Pane:**
  - **Tab 1 — `HEX Dump`:** Live memory (or disk sector/file) hex + ASCII viewer with `seg:off` / physical address jump.
  - **Tab 2 — `File View / Edit`:** Monospaced text/binary viewer and in-place editor (`Save` / `Revert`) for files selected in Disk Explorer (e.g., `AUTOEXEC.BAT`, `CONFIG.SYS`) on FAT12/FAT16 images. **Disk write (`Save`) is enabled only while emulation is paused/stopped** to avoid FAT cache corruption.
  - **Tab 3 — `Serial Dump` (`COM1`):** Real-time RS-232C (8251A port `0x30`/`0x32`) TX/RX communication log in color-coded **HEX + ASCII** with virtual timestamps/cycles, baud/line status, `Clear` / `Export (.log/.bin)`, and optional manual RX byte injection.
  - **Tab 4 / Dockable — `FM FFT` (OPN/OPNA Spectrum):** Real-time FM audio spectrum / channel activity view; defaults to a dockable panel/tab (never obscuring `640×400` Live View) and can be dragged out into a floating PiP overlay window or resized freely.
- **Disk Explorer:**
  - Inspects attached `FDD1`/`FDD2`/`HDD` images: MBR/partitions, FAT12/FAT16 directory tree, file size, start sector/cluster metadata, raw CHS/LBA sector viewer, and double-click to open in `File View / Edit`.

## 6. Proposed C Core API Surface (`unicorn-harness/core/pc98_core.h`)

- Execution & Stepping:
  - `pc98_pause(m)`, `pc98_resume(m)`, `pc98_reset(m)`
  - `pc98_step_into(m)`, `pc98_step_over(m)`, `pc98_step_out(m)`
- Breakpoints & Watchpoints:
  - `pc98_bp_add(m, phys_addr)`, `pc98_bp_remove(m, phys_addr)`
  - `pc98_watch_add(m, start_addr, end_addr, flags)`
  - `pc98_io_bp_add(m, port_start, port_end, dir_mask, value, value_mask)`
  - `pc98_io_bp_remove(m, bp_id)`
  - `pc98_last_stop_reason(m, out_info)`
- Inspection & Control:
  - `pc98_get_regs(m, out_regs)`
  - `pc98_get_access_counters(m, out_counters)`
  - `pc98_read_heatmap(m, out_cells, max_cells)`
  - `pc98_serial_dump_read(m, out_events, max_events)`
  - `pc98_serial_inject_rx(m, bytes, len)`
  - `pc98_swap_media(m, drive_id, path_or_null)`
  - `pc98_inject_key(m, scancode, is_break)`

Graphic GDC PRAM defines four sequential display partitions. Each nonempty partition starts at its own word address. PITCH controls the stride (words at 2.5 MHz and bytes at 5 MHz). START (`6Bh`) and STOP (`0Ch`) affect the composite layer, while the GVRAM inspection layer remains readable. `0Dh` selects the GDC VSYNC role.
