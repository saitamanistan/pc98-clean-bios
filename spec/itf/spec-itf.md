# ITF — specification

The ITF (interface firmware) is the 32 KiB bank that occupies
the F8000h window out of reset on the 9821 generation. It runs
first, performs the earliest machine bring-up, and hands over
to the main BIOS. This sheet specifies that stage: its entry,
its jobs in order, what it publishes, and how the hand-over
works.

Clean-room rule, as everywhere in this tree: reference
behaviour is consulted only to establish the specification.
No implementation is transcribed from any reference firmware.

## 0. Evidence and provenance

Every statement below carries its provenance. Three distinct
firmwares are in evidence and must not be conflated:

- **NEC genuine** — the NEC firmware set held locally for
  verification (the NP2kai configuration set, PC-9801VX
  model). Behaviour labelled NEC-measured was observed with
  that set running on the qemu-pc98 fork (via `-L`) or in
  NP2kai, on 2026-12-09 unless an earlier record is cited.
- **Fork firmware** — the qemu-pc98 project's own original
  compatible BIOS/ITF (bundled `pc98bios.bin` / `pc98itf.bin`;
  source `roms/pc98bios/` in the fork tree, principally
  `itf.S` and `bios.S`). It is an independent reimplementation
  whose comments record where its author cross-checked the
  NEC firmware (notably the work-area seed diffed against the
  stock Xa7 firmware at the main-BIOS entry). Statements from
  it are labelled fork-ITF; they are a first-class model of
  the contract, not NEC behaviour.
- **NP21W model** — NP21W's reimplemented ITF
  (`romimage/ITF.ASM`, `MEMCHK.X86`, and the simulated BIOS's
  `bios_itfcall()`), the family map used across this tree.

The fork's device model (`hw/i386/pc98-mem.c`) is a fourth
source: it encodes the contract the *emulator* enforces
(bank switching, the IDE probe latch, load-time fix-ups),
labelled fork-model below.

## 1. Placement and entry

- The ITF image is one 32 KiB bank (bank 4 of the firmware
  set), selected in the F8000h–FFFFFh window out of reset.
  The CPU reset vector at physical FFFF0h therefore lands in
  this bank at offset 7FF0h. [fork-model; NEC-measured: the
  genuine bank's FFFF0h content is `far jmp F800:4000` —
  boot-sequence.md II-B]
- The ITF proper begins at **F800:4000** (bank offset 4000h).
  The reset vector is a far jump to that address. The fork
  ITF keeps the same entry "because option ROMs and the main
  BIOS both assume it". [fork-ITF; NEC-measured]
- Entry state: architectural reset state. The ITF establishes
  its own stack before any C-level work. The fork ITF parks
  the POST stack at **0000:0400** (SS = 0, SP = 0400h, just
  below the work area). [fork-ITF]
- **Warm-resume entry**: not every arrival at F800:4000 is a
  power-on. A CPU-only reset (the 80286 protected-mode exit)
  restarts execution here with RAM intact; the system 8255's
  port C (port 35h) bit 7 clear marks that case, and the
  firmware then switches to the stack whose pointer the BIOS
  parked at [0406h]:[0404h] and far-returns into it instead
  of running POST. Bit 7 set = cold start. [fork-ITF;
  single source — the genuine ITF's resume behaviour is
  UNVERIFIED]

## 2. The bank-flip trampoline (0000:04F8)

- The ITF leaves a two-instruction stub at **0000:04F8**:
  `out dx, al` followed by a far jump to the main BIOS's
  post-ITF entry. Other ROMs rely on it: the disk BIOS option
  ROM sets AL (the 43Dh bank value) and DX (= 043Dh) and
  jumps straight to 0000:04F8 to switch banks. The stub must
  stay within 04F8h–04FFh (the work-area cells begin at
  0500h). [fork-ITF, from the NEC convention it records]
- The genuine post-ITF entry is **FD80:0002**; FD80:0000 is
  the cold/reset entry behind the reset vector and must not
  be re-entered after the ITF phase (boot-sequence.md II-B).
  In this project's layout the main BIOS image is linked at
  the head of bank 7, so the project stub jumps to
  **F800:0000**, this BIOS's only entry. The 0002/0000 entry
  distinction is recorded as a genuine-layout fact the
  project layout does not reproduce. [NEC-measured;
  project layout]

## 3. Step order

The ITF phase, in order (the fork ITF's order, which its
comments tie to the NEC firmware's assumptions; the NEC
internal order beyond the boundaries of boot-sequence.md
II-B is UNVERIFIED):

1. CPU to a known state; POST stack established (§1).
2. PIC pair initialised: master vector base 08h, slave base
   10h, slave cascaded on the master's IR7; all sources
   masked except the cascade line. The main BIOS assumes
   this has happened and never issues an ICW sequence of its
   own. [fork-ITF; single source — the genuine ITF's PIC
   values are UNVERIFIED] (This project's BIOS currently
   re-runs its own PIC initialisation in POST; the ITF's is
   the architectural form.)
2b. Interval timer programmed to its known state: the 8253
   channels at the end state the stock firmware's stream
   reaches (ch0 mode 0 count 0, ch1 mode 3 count 1229, ch2
   mode 3), and the calendar clock's periodic tick restarted
   at its 1/32 s power-up rate (port 128h). Unprogrammed
   counters free-run and delay loops built on them finish
   unpredictably; the fork ITF replays the NEC stream for
   exactly this reason. [fork-ITF]
3. The 15–16 MiB system-space hole is disabled (port 43Bh
   written with 04h) before memory sizing, so the span is
   ordinary RAM for the check (§4). On the fork the memory
   controller also refreshes [0401h] on this write.
   [fork-ITF; fork-model]
4. Work-area seeding and memory sizing (§4, §6).
5. Display bring-up (§5): the text GDC mode set, the full
   four-partition PRAM load, the palette, the mode
   flip-flop set (ATRSEL on, GRAPHIC off, FONTSEL on,
   200LINE on), and the DISP master enable. The PRAM load, the flip-flop
   set and the DISP enable are this stage's jobs by
   decision (kaz, 2026-12-09) and by the genuine
   measurement of §3A stage 3: the fork's display device
   scans out nothing until the PRAM load and DISP have
   happened, renders the wrong glyph bank until FONTSEL
   is set, and the main BIOS performs none of them.
6. IDE probe latch published (§6).
7. Memory-switch / software-DIP seeding (§7; deferred in
   the project's first implementation, see §11).
8. The bank-flip trampoline is planted (§2) and the
   hand-over executes through it: port 43Dh selects the top
   BIOS bank (values 02h/12h), and control enters the main
   BIOS at its post-ITF entry. The flip cannot be executed
   from inside the ITF bank — the fetch after the OUT would
   already come from the new bank — which is why the stub
   runs from low RAM. [fork-ITF; fork-model]

The boot key check (§8) polls during this phase.

## 3A. The genuine ITF's flow, stage by stage

Measured on the fork (genuine set, pc9821, 16 MiB, no
disks, 2026-12-09) by polling text VRAM, the low work
area and screendumps from reset to the BASIC prompt.
Stages are labelled genuine-measured where this run (or
the earlier same-day measurement it cites) observed them
directly; stages with no observable of their own are
listed separately as model-inferred. Wall-clock sample
times are this run's, not contract values.

0. (Device-model prelude.) At reset the fork's memory
   controller has already seeded [0401h] = 112 -- the
   count that excludes the F00000h window span. The
   genuine phase overwrites it (stages 2 and 4).
   [fork-model; genuine-measured sample]
1. Software-DIP stage. The first text in VRAM is
   `SET THE SOFTWARE DIP-SWITCH` on row 0, written while
   the frame is still dark (a screendump at that moment
   is all zero): the ITF reads the software DIP switches
   before it lights the display. [genuine-measured]
2. Work-area clearing. [0401h] is observed at 0 before
   publication: the stage clears the model's seed rather
   than adopting it. [genuine-measured]
3. Display bring-up and the memory check screen. The
   display lights with the check screen: `CPU MODE  High`
   (row 0), `MEMORY 640KB OK` (row 1), and the extended
   count-up `+ <n>KB OK` at row 2 column 13 (mid-count
   + 5888KB OK in the earlier same-day sample). The
   glyphs on this screen already fill the 16-line cell
   (lit scan lines 3-15 of the row band), so FONTSEL --
   the 8x16 ANK glyph bank -- is in effect from this
   stage of the ITF phase, before any BIOS code runs.
   [genuine-measured]
4. Publication and the trampoline. The ITF clears its
   check screen, and in the same sample window the
   publication is complete: [0401h] = 120, [0594h] = 0,
   [0501h] = 24h, [0481h] = 40h, [0484h] = 0Eh,
   [0480h] = 53h, [0457h] = 3Fh, [0597h] = 84h,
   DISK_EQUIP = 0001h, and the 04F8h trampoline stands
   as `out dx, al` + a far jump to FD80:0002.
   [genuine-measured]
5. Hand-over and POST. Control passes through the
   trampoline to the BIOS post-ITF entry. On this path
   the genuine BIOS writes no text of its own before
   BASIC starts; [0500h] moves 03h -> 23h and [054Dh]
   changes during POST / BASIC start, so those cells'
   at-rest values are POST's, not the ITF's publication.
   [genuine-measured]
6. BASIC start. The F-key band is drawn first, then the
   `How many files(0-15)?` prompt. At rest [05BAh] = 0
   with no IDE disk attached: the device model has
   narrowed the ITF's candidate mask to the populated
   slots (none). The frame is 640x400 throughout.
   [genuine-measured]

Model-inferred stages (no separate observable in the
genuine run; from the fork-ITF source / NP21W model):
the PIC pair initialisation (§3 step 2), the
interval-timer programming (step 2b), the 43Bh
hole-disable write ahead of sizing (step 3 -- its effect
is inside stages 3/4's full count), the memory-switch
reading (§7), and the F8E90h IDE probe-latch write (§6
-- its result is consumed inside stage 6's narrowing).

How this project's ITF flow differs, in order and
content:

- No software-DIP stage: ours performs no DIP reading
  (§7 deferred), and it lights the display first -- its
  text initialisation precedes everything screen-visible,
  where the genuine phase reads the switches in the dark.
- The genuine phase clears its check screen before the
  hand-over; ours leaves the verbose screen standing and
  POST clears it. Deliberate (the verbose screen is
  kaz's direction).
- The genuine phase's publication already includes
  DISK_EQUIP = 0001h; ours publishes only the candidate
  masks in the ITF and leaves DISK_EQUIP to POST (both
  read 0001h at rest on a diskless machine).
- The genuine trampoline targets FD80:0002, the genuine
  BIOS's post-ITF entry; ours targets F800:0000, this
  project's only BIOS entry (§2).
- [0457h]: the genuine phase publishes 3Fh (stage 4).
  The fork-diff seed list in §6 records 97h for the
  stock Xa7 firmware; the measured VX value is 3Fh.
  This project's ITF does not publish [0457h] yet (§11).
- The genuine check screen is three lines; ours is the
  verbose form of §5.

## 4. Memory check and its publication

- Conventional memory is checked and counted; the extended
  check counts memory above 1 MiB in 128 KiB units.
- **The check counts the full installed RAM, including the
  15–16 MiB span.** NEC-measured on the fork (genuine set,
  no disks): at rest after POST, [0401h] = 120 on a 16 MiB
  machine and [0401h] = 120 with [0594h] = 16 on a 32 MiB
  machine. The fork's own firmware publishes the same values
  under the same conditions. The mid-check screen counts up
  toward the full total (§5). A probe that stops at the
  F00000h window publishes 112 at 16 MiB and is short by
  exactly the window span; that is this project's current
  BIOS-probe behaviour, recorded here as the divergence the
  ITF check must not reproduce (the BIOS probe itself is a
  separate follow-up). Two mechanisms reach the full count:
  disabling the system-space hole first (§3 step 3, the
  fork-ITF/NEC way), or treating the window span as present
  when the probe reaches it. The project's ITF does the
  former and keeps the latter as a fallback for hosts with
  no 43Bh control.
- Publication (the cells are the ITF's to write; the main
  BIOS reads them rather than re-probing — fork-ITF):
  - **[0401h] EXPMMSZ** (byte): memory above 1 MiB in
    128 KiB units, capped at the 16 MiB line: 120 on any
    machine with 16 MiB or more installed. [NEC-measured;
    memory-map.md]
  - **[0594h]** (word): whole MiB above the 16 MiB line
    (16 on a 32 MiB machine, 0 at or below 16 MiB). This
    settles the cell's earlier UNVERIFIED status: the
    genuine-measured value agrees with the NP21W model's
    reading ((MiB above 1 MiB) − 15). [NEC-measured
    2026-12-09]
  - **[0501h] BIOS_FLAG1**: 24h on a 640 KiB / 5 MHz-series
    machine (conventional size in bits 2:0, clock bit 5).
    [fork-ITF; NEC-measured at rest]
  - [0481h] bit 6 set (extended keyboard command set);
    [0458h] bits 1–2 clear; [05B3h] bits 5–7 clear.
    [fork-ITF work-area ownership list]
- Above-16 MiB counting: the fork ITF probes one signature
  dword per MiB through an unreal-mode flat segment, with a
  496 MiB ceiling. The two-pattern / two-point block test
  this project's BIOS probe uses is an equivalent project
  form. [fork-ITF; project]
- **A20 gate**: the extended check runs with the A20 gate
  open (ports F2h / F6h = 02h) and restores the state it
  found when the check ends. The fork ITF's sizing routine
  reads the gate first (port F6h bit 0 set = masked) and
  puts the line back the way it was found, its comment
  recording that the BIOS drives the line itself later.
  The gate state is the next stage's to choose, not the
  check's to leave behind. [fork-ITF]

## 5. The check screen

NEC-measured on the fork (genuine set, 16 MiB, sampled from
text VRAM during the phase):

```
CPU MODE  High
MEMORY 640KB OK
             + 5888KB OK
```

- Line 1: `CPU MODE  High` (two spaces; the CPU-mode word is
  machine-dependent).
- Line 2: `MEMORY <conventional>KB OK`.
- Line 3: the extended count, counting up in KB as the check
  proceeds, in the form `+ <n>KB OK` beginning at column 13.
  In the measured run a label occupied columns 0–12 of this
  line (`EMS ERROR` on the fork — the EMS/window check's
  result text; its real-hardware form is UNVERIFIED). The
  project's ITF leaves columns 0–12 blank: it performs no
  EMS check.
- After the phase, the screen is the main BIOS's to clear
  and redraw (this project's BIOS does so in POST).

**Project divergence (deliberate)**: this project's ITF
screen is verbose by kaz's direction (2026-12-09) -- for
looks and for debugging, it prints one line per item as
the phase proceeds, where the genuine screen above has
three lines. The specified project form is:

```
PC-98 Clean-Room ITF  Ver 0.1.18
Copyright (C) 2026 @saitamanistan
CPU MODE  High
DISPLAY: TEXT GDC 80X25, PRAM LOADED, FONTSEL ON, DISP ON
MEMORY 640KB OK
             + 15360KB OK
PUBLISH: EXPMMSZ 120  EXT-HI 0
IDE: CANDIDATE MASK 01h, PROBE LATCH SET AT F8E90h
HANDOFF: -> BIOS POST (BANK 7)
```

(the IDE line's tail reads `(NO PCI HOST BRIDGE)` when no
PCI bridge answers; the count lines count up in place as
in the genuine form). The genuine three lines are
preserved inside this form (rows 2, 4, 5). The
main BIOS banner that follows is likewise verbose, so the
combined boot screen reads as one continuous log. [project]

Display enable, a first-class part of this stage: the text
GDC's parameter RAM must hold the four display partitions
(the NEC values for an 80x25 screen: partition 0 start 0,
length 3FF0h; the rest minimal) or the controller has no
display area to scan; and the DISP mode flip-flop (port
68h) register 7 must be set (write 0Fh) or the display
device outputs nothing at all. Both are measured on the
fork: with neither done (the project's former blank ITF
bank and a BIOS that never writes DISP) the fork's window
is pitch black — a full-frame screendump of 768,000 zero
bytes — despite correct VRAM contents; the fork's own ITF
performs both writes in its phase. The acceptance evidence
for this implementation is therefore a real screendump
showing pixels, not VRAM contents alone. [fork-ITF;
fork-model; measured 2026-12-09]

FONTSEL is the third leg of the same bring-up. With the
font-select flip-flop (port 68h register 3) clear, the
fork's display device takes ANK glyphs from the 8x8 bank
of the font ROM and renders them in the top half of each
16-line cell: the frame is still 640x400, but every glyph
is vertically squashed and the font reads as a different,
8x8 design (kaz's live session, 2026-12-09: the BASIC
screen's glyphs sat in the upper half of their cells and
the font did not look like the project's). Measured on
the fork the same day: the genuine set's BASIC screen
lights scan lines 3-15 of the prompt's row band; this
project's set, before the fix, lit only lines 0-7. The
genuine ITF's own check screen already shows full-cell
glyphs (§3A stage 3), so the font select belongs to this
stage's bring-up, ahead of the DISP enable. The NEC
sequence the fork BIOS replays from the Xa7 ITF writes,
to port 68h, ATRSEL on (01h), GRAPHIC off (02h),
FONTSEL on (07h) and 200LINE on (09h) in that order;
this project's ITF writes the same four ahead of its
DISP enable. The 200LINE write is part of the same
inherited default: in the fork's model it line-doubles
the graphics plane's scanout, and a program that puts
the graphics GDC into a 200-line mode itself, without
the BIOS's explicit 400-line transition, relies on the
default the firmware leaves behind (kaz's live session,
2026-12-09: a 200-line playfield shown twice, stacked,
in the 400-line frame with the flip-flop left clear).
This project's BIOS writes 200LINE off only inside that
explicit transition (INT 18h AH=42h, the 400-line area),
so the ITF's on-setting stands as the machine default
until a program asks otherwise. Reproduced in the
branch's own fork captures the same day: with the
flip-flop left clear, title and playfield frames have
byte-identical top and bottom halves; with it set, no
frame doubles and the demo plays as on the genuine set.
[genuine-measured; fork-firmware table]

ATRSEL, alone of the set, is a phase-local state. The
attribute it selects (vertical-line versus simple graphic,
for the text attribute's line bit) belongs to whoever owns
the text mode, and ownership passes to the main BIOS: its
INT 18h AH=0Ah mode set rewrites ATRSEL from the mode
byte's bit 2 on every call, together with COLUMN (bit 1)
and the KCG access mode (bit 3), so the DOS text mode runs
with ATRSEL in the state the mode byte carries -- clear
for the standard mode, which POST itself applies (mode
byte 00h). Left set past the hand-over, the fork's display
device renders vertical-line frame cells (a window frame
drawn with the line attribute is the canonical case) from
its synthesised
simple-graphic patterns instead of as solid rules; the
genuine lifecycle never leaves it set into a DOS session
that did not ask for it. [data book ch. 3 mode-byte
layout; NP21W bios0x18_0a; fork-model]

For comparison, the fork's own firmware shows a different
screen (its POST lines `MEMORY 640KB + 15360KB OK` and
`BIOS DIAGNOSTICS OK   TAB: SETUP` are its main BIOS's, and
its TAB setup menu — `PC-98 COMPATIBILITY BIOS SETUP` with
AUTO BOOT / FLOPPY BOOT ONLY / IDE BOOT ONLY — is likewise
its BIOS's, not its ITF's). Those forms are fork-firmware
behaviour, recorded here so the two are not conflated.

## 6. Drive probing and publication

- **IDE probe latch at physical F8E90h**: while the ITF bank
  is visible, the ITF briefly sets host-bridge config byte
  69h bit 4 (PCI config dword at 80000068h, bit 12) and
  writes its candidate-drive mask byte at F8E90h; the
  chipset narrows the low nibble to the actually populated
  slots, and the disk BIOS reads the result later with the
  BIOS bank visible. The fork ITF's candidate mask is 01h
  (drive 0). [fork-ITF; fork-model]
- **[05BAh]**: the ITF seeds the candidate mask (01h); the
  populated form is filled in by the disk stage. The fork
  device model likewise overwrites the low nibble with the
  physical slot mask when it patches the work area.
  [fork-ITF; fork-model]
- **[055Dh]**: seeded with a provisional drive-0 bit (01h)
  before probing; the dense mask is a disk-stage result.
  [fork-ITF work-area seed, diffed against stock Xa7
  firmware at the BIOS entry]
- The genuine ITF's other leftover cells at the main-BIOS
  entry, from the same diff (values are the stock Xa7
  firmware's; roles per memory-map.md where named).
  Provenance caution: this list reaches us through the
  fork ITF's published diff against the stock firmware —
  one transcription step removed from a genuine
  measurement — so individual values are UNVERIFIED until
  re-measured cell by cell:
  [0400h]=02h, [0457h]=97h, [045Ah]=A2h, [045Bh]=84h,
  [045Ch]=40h, [045Dh]=48h, [0480h]=D3h, [0484h]=0Eh,
  [04F1h]=1Ch, [0500h]=01h, [054Dh]=40h, [0597h]=84h,
  [059Ah]=58h, [059Bh]=02h, [05B0h]=07h. Of these, this
  project's ITF publishes [0597h] (the CRT_BIOS
  extension-regime flag, measured 84h on this machine
  class) and leaves the rest to the BIOS, whose current
  POST clears the work area and re-derives its own state —
  a recorded architectural divergence from the ITF-seeds /
  BIOS-consumes form, narrowed by §10.
- The 2026-12-09 stage-by-stage measurement (§3A stage 4)
  sampled the work area in the hand-over window:
  [0457h] = 3Fh and [0480h] = 53h (the list above says
  97h / D3h for the Xa7), [0500h] = 03h and [054Dh] = 50h
  at that moment (both change again under POST), and
  [059Ah], [059Bh], [05B0h] not yet written (0 at rest as
  well). Where the two records disagree, the measured VX
  values are this sheet's working values and the Xa7 list
  is retained as provenance. [genuine-measured 2026-12-09]
- This project's ITF follows the same division: it
  publishes the candidate mask at [05BAh], the provisional
  bit at [055Dh], and the candidate at the F8E90h latch,
  and leaves IDENTIFY probing and DISK_EQUIP to POST
  (which probes for itself). An ITF-side IDENTIFY was
  tried first and reverted: it disturbed the harness's
  IDE device model (a second IDENTIFY stream desynchronised
  the model's data phase, failing the CORE-IDE-* cases)
  for no contract gain. The genuine per-unit bit meanings
  beyond the fork model's remain UNVERIFIED.
  [project; fork-ITF; measured 2026-12-09]
- Floppy probing is the main BIOS's (this project's POST
  probes FD units itself); the ITF publishes nothing for
  FD. [project]

## 7. Memory switches and software DIP switches

- The memory switches (MSW1–MSW8) live not in NVRAM but in
  the character generator's user area, reached through the
  CG window ports (A1h/A3h/A5h/A9h), codes 56xx only; the
  byte at code 5610h line 20h reading 5Ah is the validity
  marker the BIOS tests. Factory defaults are
  `48 05 04 00 01 00 00 6E` (boot-sequence.md II-A).
  [fork-ITF; NEC-measured defaults]
- The software DIP switches live behind control port 8F1Fh
  (80h unlocks, C0h latches), data ports 841Eh–8F1Eh.
  [fork-ITF]
- This project's BIOS consumes neither store yet (the
  memory-switch gap is a standing item), so the project's
  ITF records the contract here and does not seed either
  store in its first implementation (§11).

## 8. Boot key check and the boot menu

- The key check polls the keyboard during the ITF phase,
  before the main BIOS boot process. **HELP held from
  power-on** enters the system setup program instead of the
  normal boot (NEC-measured in NP2kai, boot-sequence.md
  II-B; NP21W's ITF has the same shape). The setup program
  itself is out of scope for this sheet.
- A boot-device menu is the behaviour kaz requires of this
  implementation (TAB during the phase, as on the fork's
  bundled firmware — whose menu is its BIOS's, §5). The
  genuine NEC menu form is UNVERIFIED (the NEC setup is the
  HELP program above). The project's form, defined here:
  TAB seen during the ITF phase (polled from the phase's
  start through the memory check) opens a menu offering
  **1 AUTO BOOT / 2 FLOPPY BOOT ONLY / 3 IDE BOOT ONLY**;
  the choice is published at **[04D0h]** (byte: 0 auto,
  1 FD only, 2 IDE only) — a project-defined cell, no
  genuine name — and this project's BIOS POST honours it in
  its IPL order (auto = FD then IDE, as today). ESC selects
  auto. The menu waits for a digit; there is no timeout.
  [project-defined; fork-firmware behaviour as the model]
  The "TAB seen" state itself is the project cell
  **[04D1h]**: cleared by the ITF before its first key
  poll, set by the polls on a TAB make code. It is
  deliberately not a variable inside the ROM image: this
  image runs with DS = 0, so an image variable is
  addressed at segment 0 plus its link offset -- free RAM
  whose power-on contents the host controls. Fork-measured
  2026-12-09: in one disk configuration the aliased cell
  read 1E75h at phase entry with no keyboard byte
  delivered, and the menu opened uninvited (the defect
  CORE-ITF-MENU-AMBIENT pins). [project; fork-measured]

## 9. Checksum

- The genuine ITF bank carries a two-byte checksum at bank
  offsets 7FFEh/7FFFh: the fork's loader, after patching,
  recomputes them so that the byte sum over the bank's
  **even** offsets and the sum over its **odd** offsets are
  each ≡ 0 (mod 256). The genuine ITF verifies ROM sums in
  its self test and halts with `ROM SUM ERROR` on failure
  (the string is in the genuine ITF bank; the halted-POST
  screen of boot-sequence.md II-A is that halt).
  [fork-model; NEC strings]
- This project's ITF bank is packaged with the same
  even/odd convention (superseding the plain byte-sum gate
  pack.py applies to the other banks; the even/odd form
  implies the plain sum too). At runtime the project's
  ITF performs NO ROM-sum verification: kaz directed on
  2026-12-09 that the odd ROM check is unnecessary, so
  the form this implementation first shipped -- verify
  the own bank's even/odd sums at runtime, display
  `ROM SUM ERROR` and halt on failure -- was removed the
  same day (branch itf/display-genuine-parity; pinned by
  CORE-ITF-NOSUM). The packaging convention above is the
  only sum the set carries. The timer/cache self tests
  whose abort sites the fork's loader NOPs out of the
  genuine bank are emulation-hostile NEC checks; the
  project ITF does not implement them either. [project;
  kaz's direction 2026-12-09]

## 10. What this project's BIOS must preserve

The ITF publishes into a work area the current BIOS POST
clears wholesale (0000h–06FFh) at its start. For the
hand-over to mean anything, POST preserves, across that
clear: [0401h] and [0594h] (adopted over POST's own probe
result when the ITF published a nonzero EXPMMSZ — on this
generation the memory check is the ITF's job), [0597h],
the 04F8h trampoline bytes, and the [04D0h] boot request.
Everything else POST re-derives as today. [project]

## 11. Deferred / UNVERIFIED

- The graphics-side display bring-up. The NEC sequence
  the fork BIOS replays also initialises the graphics
  side (the mode-register groups at ports 6Ah/6Eh ahead
  of the text work); this project's firmware performs
  none of it outside the BIOS's INT 18h graphics calls,
  and the ITF's bring-up is text-only. Measured
  consequence (fork, FD boot, 2026-12-09): a commercial
  action-RPG that drives the graphics hardware directly
  hangs under this project's set with its first graphics
  screen torn (a narrow vertical slice of the artwork
  over a colour strip, CPU spinning at 0000:0000), while
  the genuine set and the fork's bundled set -- whose
  BIOS performs the full replay -- play its opening
  normally. The differing parameter group is thereby
  bisected to the graphics-side default state, but the
  per-register contract is not yet specified; bringing
  that half of the bring-up into this firmware (POST or
  ITF) is a follow-up of its own.
- The NEC setup program (HELP) and its screens.
- The NEC ITF's re-entry service (NP21W's simulated BIOS
  far-calls FFFF:0000 through the 04F8h trampoline with the
  ITF bank paged in; what the genuine ITF returns there is
  UNVERIFIED).
- Memory-switch and software-DIP seeding (§7).
- The [0457h] IDE geometry-class byte and the remaining
  §6 leftover cells (no consumer in this project's BIOS).
- The EMS label on the check screen's third line (§5).
- CPU-mode detection behind line 1's `High` (the project's
  ITF prints the measured form for this machine class).
