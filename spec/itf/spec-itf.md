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
   four-partition PRAM load, the palette, and the DISP
   master enable. The PRAM load and the DISP enable are
   this stage's jobs by decision (kaz, 2026-12-09): the
   fork's display device scans out nothing until both have
   happened, and the main BIOS performs neither.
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
PC-98 Clean-Room ITF  Ver 0.1
Copyright (C) 2026 @saitamanistan
CPU MODE  High
DISPLAY: TEXT GDC 80X25, PRAM LOADED, DISP ON
MEMORY 640KB OK
             + 15360KB OK
PUBLISH: EXPMMSZ 120  EXT-HI 0
ROM SUM: OK (EVEN/ODD)
IDE: CANDIDATE MASK 01h, PROBE LATCH SET AT F8E90h
HANDOFF: -> BIOS POST (BANK 7)
```

(the IDE line's tail reads `(NO PCI HOST BRIDGE)` when no
PCI bridge answers; the count lines count up in place as
in the genuine form; `ROM SUM ERROR` replaces the ROM-sum
line on failure and the phase halts). The genuine three
lines are preserved inside this form (rows 2, 4, 5). The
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
  implies the plain sum too). At runtime the project's ITF
  verifies its own bank only (even/odd sums), and on
  failure displays `ROM SUM ERROR` and halts. It does not
  verify the other banks: measured on the built set
  (2026-12-09), the BASIC banks 5/6 carry no sum guarantee
  (byte sums 115 and 141 mod 256 — pack.py does not compose
  the BASIC image), so a wider check would halt a healthy
  set; extending the packaging gate to those banks is a
  follow-up. The timer/cache self tests
  whose abort sites the fork's loader NOPs out of the
  genuine bank are emulation-hostile NEC checks; the
  project ITF does not implement them. [project]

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
