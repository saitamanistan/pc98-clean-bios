# I/O port map — peripherals and firmware-relevant ports

The PC-98 I/O space as the firmware uses it: which peripherals
exist per generation, and the port assignments for the interrupt,
DMA and timer controllers, keyboard, display, storage interfaces,
serial/parallel, sound, and the DIP/memory-switch hardware.

Conventions: addresses are hexadecimal; R/W is from the CPU's
point of view. Assignments follow the NP21W source model
(`io/`, `cbus/`), cross-checked against the fork's device
implementations and the project measurements cited inline.
Anything not tied to those sources is marked **UNVERIFIED**.

## 1. Peripheral configuration per generation

The core chipset (master PIC, PIT, DMA, keyboard controller,
dual GDC, FDC, printer interface, 8251 serial) is on-board in
every generation and is what the firmware drives during POST.
The differences that matter to firmware:

| Subsystem | 9801 (original) | E/F/M | VM/VF | VX/RX/RA | 9821 |
|---|---|---|---|---|---|
| Slave PIC (IRQ 8–15) | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | Fitted (measured configuration) |
| Floppy controller | On-board (1D/2D era) | On-board | On-board (2HD) | On-board (2HD) | On-board (2HD; 1.44 MB support flag in the work area) |
| Graphics accelerator | — | — | — | EGC | EGC + PEGC (256-colour) |
| Sound | Optional board | Optional board | Optional board | Optional board (26K/86 class) | Optional board; integrated sound on later models |
| SASI | Expansion-bus board | Expansion-bus board | Expansion-bus board | Expansion-bus board | Expansion-bus board |
| SCSI | Expansion-bus board | Expansion-bus board | Expansion-bus board | Expansion-bus board | Expansion-bus board |
| IDE | — | — | — | — | On-board interface |
| Serial | 8251 block (30h) | 8251 block | 8251 block | 8251 block | 8251 block + FIFO block (130h) |
| Printer | 40h block | 40h block | 40h block | 40h block | 40h block + 140h block |
| DIP switches | Fitted | Fitted | Fitted | Fitted | Fitted |
| Memory switches | — | — | — | — | Fitted (battery-backed; §4) |

Per-model detail belongs to models.md; cells above state only
what the sources used here establish.

## 2. Core chipset

| Port | R/W | Function |
|---|---|---|
| 00h | R/W | PIC 1 (master, 8259-class) command |
| 02h | R/W | PIC 1 data / mask |
| 08h | R/W | PIC 2 (slave) command — where fitted |
| 0Ah | R/W | PIC 2 data / mask — where fitted |
| 01h–1Fh (odd) | R/W | DMA controller (8237-class): channel address/count registers, command/status, mask and mode registers |
| 21h–2Fh (odd) | W | DMA page registers |
| E05h, E07h, E09h, E0Bh | W | DMA extended page registers (later models, NP21W model) |
| 20h | W | Calendar clock (µPD4990-class) command |
| 22h | R/W | Calendar clock mode register (bit 5 = uPD4993A extended-format select; fork device resets it to FFh — bios-functions.md, INT 1Ch mode contract) |
| 128h | R/W | Calendar clock, second decode |
| 30h | R/W | RS-232C (8251-class) data |
| 32h | R/W | RS-232C command / status |
| 31h | R | System port: DIP switch SW2 readback |
| 33h | R | System port: SW1 bit 0 (inverted, at bit 3), RS-232C status bits, calendar data bit |
| 35h | W | System port C, direct write (miscellaneous control, incl. the RS-232C send gate) |
| 37h | W | System port C, bit-addressed set/reset. Bit 3 gates the beeper; the INT 18h buzzer functions (AH = 17h/18h) write fixed values here |
| 50h, 52h | W | NMI control |
| 5Ch–5Eh | R | Interval timer (ARTIC): status/data (NP21W model) |
| 5Fh | W | Interval timer control |
| F0h–FEh (even) | R/W | CPU/system control block (reset and shutdown control, CPU mode registers) |

The beeper's tone source is PIT channel 2 (75h), gated through
system-port bit 3 above.

PIC command ports (`00h` master, `08h` slave) follow the 8259A OCW3
read-register contract: writing `0Ah` (`RR=1, RIS=0`) selects the
Interrupt Request Register (IRR, default after reset or ICW1) and
writing `0Bh` (`RR=1, RIS=1`) selects the In-Service Register (ISR)
for subsequent reads of `00h` / `08h`. Master IRR bit 7 reflects
whether any unmasked slave IRQ is pending, and master ISR bit 7
reflects whether any slave IRQ is in service; slave EOI (`08h`
`20h`) clears slave in-service bits so chained slave ISRs polling
`00h`/`08h` see `00h` and issue the master EOI (`00h` `20h`).

## 3. Keyboard, printer, display

| Port | R/W | Function |
|---|---|---|
| 41h | R | Keyboard data |
| 43h | R/W | Keyboard status / command |
| 40h, 42h, 44h, 46h | R/W | Printer interface (data, status, control) |
| 140h–14Eh | R/W | Printer interface, later-generation block (9821) |
| 60h | R/W | Text GDC (µPD7220) parameter (write) / status (read: the µPD7220 status register — bit 7 = light-pen detect, bit 6 = horizontal blank, bit 5 = VSYNC, bit 4 = DMA execute, bit 3 = drawing, bit 2 = FIFO empty, bit 1 = FIFO full, bit 0 = data ready; see the GDC notes below). Status-read port corrected 2026-12-04: NP21W's gdc_i60/gdc_i62 and the fork's GDC port table agree that the status is read here, not at 62h. When `gdc_vsync` timing is enabled, bit 6 pulses at the 24.83 kHz horizontal scan rate (40.27 µs period, 8 µs blanking). Command `4Bh` (`CSRFORM`) parameter byte 0 bit 7 (`DC`) controls text cursor visibility in the renderer (falling back to `[053Eh]` before `CSRFORM` is issued) |
| 62h | R/W | Text GDC command (write) / FIFO data (read) |
| 64h, 66h | R/W | Text GDC auxiliary registers |
| 68h | W | GDC mode register 1. One of its flip-flops is the memory-switch write gate (§4) |
| 6Ah | W | GDC mode register 2 (palette mode select: the fork's palette initialisation writes 00h here to select the digital palette — project-measured) |
| 6Ch, 6Eh | R/W | GDC auxiliary registers |
| 70h–7Eh (even) | R/W | CRT controller registers |
| 71h | R/W | PIT (8253-class) channel 0 data |
| 73h | R/W | PIT channel 1 data |
| 75h | R/W | PIT channel 2 data (beeper / interval source) |
| 77h | W | PIT control |
| A0h | R/W | Graphics GDC parameter (write) / status (read, same bit layout as 60h). `CSRFORM` (`4Bh`) parameter byte 0 bits `4:0` (`LR`, scanlines per row − 1) sets vertical repeat (`LR + 1`) when `ZOOM` (`46h`) is 1× |
| A2h | R/W | Graphics GDC command (write) / FIFO data (read) |
| A4h, A6h | W | Graphics GVRAM bank selectors: `A4h` bit 0 selects the display bank (`0/1`) and `A6h` bit 0 selects the CPU/drawing bank (`0/1`); switching `A6h` preserves both banks' contents independently (including direct VRAM writes made while GRCG is disabled) |
| A8h–AEh (even) | W | Palette registers |
| A1h–AFh (odd) | R/W | CG window: character-generator ROM/RAM access (code and line select, pattern data). The memory-switch persistent store lives behind this window (§4) |
| 4A0h | W16 | EGC active-low plane mask (bits 3:0) |
| 4A2h | W16 | EGC pattern source (bits 14:13) and CPU read plane (bits 9:8) |
| 4A4h | W16 | EGC operation, compare mode, pattern latch timing, source and ROP truth table |
| 4A6h | W16 | EGC foreground color (bits 3:0) |
| 4A8h | W16 | EGC per-dot write mask |
| 4AAh | W16 | EGC background color (bits 3:0) |
| 4ACh | W16 | EGC direction (bit 12) and destination/source offsets (bits 7:4/3:0) |
| 4AEh | W16 | EGC transfer length minus one (bits 11:0) |

GDC chip notes. Both GDCs are µPD7220-family parts behind a
two-address host interface: the lower address (60h text, A0h
graphics) reads the status register and writes parameters into
the FIFO; the upper address (62h, A2h) reads FIFO data and
writes commands (NEC, µPD7220/7220A User's Manual, Dec 1985,
§5; µPD7220 data sheet). A single 16-byte FIFO serves both
directions half-duplex: it buffers commands and parameters on
the way in and read data on the way out, a direction turnaround
empties it, writing to a full FIFO overwrites the oldest byte,
and the status bits are meaningless until the first RESET
command after power-up (the RESET opcode is decoded ahead of
the FIFO, not through it). On the µPD7220A, status bit 6 can
be switched from horizontal blank to a vertical-blank flag
(User's Manual, Appendix E). Command bytes the firmware
display functions rest on (data sheet command summary; the
PC-98 command name in parentheses where it differs): RESET
00h (the 7220A adds the no-resync variants 01h and 09h), SYNC
0Eh/0Fh, BCTRL 0Ch/0Dh (display blank / enable), VSYNC 6Eh/6Fh
(master / slave select), START 6Bh, PRAM (scroll partitions)
70h–7Fh, CCHAR (CSRFORM) 4Bh, CURS (CSRW) 49h, CURD (CSRR)
E0h, LPRD (LPEN) C0h, PITCH 47h, ZOOM 46h, MASK 4Ah, FIGS
(VECTW) 4Ch, FIGD (VECTE) 6Ch, GCHRD (TEXTE) 68h, WDAT
20h–3Fh, RDAT A0h–BFh. Which family member is fitted per
generation — µPD7220 in the original through VM generations,
µPD7220A in later 9801 models, µPD72020 (a command-compatible
successor outside the manual's scope) in the 9821 generation
— is **UNVERIFIED** against the sources listed below.

PEGC (9821) has no I/O ports of its own: it is programmed through
the display mode path (INT 18h AH = 4Dh) and the E0000h memory
window (see memory-map.md).

## 4. DIP switches and memory switches

DIP switches are read and written through a dedicated block.
Reads return the switch byte masked per bank plus a computed
parity bit; writes are accepted only when the written parity bit
matches (the NP21W `io/dipsw.c` model, which the fork's review
measured the port formulas against):

| Port | R/W | Function |
|---|---|---|
| 841Eh | R/W | DIP switch SW1 (read: bits masked FC, parity at bit 0) |
| 851Eh | R/W | DIP switch SW2 (read: bits masked EF, parity at bit 4) |
| 861Eh | R/W | DIP switch SW3 (read: bits masked 7F, parity at bit 7) |
| 871Eh | R/W | SW2 bit 4 (and beeper volume in the NP21W model) |
| 8E1Eh | R/W | SW3 bit 7 |

SW1/SW2 also have the low readbacks at ports 31h/33h (§2).

Memory switches (9821 class) have no port block of their own:
the persistent store is battery-backed CG RAM behind the CG
window (A1h–AFh), the published copy sits in text VRAM at
A3FE2h + 4n, and writes to that copy are gated by the
write-enable flip-flop in GDC mode register 1 — the genuine
setup protocol writes 0Dh to port 68h to enable and 0Ch to
disable (memory-switch specification, project note).

## 5. Storage interfaces

| Port | R/W | Function |
|---|---|---|
| 90h, 92h, 94h, 96h | R/W | FDC (µPD765-class) register block: mode/drive control, command/status, data |
| C8h–CEh (even) | R/W | FDC register block, second decode window |
| BEh | R/W | FDC media/type register (alias at 4BEh) |
| 51h–57h | R | 320 KB floppy interface (original-generation legacy; reads in the NP21W model) |
| 80h | R/W | SASI data |
| 82h | R/W | SASI control / status |
| CC0h, CC2h, CC4h, CC6h | R/W | SCSI controller (WD33C93-class, expansion-bus board) |
| 430h, 432h | R/W | IDE interface control (9821 on-board) |
| 640h–64Fh | R/W | IDE register block (data at 640h; taskfile registers at 642h–64Eh; 64Ch bit 4 selects the primary slave, with its own data phase and status) |

The SASI device uses DMA channel 0 and IRQ 9 in the fork's
model, with its option ROM window at D0000h (see memory-map.md).

## 6. Serial extension, sound, mouse, miscellaneous

| Port | R/W | Function |
|---|---|---|
| 130h, 132h | R/W | RS-232C FIFO block: data, command/status (later generations) |
| 134h, 136h | R | RS-232C FIFO block: status (NP21W model) |
| 138h, 13Ah | R/W | RS-232C FIFO block: control |
| 88h | R/W | Sound board (26K class, OPN/YM2203): address / status |
| 8Ah | R/W | Sound board (26K class): data |
| 188h–18Eh | R/W | Sound board (86 class, OPNA/YM2608): even ports cover the status/address and data pairs of both register banks. Back Console enables the board by default. Timer IRQ uses slave PIC IR4 (IRQ12, vector 14h); reads and writes on `188h`–`18Eh` synchronize the IRQ12 line state so `1 → 0 → 1` transitions across timer resets (register `27h`) within an `INT 14h` handler or execution chunk are not lost. Rhythm ROM (`ACCESS_ADPCM_A`, 8 KiB) loads `ym2608_adpcm_rom.bin` if present (`pc98_load_opna_rhythm_rom`) and otherwise returns `0x08` (`+2`/`-2` alternating nibbles, silent without DC sawtooth wrap); `ACCESS_ADPCM_B` is backed by 256 KiB ADPCM RAM. SSG register 0Eh reads FFh for that IRQ strap and a neutral joystick. Back Console initializes memory switch 4 (A3FEEh) to 08h when installing the board. The OPNA mixer removes the SSG's non-zero idle DC level to model the board's AC-coupled output, so an idle SSG with disabled channels produces silence rather than a constant offset. |
| A460h | R/W | Sound board identification (`40h` in bits 7:4 when OPNA/86 is enabled; bits 1:0 store OPNA mask/control bits). |
| A462h, A464h | W | PC-9801-86 reserved / auxiliary control (writes accepted). |
| A466h | R/W | PC-9801-86 PCM status / volume. Read: bit 7 = FIFO full (32 KiB), bit 6 = FIFO empty, bit 0 = free-running sample-clock phase bit (toggles at the selected sample rate even while playback is stopped, which AVSDRV uses for 86-board detection and rate calibration). Write: when bits 7:5 = `5` (`A0h`–`AFh`), bits 3:0 set PCM attenuation (`0` = max, `15` = mute). |
| A468h | R/W | PC-9801-86 PCM FIFO control: bit 7 = play/run enable, bit 6 = record mode, bit 5 = FIFO IRQ enable, bit 4 = IRQ flag (read: `1` when pending; write `0` to clear), bit 3 = FIFO reset, bits 2:0 = sample rate (`44100`, `33075`, `22050`, `16537`, `11025`, `8268`, `5512`, `4134` Hz). Shares IRQ12 (`INT 14h`) with OPNA (`188h`–`18Eh`). |
| A46Ah | R/W | PC-9801-86 PCM DAC / threshold control: when `A468h` bit 5 is `0`, bit 6 selects `0` = 16-bit signed big-endian / `1` = 8-bit signed PCM and bits 5:4 select pan (`30h` = stereo, `20h` = left, `10h` = right, `00h` = mute); when `A468h` bit 5 is `1`, sets FIFO interrupt threshold to `(val + 1) * 128` bytes (asserts IRQ12 when remaining FIFO bytes `<= threshold`). |
| A46Ch | R/W | PC-9801-86 PCM 32 KiB FIFO data port (byte writes enqueue PCM samples; mixed into the 48 kHz output stream). |
| D8h–DEh | R/W | Optional sound-board timer (AMD-98 class, NP21W cbus model) |
| 7FD9h | W | Bus mouse: mode/command |
| 7FDBh, 7FDDh, 7FDFh | R/W | Bus mouse: counters and buttons |
| BFDBh | W | Bus mouse: latch |
| 8E1h, 8E3h, 8E5h, 8E7h | W | EMS board: page select |
| 8E9h | R/W | EMS board: control/status |
| CF8h–CFBh | R/W | PCI configuration address (9821 PCI models) |
| CFCh–CFFh | R/W | PCI configuration data |

Sound-board ports are replicated across 100h pages by the
board decode (the NP21W sound attach semantics); the addresses
above are the canonical first-page bases. Integrated sound on
later 9821 models sits at a configurable I/O base (NP21W
board118 model) and is not fixed in this map.

## 7. Aliases and emulator-only ports

- Machine model selector (unicorn-harness Back Console Hardware menu):
  reads of port `9A4h` return `A0h` = PC-9801 (8-color, 2.5 MHz GDC),
  `A1h` = PC-9821 (16-color), `A2h` = PC-9821 (256-color PEGC). POST
  consumes it to publish the matching `0500h`/`054Ch`/`054Dh` initial
  values; the core gates PEGC presence (port `9A0h` selector `0Ah`)
  to model 2. Harness stubs returning anything else fall back to the
  modern default `A2h`.

- Wide-access aliases in the NP21W model: PIT at 3FD9h–3FDFh,
  graphics GDC at 9A0h/9A8h, FDC media register at 4BEh.
- Not hardware: NP21W's own tooling ports (E9h, 7EDh/7EFh,
  7EAh/7EBh) are emulator facilities and are excluded from the
  machine map above.

## Sources

- NP21W source: `io/iocore.c` and the per-device attach tables
  (`pic.c`, `dmac.c`, `pit.c`, `crtc.c`, `gdc.c`, `cgrom.c`,
  `fdc.c`, `serial.c`, `printif.c`, `sysport.c`, `dipsw.c`,
  `upd4990.c`, `artic.c`, `nmiio.c`, `cpuio.c`, `mouseif.c`,
  `emsio.c`, `egc.c`, `pcidev.c`), `cbus/sasiio.c`,
  `cbus/scsiio.c`, `cbus/ideio.c`, `cbus/board26k.c`,
  `cbus/board86.c`, `cbus/board118.c`, `cbus/amd98.c`.
- qemu-pc98 fork: `hw/input/pc98-kbd.c` and `roms/pc98bios/bios.S`
  port equates (PIC, PIT, keyboard, GDC), the pc98-sasi device
  (ports 80h/82h), and the DIPSW review measurements (port read
  formulas and parity positions).
- Memory-switch specification (project note): CG store, port 68h
  write gate.
- NEC, µPD7220/7220A Graphic Display Controller User's
  Manual, December 1985, and the µPD7220 data sheet:
  GDC host interface, FIFO and status-register semantics,
  command bytes, and 7220/7220A differences (§3 notes).
  Both are reference material held outside this
  repository; only the spec-level facts are recorded here.
- NEC PC-9800 Technical Data Book HARDWARE 1993: peripheral
  configuration background (no port tables were taken from it
  for this map).

For the harness GDC renderer, port `6Ah` commands `82h`–`85h` select the graphics clock and PITCH units. Port `68h` commands `04h` and `05h` select 80- and 40-column text respectively. Text GDC (`62h`) START is `6Bh`, STOP is `0Ch`, and `0Dh` is ignored for display-enable (`VSYNC_MASTER` compat); Graphics GDC (`A2h`) enables display on `0Dh` (`BCTRL`), `0Fh` (`SYNC`), and `6Bh` (`START`), and blanks on `00h`/`01h`/`0Ch`/`0Eh`.

Port `6Ah` command `07h` unlocks the mode flip-flop, allowing `05h` to select EGC or `04h` to select GRCG. `06h` locks the selection in place. Once EGC is selected, its registers remain writable with the flip-flop locked. VRAM accesses use EGC when it is selected and GRCG CG mode (`7Ch` bit 7) is enabled. EGC accesses use the CPU VRAM bank. ROP takes shifted source, pattern and destination bits in that order as a three-bit truth-table index.
