# Memory map — address space and the BIOS work area

The PC-98 first-megabyte address map as the firmware sees it, the
VRAM and ROM windows, and the BIOS work area (the system common
area, 0000:0400–06FF) at field level. Per-model hardware summaries
live in models.md; this document is the cross-model reference, with
generation differences flagged where the sources establish them.

## First megabyte

| Range | Contents | Notes |
|---|---|---|
| 00000h–003FFh | Interrupt vector table | 256 vectors. The firmware-owned vectors after POST are listed in bios/bios-functions.md (INT 18h–1Fh and the stub vectors). |
| 00400h–006FFh | BIOS work area (system common area) | Field table in §2. |
| 00700h–9FFFFh | Main RAM | Conventional memory (up to 640 KiB). The bottom is the DOS/firmware hand-off area; the top is reduced by any resident firmware extensions. |
| A0000h–A3FFFh | Text VRAM | §3. |
| A4000h–A7FFFh | Reserved | No firmware use established in the sources used here — **UNVERIFIED**. |
| A8000h, B0000h, B8000h, E0000h windows | Graphics VRAM planes | §3. Four 32 KiB plane windows in 16-colour planar mode. |
| C0000h–DFFFFh | Expansion ROM window | Option ROMs on the expansion bus; POST scans this range from C0000h upward for ROM signatures. The fork's SASI option ROM, for example, sits at D0000h. |
| E0000h–E7FFFh | Graphics window / paged bank window | The E0000h graphics window (§3); in the fork's firmware packaging this region also hosts the paged BASIC bank (§4). |
| E8000h–FFFFFh | BIOS ROM | On the measured PC-9821-class machine: 96 KiB, main BIOS segment FD80h. The reset vector is at FFFF0h (NP21W resets with CS base F000h). INT 1Eh points inside this ROM (at the floppy parameter table, E800:000Ah). Earlier generations' ROM windows differ — see models.md; the original PC-9801's arrangement is **UNVERIFIED** in the sources used here. |

The font ROM is **not** memory-mapped: character-generator ROM/RAM
is reached through the CG I/O window (ports A1h–AFh, see
io-map.md). The battery-backed CG RAM behind that window also
holds the memory-switch persistent store (§3).

Above the first megabyte: extended memory is reached through the
INT 1Fh AH = 90h block-move service and the EMS board interface
(ports 8E1h–8E9h); neither is firmware-addressable memory in the
real-mode map and they are not detailed here.

## 2. BIOS work area (0000:0400–06FF)

Field names follow NP21W's `bios/biosmem.h`; roles are stated where
a source in hand establishes them (the census measurements, the
DIP/memory-switch work, the NEC Technical Data Book Chapter 10
naming via the census). A field whose role is given as
"name only" has no verified semantics in these sources —
**UNVERIFIED** beyond its name and offset.

| Offset | Size | Name | Role |
|---|---|---|---|
| 0401h | 1 | EXPMMSZ | Memory above 1 MiB in 128 KiB units (genuine-measured: 120 on a 16 MiB machine; spec/bios/boot-sequence.md II-A). |
| 0458h | 1 | — | Device-present flag: bit 1 gates the INT 1Ah low-nibble bank's device functions (census-measured; no NP21W name). |
| 0480h | 1 | SYS_TYPE | System type (name only). |
| 0481h | 1 | BIOS_FLAG3 | BIOS flag (name only). |
| 0482h | 1 | DISK_EQUIPS | Disk equipment flags (name only). |
| 0493h | 1 | F2HD_MODE | 2HD floppy mode (name only). |
| 04B0h | table | DISK_XROM | INT 1Bh device-class registration table: one segment word per device class, far-called at entry offset 18h. Empty in the POST/BASIC state; filled during boot-device setup. |
| 04D0h | 1 | ITF_BOOTREQ (project) | Boot-device request from the ITF boot menu (`itf/spec-itf.md` section 8): 0 auto, 1 FD only, 2 IDE only. Project-defined cell with no genuine name; written by the ITF, consumed by POST before its work-area clear. |
| 04D1h | 1 | ITF_TABSEEN (project) | Boot-menu trigger from the ITF key polls (`itf/spec-itf.md` section 8): cleared by the ITF before its first poll, set on a TAB make code seen during the check. Project-defined cell with no genuine name; deliberately a work-area cell, not a variable in the ROM image (the image runs with DS = 0, so an image variable aliases free RAM -- fork-measured 2026-12-09). |
| 04D8h | 1 | DISK_ROM_REPORT (project) | The report cell POST passes in BX to a disk option ROM's install entry; the IDE ROM writes its report byte D8h there, the SASI ROM D9h (`option-rom/spec-ide-rom.md`, `option-rom/spec-sasi-rom.md`). Project-defined cell with no genuine name; the offset is the same one the reference POST passes. |
| 0500h | 1 | BIOS_FLAG0 | BIOS flag 0. Bit 0 advertises the analog 16-color graphics option and is set by default. Bit 5 (20h) is set by the post-IPL hand-back continuation at E800:0002 (project-measured). |
| 0501h | 1 | BIOS_FLAG1 | BIOS flag 1: bits 2:0 = conventional memory size in 128 KiB units minus 1 (`4` = 640 KiB); bit 5 (`20h`) = 5 MHz-series system clock (`24h` on a 640 KiB machine; Ref-observed in reference ITF and read by FreeDOS(98) kernel relocation). |
| 0502h | 32 | KB_BUF | Keyboard code ring buffer (0502h–0521h). |
| 0522h | 2 | KB_SHIFT_TBL | Keyboard buffer management cell; the census groups 0522h/0524h as the head/count region cleared by INT 18h AH = 03h. |
| 0524h | 2 | KB_BUF_HEAD | Keyboard buffer head pointer. |
| 0526h | 2 | KB_BUF_TAIL | Keyboard buffer tail pointer. |
| 0528h | 1 | KB_COUNT | Keyboard buffer count. |
| 0529h | 1 | KB_RETRY | Keyboard retry count (name only). |
| 052Ah | block | KB_KY_STS | Key-group state table: INT 18h AH = 04h reads the state byte for a group from this table. |
| 053Ah | 1 | SHIFT_STS | Shift-key state (the source of INT 18h AH = 02h). |
| 053Bh | 1 | CRT_RASTER | CRT raster count: the cell the text module keeps its lines-per-cell value in, in this implementation (spec/bios/minimal-boot.md section 11). |
| 053Ch | 1 | CRT_STS_FLAG | CRT_MODE: bit 3 is the KCG access mode, set/cleared by INT 18h AH = 1Bh together with the KCG mode port. |
| 053Dh | 1 | CRT_CNT | CRT counter (name only). |
| 0548h | 2 | CRT_W_VRAMADR | CRT work: text VRAM address (name only). |
| 054Ah | 2 | CRT_W_RASTER | CRT work: raster (name only). |
| 054Ch | 1 | PRXCRT | CRT extension state (NP21W-measured, 2026-12-04): bit 7 = graphics display started (INT 18h AH=40h/41h); bit 6 = 24 kHz CRT timing class; POST sets bit 2 on the default analog-capable machine; bit 0 gates INT 18h AH=4Ah. |
| 054Dh | 1 | PRXDUPD | Extension state (NP21W-measured, 2026-12-04): bits 1:0 = the last drawing operation (INT 18h AH=45h-49h); bit 2 = 400-line GDC clock timing, toggled by the AH=42h ALL transition rule; bit 3 = flash drawing mode (AH=4Ah); bit 7 = 256-colour mode engaged (AH=4Dh). |
| 054Eh | 2 | PRXGLS / PRXGCPTN | Graphics pattern work: INT 18h AH=47h/48h store the 2 pattern bytes here, AH=49h stores its 8 pattern bytes at 054Eh-0555h (NP21W-measured, 2026-12-04). |
| 0556h | 4 | RS_CH0_OFST / RS_CH0_SEG | RS-232C channel-0 far pointer. Non-null records the open channel and gates INT 19h AH = 02h–06h. |
| 055Bh | 1 | RS_S_FLAG | RS-232C flag (name only). |
| 055Ch | 2 | DISK_EQUIP | Disk equipment word: low-byte floppy-unit map is Ref-observed; the high byte (055Dh) is the dense fixed-disk unit bitmap - bit n set exactly when BIOS fixed-disk unit n (drive 80h + n) is present, assigned densely from unit 0 by the provider that owns INT 1Bh classes 0/8; a non-owning provider publishes nothing there (project contract, resolved 2026-12-10; `bios/spec-1b-sasi.md`). NP21W's IDE HLE uses high-byte bits 8-11 for four fixed-disk units, the same dense reading. Genuine fixed-disk bit meanings remain UNVERIFIED. |
| 055Eh | 1 | DISK_INTL | Disk interrupt level, low (name only). |
| 055Fh | 1 | DISK_INTH | Disk interrupt level, high (name only). |
| 0564h | block | DISK_RESULT | INT 1Bh result block. |
| 0584h | 1 | DISK_BOOT | Boot device code (read by IPL code as BOOT_DEVICE; project-measured). |
| 0586h | 2 | FD_STK_TOP (project) | Offset in SS of the INT 1Bh FD caller's frame top (its SP at the interrupt), published by the FD class on transfer calls and zero outside them (POST IPL). When a transfer's DMA target covers the live stack span under it, the FD path stages the sector through the bounce buffer and writes the caller's frame back after the data phase (spec-1b-fdd.md, Transfers). Project-defined cell in the work-area slack; no genuine name. |
| 058Ah | 2 | CA_TIM_CNT | Timer-count cell: INT 1Ch AH = 02h stores the count CX here. |
| 0597h | 1 | CRT_BIOS | Bit 7 selects the INT 18h banked extension regime (measured 84h under DOS on the 9821 class). |
| 0594h | 2 | — | Extended-memory size above the 16 MiB line, in MiB: (MiB above 1 MiB) − 15 when the extended size reaches 15 MiB, else 0. Genuine-measured 2026-12-09 (the NEC set on the qemu-pc98 fork): 16 on a 32 MiB machine, 0 at 16 MiB — agreeing with the NP21W simulated-BIOS model's reading. Published by the ITF phase; see `itf/spec-itf.md` section 4. |
| 05AEh | 1 | F144_SUP | 1.44 MB floppy support flag (name only). |
| 05B3h | 1 | — | Device-present flag: bit 7 gates the INT 1Ah low-nibble bank's device functions (census-measured; no NP21W name). |
| 05C1h | 1 | RS_D_FLAG | RS-232C flag (name only). |
| 05C6h | 4 | KB_CODE_OFF / KB_CODE_SEG | Keyboard code table far pointer (name only). |
| 05CAh | 1 | F2DD_MODE | 2DD floppy mode (name only). |
| 05D0h | 16 | LIO_STATE (project) | Graph-LIO session state (lio.c): foreground/background palette, border code, palette mode, GSCREEN mode/switch/active/display, viewport rectangle; GINIT defaults, published by POST (`spec/basic/graphics-lio.md`). Project-defined cells; genuine layout UNVERIFIED. |
| 05E0h | 1 | INS_MODE (project) | Clean-room BASIC editor insert-mode flag for the Back Console INS lamp: 0 = overwrite, 1 = insert. Written by `core.c` while the editor reads a line; not the genuine N88-BASIC `0060:0505h` SRV-type cell. |
| 05CCh | 4 | F2DD_POINTER | 2DD parameter table far pointer (name only). |
| 05E6h | 6 | IDE_GEOM_CACHE1 (project) | The IDE ROM's published primary-slave (unit 1) geometry: cylinders at 05E6h, heads at 05E8h, sectors at 05EAh, refreshed by the ROM's initialise and INITIALIZE from IDENTIFY (zeros when no disk answers) (`option-rom/spec-ide-rom.md`). Project-defined cells; genuine publication UNVERIFIED. |
| 05F0h | 6 | IDE_GEOM_CACHE (project) | The IDE ROM's published primary-master geometry: cylinders at 05F0h, heads at 05F2h, sectors at 05F4h, refreshed by the ROM's initialise and INITIALIZE from IDENTIFY (zeros when no disk answers) (`option-rom/spec-ide-rom.md`). Project-defined cells; genuine publication UNVERIFIED. |
| 05F8h | 4 | F2HD_POINTER | 2HD parameter table far pointer (name only). Cf. INT 1Eh, which points at the ROM-resident floppy parameter table. |
| 05FCh | 2 | INT1F_DEPTH (project) | Nesting depth of the INT 1Fh AH=90h service (0, 1 or 2): the entry trampoline claims a private-stack level by incrementing this cell and releases it by decrementing. Project-defined cell in the work-area slack; no genuine name. |
| 0600h–06FFh | 256 | DOS kernel (`IO.SYS`) | **DO NOT USE after POST.** On PC-98 DOS, the resident kernel is loaded starting at `0060:0000` (`0600h`). Previously (until 2026-12-14) the INT 1Fh private stack and GDTR slot sat here, which clobbered `0060:00B6` when a 386+ memory manager called `INT 1Fh AH=90h`. Moved to `A1C00h`–`A1FFFh`, the shared BIOS stack in the TVRAM scratch tail used by FD/IDE/SASI (`SS:SP = 0A1C0:0400h`) and INT 1Fh: GDTR slot `A1C00h`–`A1C05h`, level-1 stack `A1E00h`–`A1EFFh` (floor `A1EA0h`), level-0 stack `A1F00h`–`A1FFFh` (floor `A1FA0h`). The freed `A1800h`–`A1BFFh` area holds only the IDE PRD scratch at `A1800h`–`A183Fh`. |

One census-recorded cell sits outside this range: the genuine
INT 1Ch AH = 02h stores its callback address at offsets 001Ch/001Eh
(as recorded in the census; those offsets lie in the vector-table
page, and the recording is reproduced here as measured).

## 3. VRAM windows

**Text VRAM (A0000h–A3FFFh).** One word per character cell:
the character code word at A0000h + 2n and the attribute word at
A2000h + 2n (the layout NP21W's text renderer reads). The
memory-switch published copy lives at the top of this window:
MSW1–MSW8 at physical A3FE2h + 4n (n = 0..7), with the
interleaved attribute-side cells holding E1h. The persistent
store is battery-backed CG RAM behind the CG port window; its
validity marker is the byte 5Ah at CG code 5610h, line 20h.
Writes to the published copy are gated by the memory-switch
write-enable flip-flop in GDC mode register 1 (see io-map.md,
port 68h).

**Graphics VRAM.** In 16-colour planar mode the planes are
windowed at A8000h, B0000h, B8000h and E0000h (32 KiB each; the
layout the fork's renderer and project measurements use). The
E0000h window is shared: it is one planar window in 16-colour
mode and the packed-pixel (EGC / PEGC) framebuffer window in the
256-colour modes. PEGC is a PC-9821-generation facility, entered
through INT 18h AH = 4Dh; it has no I/O ports of its own. The
window layout in this paragraph is the settled (VM-generation
onward) organisation; the original PC-9801's graphics VRAM is
96 KB in three planes, organised by display mode (see
models.md §1), and its CPU-side window layout is not
established by the sources used here — **UNVERIFIED**.

## 4. ROM windows and bank layout per generation

- **PC-9821 class (measured):** the genuine BIOS occupies
  E8000h–FFFFFh as one 96 KiB ROM whose main body executes from
  segment FD80h. Banked modules (the INT 18h LIO graphics module,
  the INT 1Ah low-nibble bank, the INT 1Fh delegates, the
  Plug-and-Play entry) are reached by far calls from the main
  body; the INT 19h and INT 1Bh services live in the main body
  and the registered class drivers respectively.
- **Earlier generations:** the ROM window layout differs per
  generation (see models.md). The sources used here do not
  establish the original PC-9801's ROM arrangement — **UNVERIFIED**.
- **Fork firmware packaging (implementation note):** the fork
  loads its firmware as eight 32 KiB banks (`pc98bank0.bin` …
  `pc98bank7.bin`, or the split files `pc98pci.bin`,
  `pc98basic.bin`, `pc98ide.bin` (8 KiB), `pc98itf.bin`,
  `pc98bios.bin` (96 KiB)): bank 0 PCI, bank 1 APIC (not mapped),
  bank 2 BASIC, bank 3 IDE, bank 4 ITF, bank 5 the BIOS entry,
  bank 6 the BASIC helpers and private resident-library extension, and bank 7
  the BIOS reset-vector bank. Banks 5–7 are shipped together as
  `pc98bios.bin`; the extension is an in-tree packaging detail,
  not a claim about a production ROM layout. The ITF and BIOS
  images are mandatory. At
  reset the ITF pages bank 7 into the F8000h window and enters
  the main BIOS at FD80:0002.

### Model-family comparison

The following separates the CPU-visible address map from the
physical ROM organization. Capacity figures are reported by model
specifications; bank details come from published ROM-layout
research and are not interchangeable with the fork's packaging.

| Model family | CPU-visible ROM region / reported capacity | Physical ROM organization and notable differences | Evidence status |
|---|---|---|---|
| PC-9801 original (1982) | Later PC-98 reference maps show the common 96 KiB region at E8000h–FFFFFh. Some historical research says the original could additionally populate E0000h–E7FFFh. | Board-level ROM arrangement and whether that extra 32 KiB was standard on any original configuration remain unclear. | The common later map is supported by the museum survey; the original-specific extra window is secondary research and **UNVERIFIED** for a concrete model/configuration. |
| E / F / M | Later reference maps report the common BIOS + N88-BASIC(86) 96 KiB at E8000h–FFFFFh. | Exact chip count, ITF presence, and paging arrangement by each E/F/M model were not established in sources reviewed. | Capacity is a family-level generalization; per-model physical layout **UNVERIFIED**. |
| VF / VM / UV | 96 KiB BIOS + BASIC reported; NP21W's model loads BIOS at E8000h–FFFFFh and a separate 32 KiB ITF image into the top banked region. | This is the first family represented in NP21W's machine model. The exact real-model transition to ITF and physical chip layout are not established by that emulator model. | Capacity supported by product specs; split-file layout is an emulator contract, not proof of the original ROM chips. |
| VX / UX / RX | 96 KiB BIOS + N88-BASIC(86) reported for UX and the VX reference map. | VX/UX-era ROMs are described as four 27C256 devices with one ITF bank in secondary ROM research. Details may vary by suffix/model. | Capacity supported by NEC product data; chip organization is secondary-source research. |
| RA / RS / RL and DX–FA (with RX called out as an exception in the source) | 96 KiB BIOS + BASIC remains the reported CPU-visible total. | Secondary ROM-layout research describes two 27C010 devices, eight selectable 32 KiB banks via port 043Fh, with ITF and BIOS/BASIC in the bank set; SASI and sound BIOS data occupy portions of banks on applicable models. DX has a reported sound-ROM duplication; do not generalize that detail to every model. | Independent ROM-layout analysis; exact per-model contents need dump-level confirmation. |
| PC-9821 first generation | 96 KiB BIOS ROM measured at E8000h–FFFFFh in this project. | Main-body and banked firmware modules coexist within the project's measured unified ROM picture; this is distinct from the fork's eight-bank packaging. | Project-measured for the target class. |

The broad historical address map is consistent with a 96 KiB
BIOS/BASIC region at E8000h–FFFFFh. The museum survey also depicts
the base 640 KiB RAM, text/graphics VRAM, and this ROM region as a
general PC-9801 map, not as a guarantee that every early model has
identical hardware. The 1993 NEC Technical Data Book separately
documents model-dependent VRAM and RAM configurations; its OCR does
not provide a clean per-model ROM-chip table. Therefore software
must rely on CPU-visible documented windows and measured service
contracts, not infer chip topology from the 96 KiB capacity alone.

## Sources

- NP21W source: `bios/biosmem.h` (work-area field names and
  offsets; MSW addresses), `vram/maketext.c` (text VRAM layout),
  `pccore.c` (reset CS base).
- BIOS-call census phase 3 (project note): work-area cells
  04B0h, 0458h, 0556h, 0597h, 05B3h and the INT 1Ch recording.
- Memory-switch specification (project note): MSW published copy,
  CG store and marker, write gate.
- NEC PC-9800 Technical Data Book HARDWARE 1993, Chapter 10:
  system-common-area naming (via the census).
- qemu-pc98 fork: `hw/i386/pc98-mem.c` (bank packaging),
  `hw/display/pc98-vga.c` (E0000h window roles),
  `roms/pc98bios/bios.S` (bank occupancy, ITF entry).
- National Museum of Nature and Science, “Systematization Survey of
  Personal Computer Technology,” fig. 4.5, basic PC-9801 memory map:
  <https://sts.kahaku.go.jp/albums/abm.php?d=6689&f=abm00010796.pdf&n=086.pdf#page=37>.
- NEC, *PC-9800 Technical Data Book HARDWARE* (1993), chapter 4
  (memory maps; OCR copy):
  <https://vtda.org/docs/computing/NEC/PC-9800TechnicalDataBookHARDWARE%2BOCR_1993.pdf#page=54>.
- NEC PC-9801UX official product specification (96 KiB BIOS +
  N88-BASIC(86)): <https://www.kohgakusha.co.jp/qa/qapreview.cgi?id=3070>.
- Secondary ROM-layout research for early ROM windows and the
  VX/RA-era chip/bank arrangements (claims retained as secondary
  evidence, not implementation facts):
  <https://www7b.biglobe.ne.jp/~marimo9821/knowhow/rommap.html>.
