# Spec: FD IPL stage — floppy boot (FDD generation delta)

Stage sheet for the FDD generation delta. The M0 target is
the FDD-less original model (kaz, 2026-12-03;
`minimal-boot.md` §6), so the FD boot specified in
`boot-sequence.md` I-3 is a contract for this stage, not for
M0. This sheet collects that stage's contract in one place:
the IPL load, the entry state, the boot-device publication,
the fall-through, and the INT 1Bh surface the stage must
register. It states spec-level facts only, from the sources
named in each section; anything those sources could not
settle is marked UNVERIFIED, never guessed.

## Scope

- **In scope:** the floppy-disk IPL boot — the main BIOS's
  own final boot stage in this generation delta — and the
  INT 1Bh floppy class registration that arrives with it.
- **Out of scope — fixed-disk boot is a separate disk-firmware
  stage.** The disk-class driver may be a bank/module in the
  system firmware ROM (on-board IDE) or an add-in ROM (SASI/
  SCSI); emulator packaging as a separate image does not
  settle the physical arrangement. The main BIOS boot flow
  selects and hands control to the registered fixed-disk
  path; this sheet does not specify that driver's IPL. The
  fixed-disk IPL entry state measured in
  `boot-sequence.md` II-A belongs to that separate-bank
  path and is recorded there. The absence of an HDD boot
  from this sheet is therefore a boundary, not a gap:
  HDD/option-ROM boot belongs to the separate-bank work
  (`spec/option-rom/`), not to the main-BIOS stage specified
  here.
- Also out of scope: the post-IPL continuation service
  (E800:0002 hand-back, `boot-sequence.md` II-B) and the
  setup branch; both are specified where they stand.

## Boot-device selection

- Base form (original generation): the floppy is the one
  boot device class; configuration is by physical DIP
  switches (`boot-sequence.md` I-3).
- Later generations: the boot order is governed by the
  memory switch — MSW5's upper nibble selects the sequence;
  the factory default is floppy first, then fixed disk
  (`boot-sequence.md` II-A, memory-switch spec §2.2). The
  fixed-disk leg of that sequence is the separate-bank
  handover of the scope note above.
- If the IPL sector cannot be read, the boot falls through
  to ROM BASIC (§ Fall-through).

## IPL load contract

Measured on the genuine set in two medium classes
(`boot-sequence.md` I-3 / II-A):

- **The reference firmware loaded 512 bytes to physical 1FE00h**, read as whole
  sectors starting at cylinder 0, head 0, sector 1. The two
  measured classes are a 128-byte-sector class (NP2kai) and
  a raw 2HD image in the fork (presented as N=3, 1024-byte
  sectors); the load size and address are the same in both.
  The 512-byte size is fixed by the sentinels: the byte at
  image offset 510 is present at load+1FEh, the one at
  offset 1022 is absent at load+3FEh.
  Clean BIOS deliberately extends this measurement for compatibility:
  load whole sectors until at least 512 bytes are present at 1FE00h.
  For N=3 this retains all 1024 bytes through 201FFh because some
  loaders use filenames in the second half of the boot sector.
- **There is no signature or bootability check** on the
  loaded bytes: a medium class succeeds iff its sectors
  read. A readable data disk is entered, not rejected.
- NP21W's built-in-BIOS model states a different rule (a
  default class loading up to 1 KiB at 1FC00h). No genuine
  FD measurement supports a 1FC00h FD load — the measured
  1FC00h entry is the fixed-disk class — so per the
  project's source hierarchy the measured rule above is
  the entry address contract and the model's form is a model-only
  discrepancy (`boot-sequence.md` I-3).

## IPL entry contract

Measured genuine entry state, later generation,
128-byte-sector class (register-snapshot probe IPL on
NP2kai + the genuine set; the VX and 9821 model settings
gave identical results; `boot-sequence.md` II-A):

| Register / cell | Value |
|---|---|
| CS:IP | 1FE0:0000 |
| DS | 0000 |
| ES | 0000 |
| SS | DF00 |
| SP | 00FA |
| AX | 0000 |
| BX | 04E0 |
| CX | 0000 |
| DX | 0672 |
| SI | 0000 |
| DI | 0000 |
| BP | 0000 |
| IF | 1 |

Contract vs recorded-only, per `boot-sequence.md` I-3/II-A:
the **contracted** fields are the load (§ IPL load), entry
CS = 1FE0h, DS = 0000 (work-area reads at DS-relative
offsets must hit segment 0), BP = 0000, IF = 1, and the
boot-device publication below. BX and DX are consistent
across runs but are BIOS-internal leftovers, and SS is the
genuine BIOS's internal stack segment: all three are
**recorded, never asserted**. The second measured class
(2HD in the fork) shares the contracted core and differs
in the leftovers (ES = SI = 1FE0h, SS:SP = 0030:00DE,
AX = 0090h, BX = 0200h, CX = 0300h, DX = 0001h,
DI = 055Ch; `boot-sequence.md` II-A).

**Clean BIOS hand-off stack (implementation record,
2026-12-19).** `fd_jump_ipl_ow` now loads `SS:SP =
0030:00DE` (physical `03DEh`) before its `STI`/far jump,
matching the measured 2HD entry stack. POST still runs on
its `0030:FFFE` stack until the hand-off; re-seating the
stack here keeps the IPL's inherited stack out of segment
`1000h` (`10000h`–`102FFh`), where boot loaders load code
and issue `INT 1Bh` calls. Without this, the BIOS stack
frame descended from `102ACh` and overwrote loaded loader
bytes at `1028Ch`–`102ABh`, causing corrupted loaders to
jump into garbage and hang in the BIOS keyboard wait.

## Boot-device publication

- The boot-device byte is published at **0000:0584 before
  the jump** to the IPL. In the measured 2HD case the byte
  is 90h (and [0500] = 03h, recorded). At rest after a
  no-disk boot the cell reads 00h (no disk boot;
  `boot-sequence.md` II-A).
- The IPL and its loaders read [0584h] to learn what they
  were booted from; a hand-off that leaves the cell wrong
  (or DS nonzero) sends the loader down the wrong device
  path.

## Fall-through

- If the IPL sector cannot be read (no disk, drive not
  ready, read error), the boot falls through to ROM BASIC.
  There is no retry-forever behaviour and no error halt in
  the base form (`boot-sequence.md` I-3).
- The testable contract is the bounded time: the machine
  must reach the BASIC fallback within the same bound as a
  no-disk boot (case MB-4a). The exact genuine-side timeout
  is UNVERIFIED.

## The INT 1Bh surface of this stage

- The IPL load itself is a POST-internal read, **not** an
  INT 1Bh call: no caller exists at that point.
- With this stage, the FD class is registered in the
  boot-device registration table (0000:04B0), and INT 1Bh
  then serves the genuine floppy command set. The genuine
  FD command nibbles are **{0, 1, 2, 3, 4, 5, 6, 7, A, D,
  E}**; nibbles {8, 9, B, C, F} are errors on the genuine
  side too (census phase 3 §2.4; `spec-1b-01.md`).
- The members with their own pair sheets: VERIFY (nibble 1;
  `spec-1b-01.md`, `spec-1b-21.md`, `spec-1b-31.md`) and
  diagnostic READ (nibble 2; `spec-1b-52.md`) — the two
  commands the fork's free handler omits. READ (nibble 6)
  is the data path IPL-loaded programs use after boot.
- Current status in this tree: the INT 1Bh router registers
  no class in the minimal image, so every INT 1Bh call
  returns with CF set (`src/bios/int1b.c` header). The class
  registration lands with this stage.


## The IPL's stack — a handler-side constraint

Measured 2026-12-05 (fork, NEC MS-DOS 3.3D disk 1,
`DOS33D_1.D88`; the IPL disassembled and a live boot
captured): the DOS IPL runs its INT 1Bh calls on a shallow
stack of its own — **SS = 0000, SP = 028Ah** — and keeps
live data immediately below it: its load-parameter table
at **0000:0200h–0207h** (the next read's DX and BX values
and the running buffer size, written before the first
INT 1Bh READ and read back after it) and its retry counter
at **0000:0208h**. A handler that consumes caller stack
below roughly 0209h overwrites the table and corrupts the
loader's next request. The genuine handler's footprint
stays within the pushed frame; this implementation's
first FD class did not (its router + C handler descended
to SP = 01E4h, overwriting the table words at 0202h/0204h
with stack debris — the IPL's second READ then went out
with DX = 0400h, BX = 0400h and the boot looped on the
correctly-reported no-such-sector error).

The rule this stage originally carried -- run the handler
on a BIOS-owned stack and copy the frame across -- was
itself the defect's second act (measured 2026-12-09): as
implemented, the switch landed at SS:SP = 0030:00FE,
inside the IVT page, and the FD chain's working depth
(reaching 0358h) overwrote vectors D6h-DFh on every call,
which is what killed FreeDOS98's keyboard (its INT DCh
lives there; see bios-functions.md, INT 1Bh "Stack
contract"). To keep caller stack usage bounded regardless
of C compiler frame growth (including multi-sector reads),
`fd_entry` switches `SS:SP` to the shared BIOS stack at
`0A1C0:0400h` (physical `A1C00h..A1FFFh`, outside the
`0300h-03FFh` IVT page; the same stack serves FD, IDE, SASI
and INT 1Fh) when not already on it, leaving only the
30-byte entry/far-call frame on the caller's stack. The
whole service, CPU interrupt frame included, stays well
above 0209h on this geometry -- at most 129 bytes, and
30 bytes on the caller's stack with the `0A1C0:0400h` switch --
so the table and the retry counter survive untouched. Cases
CORE-FD-SHALLOW-STACK and CORE-INT1B-CALLER-STACK pin the
behaviour: a READ issued at SS:SP = 0000:028Ah must leave
the words at 0200h-0208h untouched.

## Test side

All cases are registered `deferred` to this stage in
`tests/cases.json` (reasons there):

- MB-3a — FD IPL hand-off state, later-generation
  configuration (asserted contract core).
- MB-3b — the same, original-generation configuration
  (record-only; the generation's entry state is UNVERIFIED).
- MB-4a — unreadable FD falls through to BASIC within the
  bounded time.
- MB-4b — a bootable FD suppresses the BASIC fallback.
- CORE-IPL-HANDOFF — the contracted core on the bare CPU
  core (full 1024-byte N=3 load, CS/DS/BP/IF, [0584h]).
- CORE-FD-IPL-SNAPSHOT — record-only full entry-state
  snapshot (the table above, leftovers included, asserted
  against nothing).
- CORE-FD-VERIFY / CORE-FD-DIAGREAD — the INT 1Bh pair
  units of § The INT 1Bh surface, deferred with the class
  registration.
- CORE-FD-SHALLOW-STACK — a READ on the DOS IPL's stack
  layout leaves the parameter table at 0000:0200h intact
  (§ The IPL's stack).

Case specifications: `tests/minimal-boot.md` MB-3/MB-4.

## UNVERIFIED

- The original generation's IPL entry state beyond the
  DS = 0000 contract, and whether the original generation
  applies the same 512-byte / 1FE00h load rule
  (`boot-sequence.md` I-3, I-5: settling these needs an
  original-model firmware dump).
- The [0584h] boot-device byte's encoding beyond the
  measured FD case (90h) and the no-boot resting value
  (00h).
- The genuine fall-through timeout value (the bounded-time
  assertion is the contract; § Fall-through).
- VERIFY's buffer behaviour and the diagnostic READ's
  byte-level semantics (`spec-1b-01.md`,
  `spec-1b-52.md` UNVERIFIED sections).

## Status correction note (reverse audit, 2026-12-06)

The "Current status in this tree" statement under "The INT 1Bh
surface of this stage" above says the router registers no class in
the minimal image and every INT 1Bh call returns with CF set. At
main `d54ca4b` that no longer holds: POST registers classes 1, 3, 7
and 9 (`src/bios/post.c:190-193`), and the `src/bios/int1b.c` header
now describes the far-call discipline rather than an unregistered
router. The router code itself still matches this sheet's contract
(class = AL high nibble, table at 04B0h + 2*class, entry offset
18h, CF set in the stacked FLAGS word for an unregistered class).
The original statement is left in place as the record of the stage
it described; this note records the current tree state.
