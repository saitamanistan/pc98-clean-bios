# Boot sequence — specification

The boot path is the part of the firmware behaviour the call
census could not enumerate: nobody "calls" POST. This document
specifies it in the same style as the pair sheets — order,
addresses, values, register states, decision points — with the
parts that rest on thin evidence marked **UNVERIFIED** rather
than guessed.

**Generation structure (kaz, 2026-12-03).** Part I is the base
spec: the original PC-9801 (1982, the first model). Part II
records later generations — VM/VX, then 9821/ITF — as deltas
against that base, in clearly separated sections. The
generations are not blended: a fact measured on a later ROM is
filed under its generation, never presented as an original-model
fact.

Clean-room rule, as everywhere in this tree: reference behaviour
is consulted only to establish the specification. No
implementation is transcribed from the genuine ROM or from
NP21W.

## 0. Evidence inventory

Genuine ROM material actually on hand (local verification only;
never committed):

- **One** genuine firmware set: BIOS 96 KiB (physical
  E8000h–FFFFFh), ITF 32 KiB, IDE option ROM 8 KiB, BASIC
  32 KiB, font ROM. It is the set NP2kai is configured with on
  the reference VM (its config selects pc_model = VX) and the
  set the qemu-pc98 fork loads as its pc9821 firmware. It
  belongs to the **VX/9821 generation**.
- **No dump of the original PC-9801 is on hand** (nor of the
  VM). Part I therefore rests on NP21W's model of the family
  plus the published architecture, and every statement that
  would need the original's dump to confirm is marked
  UNVERIFIED.
- NP21W's core models are VF / VM / VX / 9821 / Epson
  (pccore.h): even there, the 1982 original is not a distinct
  core model. Its built-in BIOS (`bios/*.c`) and its firmware
  sources (`romimage/`) are used as the family map, the same
  role they played in census phase 3.
- Measurements already on record and reused here: the
  register-snapshot IPL probe and the E800 hand-back trace
  (fork + genuine set, and NP2kai + genuine set), the census
  phase-3 post-POST RAM capture, and the memory-switch spec's
  setup-screen session. New measurements for this document
  (2026-12-03): a no-media genuine boot's screen progression
  and resting state, and the reset-vector contents read from
  the dump itself.

---

# Part I — Original PC-9801 (1982): the base boot sequence

## I-1. Reset

- The 8086 architectural reset state applies: execution begins
  at physical **FFFF0h** (CS:IP = FFFF:0000). The firmware ROM
  occupies the top of the 1 MiB space, and the reset jump there
  enters the BIOS POST. [architecture]
- The ROM-internal entry offset the jump lands on is
  **UNVERIFIED** (no dump on hand).

## I-2. POST — steps in order

The family base form, in order. The step set and its order are
the family's as modelled by NP21W and as observable at the
boundaries on later generations; the original's internal order
is **UNVERIFIED** in detail (no dump).

1. CPU brought to a known state; a temporary stack is
   established.
2. **Memory sizing**: conventional memory is checked and
   counted. The size is published in the BIOS work area
   (segment 0000h, the 0400h block — the family's system
   common area). The exact cell layout the original uses for
   the published size is **UNVERIFIED**; on later models the
   word at 0401h (NP21W name: MEMB_EXPMMSZ) carries a memory
   size in 128-KiB units (see II-A).
3. **Interrupt vectors installed** in the IVT (0000:0000). The
   BIOS service set of the family — INT 18h (keyboard/display),
   19h, 1Ah, 1Bh (disk), 1Ch (timer), 1Eh (floppy parameter
   table pointer), 1Fh — is anchored here. The original's
   handler segments are **UNVERIFIED**.
4. **Work-area initialisation**: the system common area
   (0000:0400–06FF) receives its initial values — flags, device
   state, buffer heads. Which cells the original initialises
   beyond the family-common ones is **UNVERIFIED**.
5. **Device initialisation**: display (text GDC), keyboard,
   floppy controller.
6. POST's visible phase: the memory size is displayed.
   The original's exact POST screen form is **UNVERIFIED**.

## I-3. Boot-device selection and the IPL handover

Scope note (2026-12-03): the M0 target configuration is the
FDD-less original model (kaz's decision; `minimal-boot.md`
§6), so the FD boot specified in this section is the
contract for the later FDD-generation stage, not for M0.
M0's boot outcome is the BASIC fallback of §I-4.

- The base machine has **one boot device class: the floppy
  disk.** A fixed-disk boot does not exist in the base form;
  it arrives with later models and expansion interfaces
  (Part II). Configuration is by physical DIP switches; there
  is no firmware setup screen and no battery-backed switch
  store in the base model (both are later-generation features,
  II-A/II-B). [family evolution; dump-UNVERIFIED]
- IPL load: the first sector(s) of the floppy are read.
  Measured on the genuine set in two medium classes — a
  128-byte-sector class (NP2kai, II-A) and a raw 2HD image
  in the fork (E2; the fork FDC presents it as N=3,
  1024-byte sectors; measured 2026-12-03, II-A): the load
  is **512 bytes to physical 1FE00h** in both classes,
  read as whole sectors starting at cylinder 0, head 0,
  sector 1. There is no signature or bootability check on
  the loaded bytes: a class succeeds iff its sectors read.
  NP21W's built-in-BIOS model of the family FD boot read
  (`bios1b.c`, the boot read routine) states a different
  rule — a default class loading to 1FC00h up to 1 KiB,
  and the 128-byte-sector / FM class loading to 1FE00h,
  512 bytes. No genuine FD measurement supports a 1FC00h
  load; the measured 1FC00h entry is the fixed-disk class
  (II-A). Per the project's source hierarchy the genuine
  ROM governs where the two disagree, so the measured
  rule above is the contract and the model's 1 KiB form
  is recorded as a model-only discrepancy. Whether the
  original generation's BIOS applies the same rule is
  **UNVERIFIED**.
- IPL entry state: the contract shared by both measured
  FD classes (II-A) is **DS = 0000** — work-area reads at
  DS-relative offsets must hit segment 0 — **BP = 0000**,
  **IF = 1**, and the boot-device byte published at
  **0000:0584** before the jump. ES and the remaining
  general registers carry class-dependent BIOS-internal
  leftovers (the two measured classes differ in ES, SS:SP,
  AX, BX, CX, DX, SI and DI) and are not a contract. The
  original's entry state beyond the DS = 0000 contract is
  **UNVERIFIED**.
- If the IPL sector cannot be read (no disk, drive not ready,
  read error), the boot falls through to ROM BASIC (I-4).
  There is no retry-forever behaviour and no error halt in
  the base form.

## I-4. BASIC fallback

- With no bootable floppy, the BIOS enters the ROM BASIC
  (N88-BASIC(86)) through its BASIC-start path. The BASIC
  cold start asks for its file-buffer count — the
  **"How many files(0-15)?"** prompt — and then starts the
  interpreter. This prompt and flow are the BASIC's documented
  startup (the 1982 N88-BASIC(86) reference), and the identical
  flow was measured end-to-end on the later generation's ROM
  (II-A), where the same BASIC lineage is resident.
- The original's BASIC entry address and entry register state
  are **UNVERIFIED** (the later generation's measured entry is
  the E800:0000 service, II-B).

## I-5. What would settle Part I's UNVERIFIED items

A dump of the original model's firmware ROM. With it, the same
method as census phase 3 applies: boot it in the fork (or in
NP2kai), capture the post-POST megabyte, walk the reset jump
and the IPL path with the gdb stub, and re-measure every item
above. Until then Part I is a model-based base spec, and
implementations should treat its UNVERIFIED items as open.

---

# Part II — Later generations (deltas)

## II-A. VM/VX generation

Firmware layout and POST end state are **measured** on the
on-hand set (VX/9821 generation; the IVT below is from the
census phase-3 capture of the genuine set booted in the fork,
no disk attached).

### Layout

- BIOS: 96 KiB at physical E8000h–FFFFFh. The main handler
  segment is **FD80h**. Measured post-POST IVT:
  INT 18h → FD80:0ABD, 19h → FD80:1596, 1Ah → FD80:0680,
  1Bh → FD80:1A82, 1Ch → FD80:0500, 1Fh → FD80:0200,
  1Eh → E800:000A (a data pointer — the floppy parameter
  table — not code). INT 10h–17h and 1Dh point at stubs: the
  genuine BIOS provides no service on them (census phase 3).

### POST additions over the base form

- **Memory switches**: the battery-backed 8-byte store
  (MSW1–MSW8) is validated at POST (validity marker in the CG
  store) and published to the text-VRAM work copy at
  A3FE2h + 4n. Factory defaults `48 05 04 00 01 00 00 6E`.
  Full spec: the memory-switch specification.
- **DIP-switch read**: POST reads the physical DIP switches;
  a result byte is published at **0000:05C0** (measured 0xCE
  in the no-disk capture; the value is environment-dependent,
  the cell's role is the contract).
- **Extension-regime flag**: work-area byte **0000:0597** has
  bit 7 set on this machine class (measured 84h) — it selects
  the banked extension dispatch for INT 18h.
- **Memory size publication**: word at **0000:0401**
  (MEMB_EXPMMSZ) — measured 120 (= 15,360 KiB in 128-KiB
  units) on a 16 MiB machine in the no-disk capture.
- **A20 gate at the IPL handover**: POST's extended
  sizing opens the A20 gate and masks it again (port
  F6h = 03h) when the probe is done, so the IPL — and
  DOS beyond it — is always entered with the gate
  masked. The reference firmware's BIOS likewise undoes
  the ITF's A20 state before the IPL, its comment
  recording that the NEC BIOS enters the IPL with A20
  masked. The point is observable from DOS: HIMEM.SYS
  refuses to install when it finds the gate already
  open. [fork-BIOS; DOS-measured 2026-12-09]
- **Boot-device registration table** at **0000:04B0**: empty
  in the POST/BASIC state; entries are registered during the
  boot-device phase (its role is a boot-window one). Under
  DOS the INT 1Bh vector is taken over by the DOS kernel.

### Boot-device selection

- The order is **governed by the memory switch**: MSW5's
  upper nibble selects the boot-device sequence. The factory
  default (raw 0) is **floppy first, then fixed disk**
  (memory-switch spec §2.2, from the genuine setup screens
  and NP21W's setup definition table).
- A direct A/B re-measurement of the priority on the genuine
  set in the fork is currently blocked by a fork-hosting
  divergence (POST halts with ROM SUM ERROR when an IDE
  device is attached under the genuine set; the same set
  boots normally in NP2kai). This is recorded as a limitation,
  not as genuine behaviour — see the evidence notes.

### IPL entry states (measured)

Register-snapshot probe IPL, run on NP2kai + the genuine set;
the VX and 9821 model settings gave identical results.

| | FD boot | Fixed-disk boot |
|---|---|---|
| CS:IP | **1FE0:0000** | **1FC0:0000** |
| DS, ES | 0000, 0000 | 0000, 0000 |
| SP | 00FA | 00FA |
| AX, CX, SI, DI, BP | 0000 | 0000 |
| BX, DX | 04E0, 0672 | 04E0, 0672 |
| IF | 1 | 1 |

- The FD row is the measured case of a 128-byte-sector IPL,
  loading at 1FE0h. The fixed-disk row differs only in the
  load segment.
- A second FD class was measured on 2026-12-03 (E2: the
  genuine set in the fork; raw 2HD image, presented by the
  fork FDC as N=3 / 1024-byte sectors; identical across
  repeated runs): CS:IP = **1FE0:0000**, DS = 0000,
  **512 bytes loaded** (the sentinel planted at image
  offset 510 is present at load+1FEh; the one at offset
  1022 is absent at load+3FEh), [0584] = 90h,
  [0500] = 03h, IF = 1, BP = 0000. Class leftovers,
  recorded and not contracted: ES = SI = 1FE0h,
  SS:SP = 0030:00DE, AX = 0090h, BX = 0200h, CX = 0300h,
  DX = 0001h, DI = 055Ch. This measurement is what fixes
  the I-3 FD load rule at 512 bytes / 1FE00h for both
  measured classes, against the NP21W model's 1FC00h
  default-class rule.
- BX/DX are consistent across runs but are BIOS-internal
  leftovers, **not a contract**. SS was DF00 — the genuine
  BIOS's internal stack segment; it is not portable and not
  a contract.
- The boot-device byte is published at 0000:0584 before the
  jump (FD class byte 90h in the measured case).
- Fixed-disk class generally: the IPL is loaded at physical
  1FC00h (the IPL1 format). For SASI this was exercised in
  the IPL1 investigation (the first 1,024 bytes read to
  1FC00h, control passed there) — but the loading ROM there
  was the fork's SASI ROM, not a genuine one, so the SASI /
  SCSI **register** entry state is **UNVERIFIED**; only the
  load address is firm.

### Disk option ROM interaction (project delta, 2026-12-10)

The project's POST interacts with the separate IDE option
ROM (`../option-rom/spec-ide-rom.md`) in this order, as a
delta over the base sequence: the option-ROM phase opens
with the D8000h window gate-in (port 53Dh bit 4; already
open on non-PCI machines), then presence is the AA55h word
at D800:0009. The ROM's install entry (report cell
0000:04D8h) runs before the FD class registration and
claims INT 1Bh classes 0/8 while unclaimed (a SASI ROM's
install, when present, runs before it and claims first);
the ROM's initialise entry runs after the FD registration
and publishes the dense 055Dh unit bit and the geometry
cache at 05F0h (publication follows class ownership;
`spec-1b-ide.md`). The auto boot order is FD, then the IDE
ROM's boot entry (gated on the ROM's own probe), then the
SASI boot entry, then BASIC; the ITF menu policies FD-only
and IDE-only suppress the other devices' attempts. POST
prints no IDE device information in its boot display, and
neither does the ROM.

### BASIC fallback (measured)

- No bootable device → the BIOS's BASIC-start service enters
  the BASIC bank at **E800:0000** (the service first maps the
  bank into the F800 window and verifies the 32 KiB bank's
  byte sum ≡ 0 mod 256 — measured in the BASIC ROM project).
  The full service is specified in II-B.
- Resting state after a no-media boot (measured 2026-12-03,
  fork + genuine set): the screen shows the files prompt and
  the function-key guide row; the CPU rests in the BASIC
  front-end's key-wait loop (CS = F320h on this ROM set) with
  SS:SP = 0060:F7E4, DS = 0060, ES = 0000, IF = 1. Work area
  at rest: [0500] = 23h, [0584] = 00h (no disk boot),
  [0597] = 84h, [053C] (CRT_MODE) = 87h. Screen samples at
  1 s and 2 s after reset were still blank; the prompt was
  present at 4 s.
  The project's default display uses the dedicated 400-line CRT.
  Publish that selection in CRT_MODE bit 7 during POST so software
  can select its 400-line graphics path. `INT 18h AH=0Ah` preserves
  CRT_MODE bit 7 so DOS/applications calling `AH=0Ah` (e.g. `AL=00h`)
  do not accidentally clear the 400-line display indicator. The text
  width and row count remain independently configurable.
- POST's own visible phase: when POST halts, its display
  shows a CPU-mode line ("CPU MODE High") followed by a
  memory line ("MEMORY 640KB OK") before the halt reason —
  observed on the halted run of the evidence notes. In an
  uninterrupted boot the BASIC cold start clears the screen,
  so these lines are not part of the resting display.

## II-B. 9821 / ITF generation

### Reset and the ITF phase

- At reset the top window (F8000h) selects the **ITF bank**.
  Measured from the dump: the reset vector at FFFF0h is
  `far jmp F800:4000` — control enters the ITF at F800:4000.
  (The main BIOS bank's own FFFF0h content is
  `far jmp FD80:0000`, the main BIOS cold entry, for the case
  where that bank occupies the window.)
- The ITF phase runs first: CPU and early device state,
  memory sizing, the **boot key check** (II-B setup branch),
  memory-switch initialisation, and work-area seeding. It
  then pages the main BIOS bank into the top window and
  enters it at **FD80:0002**. FD80:0000 is the cold/reset
  entry; the +0002 entry is the post-ITF entry — re-entering
  through +0000 after the ITF phase would restart the
  machine, so the two are deliberately distinct.
  [hand-off addresses measured / firmware-compatibility
  design; the genuine ITF's internal step order beyond these
  boundaries is UNVERIFIED]
- The main BIOS POST then proceeds as in II-A and reaches
  boot-device selection.

### Setup branch point

- The branch is in the **ITF phase, before the main BIOS
  boot process**: the boot key check polls the keyboard
  during the ITF window, and **HELP held from power-on**
  enters the system setup program instead of the normal boot.
  (Measured on the genuine set in NP2kai during the
  memory-switch work: HELP — the host End key in that
  configuration — held from power-on opens the setup menu;
  leaving setup reboots the machine.) NP21W's ITF model has
  the same shape: key-check loops first, the setup program
  as the branch target, the normal process (including its
  memory check) after. The setup program itself is out of
  scope for this document.

### The E800:0000 / E800:0002 service — BASIC cold start and IPL hand-back

This is the continuation service a disk IPL far-returns to
when it has loaded a resident program, and the same code the
BIOS's BASIC-start service enters when no device boots. It is
**measured** (instruction-level plugin traces on the fork +
genuine set, plus the register-snapshot probes; the trace
record is the BASIC project's handover protocol note,
including its 2026-12-02 correction round). The fork's free
BIOS does not implement it — its E800:0002 is a BASIC
bank-switch thunk — which is the missing service the D88 IPL
investigation isolated.

**Entries.** The BASIC bank begins with two short jumps
(measured bytes EB 22 / EB 29):

- **E800:0000** — from the BIOS BASIC-start service (the
  no-boot-device path). Clears bit 0x40 of [0500].
- **E800:0002** — far return from a disk IPL that has loaded
  a resident program. Sets bit 0x20 of [0500].

**Resident-program marker.** Before returning, the IPL marks
its program by setting **bit 0x40 of 0000:0500** (and stores
the file-buffer count source byte at 0000:0501). The cold
start reads bit 0x40 to select the program-area base
(§ step 4). The returning IPL also sets DS = 0060 before the
far return in the measured specimen — but the service
establishes its own segments immediately, so this is not a
load-bearing part of the contract.

**Entry contract.** No general-register contract: the
measured entry registers are the caller's leftovers (AX in
particular was measured both 0000 and 0002 across runs and
must not be depended on). The contract is the [0500] flag
state above, plus a resident program loaded in memory when
bit 0x40 is set.

**Steps, in order.**

The following describes the observed reference layout. The experimental
clean-room implementation places internal data and stack in its existing
64 KiB symbol/string reservation immediately after the program segment when
at least 256 KiB is reported. Its current symbol and string objects are held
in the interpreter's internal data rather than a separate 64 KiB arena.
At 128 KiB it retains the old layout, whose overlap with low-address binary
loads remains unresolved. This placement and resident-service interaction
are still under evaluation.

1. Flag update per the entry point (above). Interrupts off,
   direction flag cleared.
2. Segments and stack established: **DS = SS = ES = 0060,
   SP = F000**, interrupts on.
3. **IVT[1Eh] := E800:000A** (the floppy parameter table
   pointer).
4. Work areas zeroed in segment 0060: 06A0h + 0C8h bytes and
   1400h + 1B2h bytes. Program-area base computed: segment
   1000h, or **1600h if [0500] bit 0x40** (resident program
   present); the base is stored at [1410]. File-buffer sizes
   derive from [0501] & 7: [1402] = [1404] =
   2000h + n·2000h. Stack cells are computed and stored
   ([06A2], [06AC] = F9FE, [06AA] = [06AC] − 200h — SP is
   reloaded from [06AA] — [06A8] = [06AA] − 400h;
   [140E] = SS; [1580]/[1582]/[06B2] derived).
5. The ROM block 0AB4h–0E11h (35Dh bytes: string block plus
   front-end code) is copied from the BASIC ROM into
   segment 0060 at the same offsets — the RAM-resident
   front end.
6. VRAM probe: write 12h to A000:0001 and read back; on
   mismatch, [157E] = 1.
7. **Vector-install routine**: the existing IVT[18h] is
   preserved; IVT[20h–FFh] are filled with a bare-IRET stub;
   IVT[C4h] (indexed dispatcher), IVT[C5h], and IVT[C6h]
   (default handler: AL = 21h → the interpreter error entry)
   are installed. Then the **registration scan**: each
   candidate segment — the ROM-resident F320 / F520 / F758 /
   F990 / FD20, and, gated on a presence check, the RAM
   segments 1000 / 1200 / 1400 — begins with a registration
   table:

   ```
   +00  word  count (low byte used)
   +02  word  reserved (0 in the measured specimen)
   +04  count × { word interrupt number, word handler offset }
   ```

   Every listed vector is installed into the IVT. This is
   how a resident program's own INT C6h handler (e.g. at
   1200:006E in the measured specimen) becomes the service
   entry the cold start then calls.

   A disk specimen contains `FFFFh` at +02 in its RAM
   registration table for INT C6h/C7h, rather than zero.
   The project accepts both values; genuine ROM behavior for
   this particular specimen remains UNVERIFIED.
   In a genuine ROM BASIC no-resident boot, INT B0h and B1h
   initially share a handler. Measured INT B1h calls with
   AX=0000h, 0100h, 0400h, 0490h and 5600h preserved AX and
   returned carry clear when entered with carry clear;
   disk-resident re-registration is separate.
8. Device initialisation through the internal INT 80h /
   82h / A0h vectors.
9. The identification string "Disk version" is printed.
10. **The handover** (four measured steps):
    a. **INT C6h with DI = 002D** ("start"), issued from
       inside the vector-install routine, through the
       resident program's registered handler. It returns
       **AL = file count**; AL = FFh means "no resident
       program" and diverts to the files-prompt path
       (step 11). Otherwise AL is stored at [0504].
    b. **INT B4h** with BP = [06A4]: the resident loader
       builds its FCB entries (28h bytes each, count + 1).
    c. **INT C6h with DI = 002E** (the load service): reads
       the system files and returns.
    d. **INT C6h with DI = 0000** (the execute service),
       issued from the interpreter's RUN routine: the
       loaded program runs under the interpreter, which
       keeps issuing INT C6h runtime services while it
       executes.
    The observed floppy specimen places `RUN "ORG"` in the
    command buffer pointed to by `0060:1406` after the load
    service. Executing that command is distinct from calling
    the resident service with unprepared file arguments.
11. **No-program path**: the files prompt
    ("How many files(0-15)?") is printed and the count is
    read; the interpreter starts with the file-buffer size
    the count selects. This is the resting state measured
    in II-A.

**Exit state.** The service does not return to its caller.
It ends either with the resident program running under the
interpreter, or with the interpreter at its files prompt.

**Open point.** The bytes at E800:000A are the floppy
parameter table (census phase 3). The handover trace also
decoded a short entry stub at the same address used by the
cold start's INT 1Eh re-entry; which role is primary is
**UNVERIFIED** and does not affect the contract above.

## II-C. VM/VX reset path in the language-level Unicorn probe

Probe date: 2026-12-05. Firmware set: the local NP2kai
configuration set to `pc_model = VX`, with `bios.rom` (98,304
bytes) and `itf.rom` (32,768 bytes). These sizes agree with the
firmware inventory in §0 and `models.md`. The probe maps the
96 KiB BIOS image at E8000h–FFFFFh, selects the ITF image in the
F8000h reset window, and begins at the reset vector FFFF:0000.
Before starting, the harness publishes [0501h] = 00h and
[05C0h] = CEh, the documented no-resident marker and the
measured DIP result for this setup. Device behavior is supplied
by the harness; this is not a hardware trace.

### Observed progress and current stop

| Stage | Observation | Status |
|---|---|---|
| Reset vector | Execution enters the ROM and reaches the ITF window. | Observed in Unicorn |
| Graphics GDC FIFO-data alias | Reads from 09A8h occur. The existing generic stub returns FFh; supplying 00h lets execution advance to text-GDC status polling. | Port role is specified in `io-map.md`; the required data sequence is UNVERIFIED |
| Text GDC status | With status fixed at 04h (FIFO empty), execution repeatedly reads 60h at F800:58BE. Fixed 00h moves it to a second repeated read at F800:5873. | Static status values do not complete display initialisation |
| CG window | A deliberately synthetic FIFO-drain experiment advanced to repeated reads from A9h at F800:58C2. | CG read protocol and returned data are UNVERIFIED in this probe |
| BASIC prompt / PRINT | No `Ok` prompt or BASIC program output was observed. | Not reached |

The changing poll location shows that a constant GDC status byte
is insufficient. The synthetic FIFO-drain experiment is diagnostic
only; its timing is not promoted to the device contract. The next
required measurements are the graphics-GDC data response, the text
GDC FIFO/status transitions during POST, and the CG-window data
source used before BASIC handoff. The current result identifies
missing harness behavior and does not establish that the genuine
firmware fails to boot.

---

## Evidence notes and limitations

- All "measured" statements about the later generations come
  from the single on-hand set (§0). Two different host
  environments (NP2kai, and the fork running the genuine set
  via `-L`) agree wherever both could observe the same fact.
- The ROM SUM ERROR halt: with the genuine set and an IDE
  device attached, the fork-hosted POST prints its CPU-mode
  and memory lines and halts with ROM SUM ERROR. The same
  set boots the same image in NP2kai. This is a fork-hosting
  divergence (already on record as a separate item), **not**
  genuine POST behaviour, and it is why the FD-vs-HDD
  priority was not re-measured A/B in the fork for II-A.
- Part I is intentionally thin where the evidence is thin.
  Its firm content is the family architecture and the
  decision structure (FD → BASIC); its UNVERIFIED list
  (I-5) is the shopping list for the day an original-model
  dump becomes available.

## Divergence note (reverse audit, 2026-12-06)

The in-tree POST's BASIC trampoline diverges from Part II-B above.
The genuine service maps the bank into the F800 window and verifies
the 32 KiB bank's byte sum = 0 mod 256, with no error halt in the
base form (Part I). The implementation instead pages the BASIC bank
with `outb(0x43F, 0xE4)`, verifies an 8-byte signature `"PC98BAS1"`
at bank offset 40h, performs no byte-sum check, and HLT-loops
forever on a mismatch (`src/bios/post.c:128-152`). The port-43Fh
paging and signature are project-original (the consumer contract
lives in `basic/STATUS.md`); the fork-specific paging is also the
root cause of the NP2kai no-boot analysed on 2026-12-06. Recorded
as a divergence: the genuine contract above is unchanged, and no
decision has been taken on the implementation.
