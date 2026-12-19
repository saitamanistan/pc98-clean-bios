# SPEC: IDE option ROM — separate-ROM layout and POST contract

Updated: 2026-12-10

Status: **design specification**. This sheet fixes the shape of
the project's IDE fixed-disk firmware as a separate option ROM
in the genuine layout: its own image, its own window at
D8000h, and the disk-ROM ABI toward the main BIOS. It replaces
the folded-in placement (the IDE class service linked into the
main BIOS image, classes registered by POST itself), which
diverged from the genuine layout — on the genuine machine the
fixed-disk INT 1Bh classes live in the D8000h option ROM, not
in the main BIOS (`../bios/boot-sequence.md` section 0). The
INT 1Bh service semantics the ROM provides are specified in
[`../bios/spec-1b-ide.md`](../bios/spec-1b-ide.md) and do not
change with the move.

## Scope

This sheet decides:

- where the IDE ROM lives (window, segment, size) and the
  form of its image file;
- the ROM header and entry-table layout;
- the install / initialise / boot / service entry contracts
  between the main BIOS (POST and the INT 1Bh router) and the
  ROM;
- the POST interaction order this design requires of the main
  BIOS, including the D8000h window gate-in, and the
  boot-attempt order;
- the POST boot-display consequence (no IDE device line);
- the build and packaging delta (a standalone image target,
  and bank 3 of the firmware container).

It does not decide the service's per-function behaviour
(companion sheet), the SASI ROM (specified separately), the
SCSI ROM (still unspecified, see [`README.md`](README.md)),
or the PCI ROM.

## Evidence base and provenance

- **Genuine layout** — the genuine ROM set on hand
  (`../bios/boot-sequence.md` section 0) includes an 8 KiB
  IDE option ROM; the genuine fixed-disk classes live in the
  D8000h option ROM, not the main BIOS. The genuine main
  BIOS's call contract toward that ROM has not been measured
  (see the open list).
- **Fork loader / device model** — the fork's memory model
  (hw/i386/pc98-mem.c): loads the IDE image into bank 3 of
  the firmware container, maps it at D8000h, and gates its
  visibility per machine family (below). These are the
  mechanics the design must work within; no fork change is
  required or assumed.
- **Bundle ROM / bundle BIOS** — the fork's bundled free
  firmware sources (roms/pc98bios/ide.S and bios.S): an
  independent implementation of the same private disk-ROM
  ABI, and the main-BIOS side that calls it. The entry
  offsets and calling conventions below agree with it.
- **NP21W** — NP21W exposes an IDE option-ROM image at
  D8000h by default, with an 8 KiB image
  (`../bios/spec-1b-ide.md`, NP21W reference observations).

Statements resting on the project's own measurements are
tagged as such. Anything no source establishes is marked
UNVERIFIED and collected at the end.

## Placement

- The ROM is the **on-board fixed-disk option ROM at
  segment D800h**, in the window **D8000h–D9FFFh (8 KiB)**.
- The window is **selected and gated**, unlike the C-Bus
  SASI window. The fork's model, which the design follows:
  - On non-PCI machines (the fork's pc9801), the window
    shows the IDE ROM **from reset** (window selector at
    its IDE value, ROM gate open).
  - On PCI machines (the fork's pc9821), the window starts
    **gated off**; a write to **port 53Dh with bit 4 set**
    opens the gate, and the window selector (port 63Ch) at
    its reset value then shows the IDE ROM. The same
    gate-in transition also opens the C-Bus ROM gate on
    those machines (the SASI ROM's visibility follows the
    same write).
  - The gate-in transition on PCI machines also makes the
    fork refresh a set of BIOS work-area cells from its own
    model of the firmware environment (among them the low
    nibble of 055Dh, the 05BAh probe byte, and the 0457h
    geometry-class byte). POST therefore performs the
    gate-in **before** its own publications of those cells,
    and the ROMs' publications (initialise, below) come
    later still, so the final state of every cell is the
    publishing firmware's own. The 0457h class byte is the
    one cell whose ITF-published value the refresh
    supersedes on PCI machines when a disk is attached;
    nothing in this project consumes that byte (this ROM
    works from IDENTIFY geometry, not geometry classes).
- POST does **not** write the window selector (port 63Ch):
  this POST has no PCI-ROM phase that selects the window
  away, so the reset value — which selects the IDE ROM on
  both machine families — is still in force at the
  option-ROM phase. A future phase that selects the window
  for another ROM must re-select the IDE ROM before the
  install calls.
- The ROM is **not part of the main BIOS image**: nothing of
  it lives in the E8000h–FFFFFh region, and the main BIOS
  no longer contains an IDE class service. It is, however,
  carried in **bank 3 of the firmware container** (see
  Image form), the container slot the fork's loader
  reserves for it.

## Image form

- File name **`pc98ide.bin`**, exactly **8 KiB**, bytes
  beyond the linked content filled with FFh (the fork's
  loader reads the split file at exactly this size).
- **Bank form**: bank 3 of the container
  (`pc98bank3.bin`, and with it the bank set the launcher
  loads) carries the **same 8 KiB image at its head**; the
  rest of the bank stays blank under the container's
  checksum convention. The fork's loader prefers the bank
  form when both are present, so the two forms must agree
  byte for byte over the first 8 KiB — the build composes
  both from the one linked image.
- **No NP21W prefix form**: NP21W has no external IDE-ROM
  file route (its IDE BIOS is internal to its ROM set /
  HLE); the 8 KiB split file at D8000h is the placement
  NP21W itself models. Unlike the SASI ROM there is no
  second file name.

## Header and entry table

The first 40h bytes are a table of **independent three-byte
entries**, the same disk-ROM ABI shape as the SASI ROM
(`spec-sasi-rom.md`), so any single entry can be patched or
called without disturbing its neighbours:

| Offset | Content |
|---|---|
| 00h | far-return stub (CBh 90h 90h) |
| 03h | far-return stub |
| 06h | far-return stub |
| 09h | signature **55h AAh**, then byte **2Ah** |
| 0Ch | **install entry** (jump to the install body) |
| 0Fh | **initialise entry** (jump to the initialise body) |
| 12h | far-return stub |
| 15h | **boot entry** (jump to the boot body) |
| 18h | **INT 1Bh service entry** (jump to the service body) |
| 1Bh–3Fh | far-return stubs |
| 40h | entry bodies and the rest of the ROM |

- The signature is the **word AA55h at offset 09h**; that is
  what POST's presence test checks (with DS = D800h). The
  table does not start with a signature, so the generic
  C0000h-upward signature scan of `../memory-map.md` does
  not apply; POST probes the fixed D800h segment instead.
- The byte at 0Ah is **2Ah**, the value the bundle ROM
  carries. Its semantics are UNVERIFIED (see the open
  list); the image carries 2Ah.

## Entry contracts

All entries are far-called and far-return. DS is 0000h at
every call (the main BIOS's work-area segment).

### Install (+0Ch)

- Input: BX = offset of POST's one-byte **report cell**
  (the project fixes it at **0000:04D8h**, `../memory-map.md`).
- The ROM writes its report byte **D8h** to [BX] (project
  contract: the byte is the ROM's segment high byte; the
  reference POST passes the same cell offset, and the
  reference ROM fills a dispatch template there instead —
  this project has no consumer for a template, so the cell
  carries the one-byte report, as with the SASI ROM's D9h).
- The ROM **claims the fixed-disk classes 0 and 8** in the
  registration table at 0000:04B0h, but only while they are
  still unclaimed: if a class cell is still empty, it
  publishes its own segment (D800h) there. Which provider
  owns the classes is decided purely by POST's call order
  (below): the SASI ROM's install runs first, so with both
  ROMs present the IDE ROM claims nothing.
- Representation note (project contract): this project's
  table holds one **16-bit segment word per class**
  (genuine-measured; `../bios/spec-1b-ide.md`,
  `../bios/bios-functions.md`). The reference ROMs publish a
  segment high byte into a byte table instead. The claiming
  semantics — first claim wins, one owner per class — are
  the contract; the cell representation is the project's
  own.

### Initialise (+0Fh)

- **Probes both primary-channel units** (the enumeration of
  `../bios/spec-1b-ide.md`: channel select via 0432h,
  device/head unit bit 4, IDENTIFY DEVICE, bounded waits).
- **Publishes the geometry caches** at **0000:05F0h**
  (cylinders), **05F2h** (heads), **05F4h** (sectors) for
  unit 0 and **05E6h/05E8h/05EAh** for unit 1 from each
  probe's IDENTIFY data; when no disk answers, it writes
  zeros. The caches are this ROM's own publication and are
  refreshed regardless of class ownership.
- **Publishes DISK_EQUIP bit 8** (the word at 055Ch; bit 0
  of the dense fixed-disk bitmap at 055Dh,
  `../bios/spec-1b-ide.md`) **only while this ROM owns
  classes 0/8** (ownership test: the class 0 cell holds
  D800h). As owner it clears exactly its own bit first,
  then sets it when the probe found the disk — a
  read-modify-write that touches no other bit, so a
  co-resident provider's publication is never erased. As
  non-owner it publishes nothing in 055Dh.
- Installs **no interrupt handler**: the service is polled
  PIO (companion sheet). The reference ROM additionally
  takes ownership of the fixed-disk interrupt vector at
  initialise; this project's service never uses ATA
  interrupts, and no consumer-visible effect of that
  ownership has been measured (open list).

### Boot (+15h)

- No input registers. The entry **far-returns at once**
  unless initialise's probe found the primary master (the
  geometry cache is non-zero): POST may call it whenever
  the ROM is present, and the menu policies gate the call
  itself (below). The gate is the ROM's own probe result,
  not the shared 055Dh bit, which under the publication
  rule may belong to another provider.
- For a found disk: reads the first **1024 bytes** (LBA 0
  and LBA 1) through the ROM's own transfer code into
  **1FC0:0000**, checks the **"IPL1"** signature at +04h,
  publishes the boot-device byte **[0584h] = 80h**, and
  transfers control to **1FC0:0000** with **DS = 0000h,
  BP = 0000h, IF = 1** (the companion sheet's measured
  entry state). On success the entry does not return; on
  any failure (read error, signature mismatch) it
  far-returns to POST with [0584h] unchanged.
- The ROM prints nothing on the boot screen, and neither
  does POST print any IDE device information (see POST
  interaction, Display).

### Service (+18h)

- The direct disk-ROM entry the INT 1Bh router far-calls
  for classes this ROM claimed. BP addresses the project's
  saved-register frame at SS:BP (ES +00, DS +02, BP +04,
  DI +06, SI +08, DX +0A, CX +0C, BX +0E, AX +10, then the
  caller's IP +12, CS +14, FLAGS +16) — the frame the
  project's router builds (`src/bios/int1b.c`,
  `struct saved_regs` in `src/bios/bios.h`; the same frame
  the FD class entry is written against). Function set,
  result codes and the frame's return conventions are the
  companion sheet's subject and are unchanged by the move.
  In particular the service runs on the caller's stack
  under the router's stack budget (companion sheet;
  `../bios/bios-functions.md`, INT 1Bh stack contract).
- INITIALIZE (AH = 03h) re-runs the initialise probe and
  republication (bit — owner only — and cache), as the
  companion sheet's contract states.

## POST interaction (main-BIOS side)

This design requires the following of POST; the boot
sequence sheet gains these as deltas when the implementation
lands.

- **Gate-in first**: the option-ROM phase opens with the
  port 53Dh gate-in (read-modify-write setting bit 4,
  preserving the other bits — bit 1, the writable
  BIOS-copy gate, stays clear). On non-PCI machines the
  gate is already open and the write changes nothing.
- **Presence**: POST tests the AA55h word at D800:0009
  before each IDE step. Absent → the step is skipped and
  POST is otherwise identical in behaviour; in particular
  POST registers no IDE classes itself anymore, so with
  the ROM absent the fixed-disk classes stay unregistered
  and the boot falls through FD → BASIC.
- **Install order**: the SASI **install** entry runs
  **before the IDE ROM's install**, so a present SASI
  board claims classes 0 and 8 first. The IDE install
  runs before the FD class registration.
- **Initialise order**: the IDE **initialise** runs where
  the folded IDE slice ran (after the FD registration);
  the SASI **initialise** runs **after** it (the reference
  POST order, retained from the SASI sheet).
- **Boot attempts** (auto policy): FD first, then the IDE
  **boot entry**, then the SASI boot entry with AL = 0Ah
  and, if it returns, AL = 0Bh, then the SCSI board
  (unspecified), then the BASIC fallback. The ITF
  boot-menu policies keep their meanings: FD-only
  suppresses the IDE and SASI attempts; IDE-only
  suppresses the FD and SASI attempts (and runs the IDE
  boot entry alone).
- **Display**: POST prints **no IDE device information**
  at boot — the DISK_EQUIP row's IDE status segment, the
  verbose detail row's IDE geometry segment, and the
  boot-outcome row's IDE segment are all removed (owner's
  decision, 2026-12-10: a disk's own information is its
  ROM's business, and this ROM prints none either). The
  boot-order row, which names the sequence POST itself
  attempts, is POST's own display and stays.

## Build and packaging delta

- A new standalone image target, built from the ROM's own
  source module — not linked into the BIOS or ITF images:
  **`pc98ide.bin`** (8 KiB), collected into `build/roms/`
  alongside the bank set (the collection list in
  `tools/dev.py` grows by this name).
- `src/pack.py` composes **bank 3** from the same linked
  image (its first 8 KiB at the bank's head) instead of
  leaving the bank blank, and writes the split
  `pc98ide.bin` next to the other split files.
- The main BIOS image loses the folded IDE service
  (`src/bios/ide.c`): POST's class registration, the
  DISK_EQUIP publication, the geometry hand-off to the
  verbose screen, and the IPL attempt all leave the BIOS;
  the INT 1Bh router and the FD class entry are unchanged
  except that the shared F800:0018h entry no longer routes
  classes 0/8 (they now name D800h in the table).
- No change to the fork or NP21W: the fork already loads a
  separate IDE ROM in exactly this shape, and NP21W models
  the same placement.

## Open SPEC measurements (UNVERIFIED)

- **The 2Ah byte at +0Ah** — value fixed by the bundle
  model; its semantics, and whether any consumer validates
  it, are UNVERIFIED.
- **Genuine main-BIOS call order and report cell** for the
  IDE ROM (install before/after other ROMs, the 04D8h
  cell): bundle-modelled only; the genuine set on hand has
  the ROM but no genuine measurement of the calls exists.
- **Genuine geometry-cache publication**: the 05F0h cache
  is the project's cell (the companion sheet's target
  text); whether genuine firmware publishes the primary
  geometry there is UNVERIFIED.
- **The report byte D8h** is a project choice (the
  segment-high-byte identity); the reference ROM's
  four-byte template at the cell is not reproduced, as
  this project has no consumer for it.
- **Interrupt-vector ownership at initialise**: the
  reference ROM owns the fixed-disk interrupt vector;
  this ROM installs no handler (polled service). Whether
  any consumer observes the vector is UNVERIFIED.
- **Mixed IDE + SASI ownership**: the claiming contract
  gives classes 0/8 to one ROM only. How genuine systems
  number fixed-disk units when both an IDE device and a
  SASI board are present is UNVERIFIED (carried from
  `spec-sasi-rom.md`); the project's rule is the dense
  publication rule of the companion sheet.
- **DISK_RESULT overlap**: this service publishes no
  per-call DISK_RESULT set — the 0564h + unit×8 publication
  is the FD class's contract, not a fixed-disk one
  (carried from `spec-sasi-rom.md`). Whether anything
  expects such a publication from the IDE class remains
  UNVERIFIED; nothing is written there, as before the move.
- **Upper bank content on PCI machines**: the fork
  windows the whole of bank 3 at D8000h on PCI machines;
  this design fills only the first 8 KiB and leaves the
  rest blank. No consumer in scope reads the upper span;
  what genuine PCI-era firmware keeps there is UNVERIFIED.

Reference sources may establish interfaces and observable
contracts only; no reference code or byte sequences may be
copied into this repository or shipped ROMs. The entry-table
bytes above are the ABI the source models publish, not a
transcription of either implementation's code.
