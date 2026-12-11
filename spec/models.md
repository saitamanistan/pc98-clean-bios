# Machine models — generation summary

Purpose: the target machines of this BIOS, generation by generation,
with the hardware facts that change the firmware picture. This is the
map that `bios/boot-sequence.md` and the per-function sheets hang off.
ROM address windows and the distinction between CPU-visible layout
and physical ROM-bank organization are compared in
`memory-map.md` §4.

Sources: NEC PC-9800 Technical Data Book HARDWARE 1993 (system common
area, ch. 10); the NP21W source tree (machine model definitions in
`pccore.h`, ROM loading in `bios/bios.c`); Wikipedia (PC-9800シリーズ,
PC-9801シリーズ, PC-9821シリーズ) for the model line-up and release
facts; the qemu-pc98 fork's `hw/i386/pc98.c` for what its machine
types model today. Anything not tied to one of these is marked
**UNVERIFIED**.

Generation boundaries follow the PC-9801シリーズ classification
(8086/GDC, V30/GRCG, 80286/80386/EGC), with the PC-9821 first
generation appended.

## 0. Common architecture

- Real-mode 1 MB space: main RAM up to 640 KB; text VRAM at A0000h,
  with the BIOS work area (system common area) inside it — the TDB
  names its fields, including the memory-switch bytes at
  A3FE2h–A3FFEh (stride 4). Graphics VRAM is three planes.
- Two μPD7220 GDCs (one for text, one for graphics) from the
  original machine onward.
- NP21W's machine line starts at the VF generation: its models are
  PCMODEL_VF (0), PCMODEL_VM (1), PCMODEL_VX (2), PCMODEL_PC9821
  (0x40), PCMODEL_EPSON (0x80). It models `dipsw[3]` and `memsw[8]`
  for all of them. The two earlier generations below are outside
  NP21W's model and rest on Wikipedia plus this project's own
  measurements.

## 1. Original PC-9801 (1982) — the base

- Released October 1982 (announced 13 October). CPU: μPD8086 at
  5 MHz. RAM 128 KB standard, expandable to 640 KB.
- Display: two μPD7220 GDCs plus a μPD52611 scroll chip; digital
  8 colours; text VRAM 8 KB at A0000h. The 96 KB of graphics
  VRAM (3 planes of 32 KB) is organised in four display modes
  that trade resolution, colour depth and screen count over the
  same memory:

  | Mode | Per screen | Screens |
  |---|---|---|
  | 640x200, monochrome | 16 KB (1 plane) | 6 |
  | 640x200, 8 colours | 48 KB (3 planes) | 2 |
  | 640x400, monochrome | 32 KB (1 plane) | 3 |
  | 640x400, 8 colours | 96 KB (3 planes) | 1 |

  The mode set rests on the published model overview (the
  Wikipedia PC-9801 article line this file already cites). How
  this generation's firmware selects among the modes, and how
  the screens are banked, is **UNVERIFIED** — no firmware
  contract for it is established by the sources used. Kanji:
  JIS level 1 only via an optional kanji ROM board; level 2
  not supported.
- Firmware: N88-BASIC(86) in ROM is the standard software
  environment — with no bootable disk the machine enters ROM BASIC.
  A distinct BIOS ROM unit in the later sense is not established by
  the sources used: the detailed ROM arrangement of this generation
  (board, sizes, addresses) is **UNVERIFIED** and is a research item
  for `bios/boot-sequence.md`. ITF is not part of this generation's
  documented picture (**UNVERIFIED** either way).
- Sound: built-in buzzer only. The beeper pitch cannot be changed
  on this generation (it becomes changeable from the U model on).
- Storage: no built-in floppy drive. The main unit carries the
  5-inch 2D and 8-inch floppy interfaces; drives are external.
  No internal hard-disk interface; whether the original firmware
  can boot from a hard disk is **UNVERIFIED**.
- Switches: physical DIP switches. Their BIOS-visible port
  contract for this generation is **UNVERIFIED** (the port model
  used by the dispsw work is the NP21W one, VF generation onward).

## 2. E / F / M generation (1983–1984)

- **PC-9801E** (Nov 1983): μPD8086-2 at 8 MHz. Graphics VRAM
  doubled (192 KB), giving two screens in the 640x400 8-colour
  mode. 5-inch 2D FDD interface; no kanji ROM.
- **PC-9801F** (Oct 1983): μPD8086-2 (5/8 MHz selectable). First
  built-in FDD: 5-inch 2DD (640 KB) — the 2DD format starts here.
  JIS level-1 kanji ROM fitted as standard. Two graphics
  screens in the 640x400 8-colour mode.
- **PC-9801M** (Nov 1984): μPD8086-2 at 8 MHz. Built-in 5-inch
  2HD (1 MB) FDD, which cannot read 2DD media. Mouse interface,
  kanji ROM, RAM 256 KB.
- Fixed disks arrive as built-in SASI units in this generation:
  F3 (SASI HDD 10 MB, 1984) and M3 (SASI HDD 20 MB, 1985). SASI
  is the fixed-disk interface of the era.
- BIOS-visible deltas from the original: the second 640x400
  8-colour graphics screen (VRAM paging becomes visible to
  software), the 2DD and
  2HD floppy formats, kanji ROM presence standardised (F/M).

## 3. VM / VF generation (1985–1986) — the architecture settles

- **PC-9801U** (May 1985): first V30 machine (8 MHz), 3.5-inch
  2DD FDD, graphics VRAM one 640x400 8-colour screen only.
  Beeper pitch becomes
  changeable from this model onward.
- **PC-9801VF** (Jul 1985): V30 at 8 MHz, 5-inch 2DD FDD,
  RAM 256 KB.
- **PC-9801VM** (Jul 1985): V30 at 10 MHz (8/10 MHz selectable),
  5-inch 2HD/2DD auto-switching FDD, RAM 384 KB; VM4 carries a
  SASI HDD (20 MB). Late VM21 (1986): RAM 640 KB and dual-port
  graphics VRAM.
- Display: GRCG added (simultaneous multi-plane writes); analogue
  RGB output — 16 colours from a 4096-colour palette (an option on
  some VM models, standard on the 3.5-inch line). JIS level-2
  kanji ROM becomes standard in this generation. The keyboard
  gains the NFER key.
- Sound: buzzer. The 3.5-inch models (UV line, from May 1986)
  carry a monaural FM sound source equivalent to the PC-9801-26
  board as standard; on the 5-inch desktop models FM stays an
  optional board.
- Firmware (NP21W's model, which starts here): a genuine
  `bios.rom` is 96 KB loaded at E8000h–FFFFFh — main BIOS in
  E8000h–F7FFFh and the ITF in F8000h–FFFFFh; `itf.rom` is a
  separate 32 KB image for the ITF region. The ITF's tail carries
  a far jump to F800:0000 (entry offset +8 on VM, +4 on Epson
  compatibles). ITF is therefore part of the firmware picture from
  this generation in NP21W's model; the exact genuine model that
  introduced ITF is **UNVERIFIED** against the written sources.
- Switches: physical DIP switches — three banks in the NP21W and
  fork model (`dipsw[3]`). The memory-switch work-area bytes
  exist in NP21W's model for all of its machines (`memsw[8]`),
  but the settings' substance on this generation is the physical
  switches.

## 4. VX / UX and RX / RA generation (1986–1989)

- **PC-9801VX** (Oct 1986): 80286 at 8 MHz plus a V30 at 10 MHz;
  the running CPU is selected at power-on. Late models: 80286 at
  10 MHz. Large desktop, no built-in FM sound; VX4 with SASI HDD.
- **PC-9801UX** (Oct 1987): 80286 at 10 MHz plus V30 at 8 MHz,
  3.5-inch FDD, built-in FM sound.
- **PC-9801RX** (Sep 1988): 80286 at 12 MHz plus V30 at 8 MHz.
- **PC-9801RA** (Jul 1988): 80386DX at 16 MHz plus V30 at 8 MHz;
  late RA21/RA51 (1989) at 20 MHz. This is the fork's RA-class
  target line.
- The V30 co-processor is a BIOS-visible feature of the whole
  generation: depending on the power-on selection, software runs
  on either CPU, so the firmware must initialise and serve both.
- Display: EGC replaces GRCG (a superset adding read-side
  operations); dual-port graphics VRAM; the GDC clock gains a
  5 MHz mode alongside 2.5 MHz.
- Storage: SASI remains the standard fixed-disk interface. From
  the late RA/RS, SCSI hard disks could also be fitted
  internally; the RX kept a SASI-only internal HDD interface.
- Firmware: same ROM/ITF arrangement as the VM generation in
  NP21W's model (PCMODEL_VX covers this line). This project's
  genuine-dump measurements (IPL entry states, the INT inventory
  of the census) were taken on this generation's unified ROM
  picture.

## 5. PC-9821 first generation (1992)

- First model (98MULTi), October 1992: Intel 80386SX at 20 MHz;
  RAM 1.6 MB (model S1) / 3.6 MB (model S2); 40 MB HDD (S2).
- Display: the legacy GDC system plus PEGC — a 640×480,
  256-colour packed-pixel mode (an EGC superset).
- Sound: FM (YM2608) and PCM on board — the section later sold
  standalone as the PC-9801-86 board.
- Storage: SCSI on board (PC-9801-55 equivalent) and a SCSI
  CD-ROM drive. IDE becomes an on-board interface only in later
  PC-9821 models (adopted across the line in the 1993–95
  period); it is not a first-generation feature.
- Switches: the physical DIP switches are omitted. Settings are
  software DIP switches, and the battery-backed memory switch is
  edited from the BIOS setup screen (HELP key held at power-on)
  — see the memory-switch specification. Configuration becomes
  firmware-mediated in this generation.
- Firmware: NP21W's PCMODEL_PC9821 uses the same bios.rom /
  itf.rom arrangement as the 9801 generations it models.

## 6. Mapping: real models → fork machine types → applicable spec

| Real models | Fork machine type | Firmware picture that applies |
|---|---|---|
| PC-9801 (1982), E, F, M | — (none yet) | Original-generation boot/BIOS spec; `bios/boot-sequence.md` is being written original-first |
| VF, VM, UV | `pc9801` (closest) | NP21W-modelled ROM layout (96 KB at E8000h + ITF); dispsw/memsw work-area model |
| VX, UX, RX, RA | `pc9801` | Same; the fork's measured genuine behaviour (IPL entry, census inventory) is of this generation |
| PC-9821 first generation | `pc9821` | Same ROM arrangement, plus PEGC / PCI / Core-Graph additions |

Fork facts (from `hw/i386/pc98.c`): `pc9801` is the pre-PC-9821
configuration — base GDC/GRCG/EGC display, no PCI, no PEGC, no
local-bus accelerator board. `pc9821` adds PCI, PEGC support, the
on-board Core-Graph bridge, and SMP (up to 8 CPUs). Both machine
types load the same banked firmware set (pc98bank0–7.bin via
`-L`; the BIOS image window spans banks 5–7, E8000h–FFFFFh; bank 6
also carries the fork's BASIC clipped-drawing extension; the
`basic-rom` property replaces bank 2). In other words, both fork
machine types today run the later generations' unified firmware
picture, whatever real generation their name suggests; the
original-generation firmware is future work for this project.

## Unverified items (summary)

- Original PC-9801 ROM arrangement (board, sizes, addresses) and
  hard-disk boot support.
- ITF: presence on the first two generations, and the exact
  genuine model that introduced it.
- The original generation's DIP-switch port contract.
- The TDB's OCR layer is too sparse to mine for the model
  line-up; it is cited here only for the system common area.
