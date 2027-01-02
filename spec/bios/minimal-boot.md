# Minimal boot configuration — specification

The smallest BIOS this project will build first (milestone M0):
minimal POST, a text display, a keyboard, and the BASIC
fallback. (Scope revision, 2026-12-03: the M0 configuration
is the original model without a floppy drive — kaz's
decision — so M0 makes no boot-device attempt; the FD
attempt is deferred to the FDD generation delta, §6.)
Kaz's definition (2026-12-03):
the core is the display and the keyboard, plus a boot entry;
with no bootable disk the machine falls back to the in-tree
BASIC (`basic/`, complete with its REPL), so M0 boots to a
usable BASIC.

Target generation: the original PC-9801 (see `../models.md` §1).
Later generations are deltas on top of this set, not part of
it. The full boot order and POST sequence are specified in
`boot-sequence.md`; this sheet fixes only the minimal subset
and references that document for everything else. The
work-area field table is `../memory-map.md`'s; the port table is
`../io-map.md`'s; the per-function contracts are the census
material (`bios-call-census-phase3.md` §2.1 in the project
notes, summarised in `bios-functions.md`) and the existing
per-function sheets in this directory.

Clean-room rule, as everywhere in this repo: spec-level facts
only. Parts the sources do not settle are marked UNVERIFIED
and are never asserted by the paired tests
(`tests/minimal-boot.md`).

## 1. What the in-tree BASIC actually requires

The minimal set is anchored on the real consumer. `basic/`'s
machine layer (`basic/src/mdl_qemu.S`) shows exactly what the
BASIC depends on from the BIOS side:

- **Output is direct text-VRAM writes, not BIOS calls.** The
  BASIC writes character words at A000:cell*2 and attribute
  bytes at A000:2000h+cell*2 (attribute E1h), on an 80×25 text
  screen, and keeps its own cursor in private cells. So the
  BIOS-side display duty is to *leave the text screen running
  in that layout*: mode set, text VRAM initialised, display
  started, before the BASIC bank is entered.
- **Input is one BIOS call: INT 18h AH=00h** (keyboard read,
  wait; AL = ASCII code). It is only safe because the BASIC's
  cold start runs from its RAM copy with the BIOS bank paged
  back in — the handover in §6 must preserve that.
- **The cold-start handover surface** (`basic/STATUS.md`,
  "Resident-system handover"): entry through the BIOS
  trampoline, the entry-kind operation on work-area byte
  [0500h] bit 0x40 (boot-service entry clears it, disk-IPL
  entry sets it), the RAM-copy bootstrap, IVT[1Eh] =
  F800:000A, and the zeroed work areas the cold start expects.
  The minimal BIOS must provide this surface unmodified; the
  BASIC is not adapted to the BIOS, the BIOS meets the
  handover contract.

## 2. Minimal POST subset

In scope (each item is a requirement on the minimal POST;
ordering and the full sequence belong to `boot-sequence.md`):

| POST step | Why the minimal set needs it |
|---|---|
| Reset entry reaches the BIOS with a usable stack and segments | Everything below runs as C (plan §2); the entry itself is inline-asm territory |
| Conventional-memory sizing, published into the system common area | The BASIC and any IPL size themselves from it. The publishing cell is the one named in the TDB ch. 10 table (see `../memory-map.md`); this sheet does not assert its address |
| IVT installation for the vectors the minimal set serves | INT 18h (display+keyboard), INT 1Bh (the class router of §4), the keyboard interrupt handler (§4), and IVT[1Eh] = F800:000A for the BASIC handover |
| IVT completion for the rest of the BIOS range (00h–1Fh) | Every vector in the range that the minimal set does not serve still points at a safe stub in F800h (unserved slave-PIC hardware IRQ vectors 10h–17h point at the slave+master EOI + IRET stub so chained drivers such as DOS FDC `INT 13h` do not leave slave ISR latched; other unserved vectors point at the bare IRET stub): a genuine POST leaves no entry in its range at 0000:0000, and consumers read the table as published state (HIMEM.SYS 3.10's A20 detect compares IVT[00h..80h] against the memory at 1 MiB in an aliasing test; a zeroed window over the zeroed start of extended memory reads as A20-off even with the gate open — measured on the fork, 2026-12-09) |
| Work-area initialisation of the fields in §3 | The display/keyboard state and the boot flags below |
| Text display initialisation | The §3 display MUST calls, executed by POST directly: mode set, text VRAM clear, display start, cursor hidden at hand-over (§3 note) |
| Keyboard initialisation | The AH=03h sequence, executed by POST: controller initialised, key buffer head/count cells cleared |
| BASIC fallback | §6 (the M0 boot outcome; the boot-device attempt is deferred to the FDD generation) |

Explicitly out of the minimal POST:

- Memory-switch publication and the HELP-key setup branch
  (9821-generation concerns; `../models.md` §5).
- Option-ROM scan and the post-IPL continuation service
  (E800:0002 on the later generations) — deferred with
  `boot-sequence.md`; the minimal IPL path does not rely on
  it.
- Initialisation of every other device class: RS-232C,
  printer, cassette, calendar/timer services, fixed disks,
  additional floppy units beyond the boot unit.
- Kanji/KCG setup. On the original generation, level-1 kanji
  is an optional ROM board (`../models.md` §1); the minimal set
  is ANK-only.
- DIP-switch reading beyond what the boot attempt needs.
  The original generation's switch port contract is
  UNVERIFIED (`../models.md` §1); the minimal POST must not
  depend on it.

## 3. Work-area fields the minimal set depends on

Only fields with a cited source are listed; the full table is
`../memory-map.md`'s.

| Cell | Role in the minimal set | Source |
|---|---|---|
| [0500h] bit 0x40 | BASIC handover entry kind (boot-service vs disk-IPL) | `basic/STATUS.md` handover section |
| [0522h]/[0524h] region | Key buffer head/count cells, cleared by keyboard init (AH=03h) | census phase 3 §2.1 |
| [053Ch] (CRT_MODE) | Display mode state the INT 18h display functions maintain; bit 3 is the KCG access mode (out of minimal scope, but the cell itself is in scope) | census phase 3 §2.1; `spec-18-1b.md` |
| [0584h] (BOOT_DEVICE) | Records which device the IPL was loaded from; IPL-loaded software reads it. In M0 no IPL is loaded and the cell stays 00h (§6) | the IPL-entry investigation in the project notes |
| [0597h] bit 7 | INT 18h dispatch-regime selector on the genuine ROM (banked extension regime vs main table). The minimal set implements the main-table regime; whether the minimal BIOS publishes this byte the same way is UNVERIFIED | census phase 3 §2.1 |

## 4. Display subset (INT 18h)

From the genuine main table (census phase 3 §2.1). All listed
functions are provided on the genuine ROM and classified "ok"
in the census (implemented and conforming in the current free
BIOS) unless noted.

MUST — required for a usable text screen and by §1:

| AH | Function | Note |
|---|---|---|
| 0Ah | CRT mode set | POST applies it to leave the 80×25 text mode the BASIC's layout assumes |
| 0Ch | Text display start | Display must be started before the BASIC handover |
| 16h | Text VRAM initialize | The clear the BASIC's first screen relies on |
| 11h | Cursor display start | The consumer-side switch: POST hands over with the cursor hidden (§3 note), and the BASIC prompt — like DOS's console — turns it on through this call |
| 13h | Cursor position set | POST leaves the hardware cursor at the home position; the in-tree BASIC tracks its own cursor cells and does not call this, but the minimal BIOS surface includes it — it is part of what a usable screen means for any other consumer (an IPL, a future DOS) |

Cursor hand-off note (measured 2026-12-09): POST leaves the
text cursor HIDDEN. The stock firmware's POST clears its
cursor-visibility state before applying the cursor form
("initially hidden until AH=11h" — the fork's bundled-BIOS
source, POST display init and its `gdc_cursor_form`: AH=11h
sets the visibility bit, AH=12h clears it, and the AH=0Ah
mode set re-applies the form through the same flag, so the
hidden state survives mode sets). A consumer that wants a
cursor asks with AH=11h itself; a program that never asks
inherits no cursor. Fork measurement: with POST handing
over cursor-on, a game that makes no cursor call at all
showed a blinking text cursor over its own screen; with
the hidden hand-off it does not. Our POST therefore
publishes the cursor-on flag ([053Eh]) clear and applies
CSRFORM with DC=0, and the in-tree BASIC requests the
cursor in its console initialisation (INT 18h AH=11h in
`basic/src/mdl_qemu.c:mdl_init`, ahead of the files prompt
and the Ok prompt).

SHOULD — in the minimal surface, not load-bearing for M0:

| AH | Function | Note |
|---|---|---|
| 0Bh | CRT mode sense | Test observability (the paired tests read state through it where possible) |
| 0Eh | Display area set (single) | The default single area; POST's own setup path |
| 10h | Cursor type set | POST default |
| 0Dh | Text display stop | Counterpart of 0Ch; no minimal consumer |

OUT — explicitly not in the minimal set:

| AH | Function | Why out |
|---|---|---|
| 0Fh | Display area set (multiple partitions) | Single area suffices. Defect sheet: `spec-18-0f.md` |
| 14h | Font pattern read | The text GDC renders from the character generator; no minimal consumer reads patterns back |
| 15h / 19h | Light-pen functions | 15h has no minimal consumer; 19h is a stub on the genuine ROM |
| 1Ah | User-character (gaiji) definition | Kanji-adjacent; out with kanji |
| 1Bh | KCG access mode set | Kanji access mode; out of the ANK-only minimal set. Defect sheet: `spec-18-1b.md` (it is the census's only boot-window-executed defect — on the *later* generation; whether the original generation's boot window calls it is UNVERIFIED) |
| 17h / 18h | Buzzer start / stop | No minimal consumer (the BASIC's v1 subset has no sound statement). Defect sheets: `spec-18-17.md`, `spec-18-18.md` |
| 30h / 31h | CRT mode set / sense (extension regime) | Provided on the genuine ROM through the banked extension regime, not the main table (census §2.1). The minimal set standardises on the main-table 0Ah/0Bh; the extension regime is a later-generation delta |
| 40h–4Dh | LIO graphics | Graphics is out of the minimal set entirely |

Font handling in the minimal set: ANK glyphs are rendered by
the text GDC from the character generator, as on the genuine
machine; the BIOS keeps no font tables for the text screen.
Anything beyond that (kanji ROM board handling, KCG window
modes) is out of scope above.

Initial mode: the genuine POST leaves the standard text mode
with the display started. The exact CRT_MODE value the
original generation's POST publishes is UNVERIFIED
(inherited; `boot-sequence.md` owns the measurement).

## 5. Keyboard subset (INT 18h + the interrupt path)

From the genuine main table (census phase 3 §2.1); all
provided and census-"ok".

MUST:

| Item | Contract |
|---|---|
| AH=00h keyboard read (wait) | Blocks until a key is available; returns the key code (the BASIC reads AL as the ASCII code). The one call `basic/` makes |
| AH=03h keyboard initialize | The port sequence that initialises the keyboard controller and clears the buffer head/count cells ([0522h]/[0524h] region). POST executes it; it is also callable |
| The keyboard interrupt handler + key buffer | Keys arriving between POST and any read are buffered FIFO and delivered to AH=00h/AH=05h in order. Buffer cells per §3. The handler's vector number and the controller port sequence are `../io-map.md`/`boot-sequence.md` material; this sheet fixes the observable behaviour only |
| The key-state group table | The handler maintains the 16-byte table at [052Ah]-[0539h] for every received code: a make sets bit (code AND 7) of the byte at [052Ah] + (code SHR 3); a break clears the same bit. Modifier and keypad codes take part like any other code (the keypad codes 40h-50h land in groups 8-10). This is the byte AH=04h returns, and the held-key state software polls directly |
| The shift-state byte | [053Ah] bit 0 = SHIFT (makes 70h and 7Dh), bit 1 = CAPS (71h), bit 2 = KANA (72h), bit 3 = GRPH (73h), bit 4 = CTRL (74h). A make sets its key's bit and the matching break (F0h-F4h, FDh for the right-hand shift) clears it, so the KANA/CAPS bits track those keys' engaged state. AH=02h returns the byte |

The group-table maintenance and the [053Ah] bit map are
corroborated by NP21W's genuine-model handler
(`bios/bios09.c`) and by live observation under a
held-key-polling title (2026-12-10): with the bundled BIOS,
[0533h] read 08h while keypad 2 (code 4Bh) was held and
[0532h] read 08h while keypad 8 (43h) was held; under this
implementation the table stayed zeroed and the title's menu
never reacted.

SHOULD:

| AH | Function | Note |
|---|---|---|
| 05h | Key dequeue | Out AX = key code, BH = 1 if a key was taken, 0 if the buffer was empty (census §2.1). When BH = 0, AX is preserved (verified against reference ROM, #386). The non-blocking twin of AH=00h; DOS-era callers use it directly |
| 01h | Key sense | Non-blocking, non-destructive sense; when BH = 1, returns AX = key code without advancing head or decrementing count. When BH = 0, AX is undefined (reference ROM returns the stale word at `[KB_HEAD]`; clean BIOS preserves AX — #386) |
| 02h | Shift sense | Provided; part of the keyboard surface |
| 04h | Key-group state sense | In AL = group, out AH = state byte from the [052Ah]-based table (census §2.1) |

Note on AH=0Bh (`CRT mode sense`): verified against the reference ROM across
`[053Ch]` values `00h, 04h, 40h, 80h, 84h, 87h, FFh` that AH=0Bh returns
`AL = [053Ch]` verbatim while preserving `AH = 0Bh` (#387). The `0B04h` vs
`0B80h` difference seen in `bios_compare.py` reflects initial post-boot
`[053Ch]` (`04h` after the genuine N88-BASIC cold start vs `80h` after clean
POST's `disp_mode_set(0x80)`), not AH=0Bh behavior.

OUT:

| AH | Why out |
|---|---|
| 06h / 09h | **Not provided on the genuine ROM** (bare RET targets). The current free BIOS implements them — a census class-(c) divergence (free-only). A conforming minimal BIOS does not provide them |

## 6. Boot entry contract

Reset → minimal POST (§2) → BASIC fallback (item 3). The
boot-device attempt (items 1–2) is deferred with the FD
stage; see the scope note in item 1.

1. **FD attempt — DEFERRED (not part of M0).** The M0
   configuration is the FDD-less original model (kaz,
   2026-12-03); this item is the contract for the generation
   delta that adds the floppy drive (first built-in FDD:
   the F model, `../models.md`). In that stage: on the
   original generation there is no internal hard-disk
   interface (`../models.md` §1) and hard-disk boot support
   there is UNVERIFIED, so the stage attempts the
   floppy only. POST loads the FD's IPL sector through its
   own driver path. The genuine mechanism routes INT 1Bh
   through the class registration table at 0000:04B0h, which
   is empty in the POST state — registration happens during
   boot-device setup (census phase 3 §2.4). The FD command
   nibbles the IPL load needs are INITIALIZE (3),
   RECALIBRATE (7), READ (6), and SEEK (0) as the load
   requires (command set: census §2.4). **There is no spec
   sheet yet for the FD READ register contract** — that gap
   is M1 work; this sheet fixes the command set and the
   hand-off state only. The POST-internal load itself is
   measured (`boot-sequence.md` I-3): 512 bytes to physical
   1FE00h from cylinder 0, head 0, sector 1, in whole
   sectors; a class succeeds iff its sectors read (there
   is no bootability signature check).
2. **IPL hand-off.** If the IPL sector(s) read, control
   passes to the loaded code with the entry state, and
   [0584h] records the boot device. The measured entry
   state is medium-class dependent (`boot-sequence.md`
   I-3 / II-A): the contract shared by the measured FD
   classes is CS = 1FE0h, DS = 0000, BP = 0000, IF = 1,
   [0584h] = the class byte (90h for the 2HD class), with
   512 bytes loaded; ES and the remaining general
   registers are class-dependent leftovers, not contract.
   **For the original generation this entry state is
   UNVERIFIED** (inherited from `../models.md` §1: the
   generation's ROM arrangement itself is UNVERIFIED;
   `boot-sequence.md` owns resolving it). The paired tests
   assert the measured values only in the later-generation
   configuration and record them in the original-generation
   one.
3. **BASIC fallback (the M0 boot outcome).** POST
   enters the BASIC bank through the handover surface of
   §1 — in M0 unconditionally, since there is no boot
   device; in the FD stage, when no bootable IPL is found:
   trampoline entry, [0500h] bit 0x40 in the
   boot-service state, IVT[1Eh] = F800:000A, the work areas
   in the state the cold start expects. The E800-window
   geometry of this handover is the later generations' /
   the fork's bank picture (§7); its original-generation
   form is UNVERIFIED (inherited).

## 7. Image layout for the minimal set

The container is the fork's banked firmware set
(pc98bank0–7.bin, loaded with `-L`), per `../models.md` §6:

| Bank | Minimal-set content |
|---|---|
| Bank 2 (32 KiB) | The BASIC, built from `basic/` (its own size/checksum gates apply; the `basic-rom` machine property selects it in the fork today) |
| Banks 5–7 (E8000h–FFFFFh, 96 KiB window) | The minimal BIOS: POST subset, INT 18h subsets (§§4–5), the INT 1Bh router and the BASIC trampoline (the FD path and the IPL loader arrive with the deferred FD stage) |
| Option-ROM banks (IDE/SASI/SCSI) | Absent in the minimal image; nothing in the minimal set registers those classes |

Constraints and inherited uncertainty:

- The 96 KiB window is the binding size constraint, and on
  the later generations it is shared with the ITF region
  (F8000h–FFFFFh, `../models.md` §3). How the minimal image
  splits the window is an implementation decision informed
  by the size measurement (§8).
- **The original generation's own ROM geometry is
  UNVERIFIED** (`../models.md` §1 and §6: "the
  original-generation firmware is future work"). The
  minimal milestone therefore ships in the fork's banked
  container and targets the original generation's
  *behaviour* (ANK text, buzzer-era keyboard/display set,
  FD-only boot), not its physical ROM boards. This is a
  deliberate, recorded substitution, not a finding about
  the 1982 machine.

## 8. The C code-size measurement (M0 gate)

The plan's M0 gate (launch plan §4): C code is bulkier than
assembly, so density is measured before the project commits
to the full implementation, on a representative module.

- **Module:** the §4 display subset (AH=0Ah, 0Bh, 0Ch, 0Eh,
  10h–13h, 16h) implemented in C with gcc-ia16 under the
  project's build flags — the plan's named representative
  ("part of INT 18h").
- **Measured:** the linked bytes (code + read-only data)
  those functions occupy in the ROM window, and the
  per-function breakdown. The BASIC bank is excluded (it is
  a separate, already-proven budget).
- **Extrapolated:** (a) the whole minimal set of this sheet;
  (b) the full genuine INT 18h (34 functions, census §2.1)
  plus the INT 1Bh router, against the 96 KiB window of §7.
- **Recorded:** both numbers and the breakdown are appended
  to this sheet as the test-ROM measurement result; M0's go/no-go is judged
  on them (launch plan §4). If the extrapolation does not
  fit, the response is more inline asm in the largest
  modules — the main language stays C (kaz's decision,
  2026-12-03).
- **Reference point already in-tree:** `basic/` builds a
  complete interpreter in C into its 32 KiB bank (10,583
  bytes of code+data at the GOSUB/RETURN commit; see
  `basic/STATUS.md` size accounting) — evidence the
  toolchain's density is workable at this scale, though the
  BIOS's fixed-entry ABI makes its numbers non-transferable
  except as an order of magnitude.

### Test-ROM measurement result (measured 2026-12-03)

The standalone test-ROM module (`src/test-rom-display/`, a
measurement artifact) implements the §8 module — the ten display handlers
AH=0Ah, 0Bh, 0Ch, 0Dh, 0Eh, 10h–13h, 16h — in C with
gcc-ia16 under the project flags (`-march=i8086 -Os
-ffreestanding -nostdlib -fno-jump-tables`), against the
data-book contracts, with the INT 18h entry stub in inline
asm. Linked flat at offset 0 of the ROM window:

**Measured module size: 1,020 bytes** (993 code + 26
constants/state + 1 alignment byte).

| Part | Bytes |
|---|---|
| AH=0Ah mode set | 224 |
| AH=0Eh area set (single) | 87 |
| AH=16h text VRAM init | 70 |
| AH=11h cursor start | 33 |
| AH=10h cursor type set | 31 |
| AH=13h cursor position set | 27 |
| AH=0Ch display start / AH=0Dh display stop | 23 / 23 |
| AH=12h cursor stop | 21 |
| AH=0Bh mode sense | 20 |
| Handlers subtotal (MUST five: 377; SHOULD five: 182) | 559 |
| Shared helpers (CSRFORM 73, CURS 48, PRAM load 48, GDC command 24) | 193 |
| Entry stub (30) + dispatchers (183 + 28) | 241 |
| SYNC tables (16) + cell table (4) + module state (6) | 26 |

Density observations: register/state handlers run 20–90
bytes; the mode set is the outlier at 224 because it
orchestrates reset, SYNC load, the mode-register write and
re-application of area/cursor state. Per-module fixed
overhead (entry stub + top dispatch) is ~60 bytes, plus
~18 bytes per case in the `-fno-jump-tables` switch chain.

**Extrapolation (a) — the whole minimal set of this sheet.**
Each unmeasured part is estimated from the test-ROM module's
per-function density for port/state logic of the same shape,
with the basis stated:

| Part | Estimate (bytes) | Basis |
|---|---|---|
| Display module (§8 module, above) | 1,020 (measured) | — |
| Keyboard subset (§5: AH=00h/01h/02h/03h/04h/05h, IRQ handler + ring buffer) | 700–1,000 | AH=00h ≈ a mode-set-class orchestrator over the dequeue core; IRQ core ≈ entry stub + port read + enqueue + EOI |
| Minimal POST (§2: entry, sizing, IVT install, work-area init, init sequencing) | 400–600 | Table-driven IVT install (data + loop); the rest is field stores and calls into the two modules above |
| INT 1Bh router (registration-table walk + far call) | 150–250 | Dispatcher-class code, cf. the test-ROM dispatchers |
| FD IPL entry (§6: µPD765 phase engine, DMA setup, INITIALIZE/RECALIBRATE/SEEK/READ, load + hand-off) | 800–1,200 | The densest remaining piece: one shared phase engine (≈ 2–3× the GDC helper set) + per-command issue + DMA + the measured entry-state hand-off |
| BASIC handover surface (§§1, 6: trampoline, [0500h] bit, IVT[1Eh], bank-in + far jump) | 80–150 | A handful of stores and one far jump |
| **Minimal set total** | **≈ 3,200–4,300 (≈ 3.6 KiB mid)** | **≈ 4% of the 96 KiB window** |

The BASIC itself resides in banks 5–6 (`E8000h–F7FFFh`, main in bank 5 and far-call helper in bank 6) and the BIOS in bank 7 (`F8000h–FFFFFh`, with the reset vector at `FFFF0h`), matching the genuine PC-98 ROM layout, within the
96 KiB BIOS+BASIC window.

**Extrapolation (b) — full INT 18h + INT 1Bh router vs the
96 KiB window.** Remaining main-table display functions
(0Fh ≈ 130–170; 14h ≈ 180–260; 15h ≈ 40–70; 1Ah ≈ 150–220;
1Bh ≈ 25–40; 17h/18h ≈ 20–35 each) add ≈ 600–850 over the
measured module; the keyboard set is (a)'s ≈ 700–1,000; the
extension regime (30h ≈ a second mode set, 200–280; 31h ≈
60–100) adds ≈ 260–380; dispatch growth for the regime test
and LIO routing ≈ 60–100. **Full INT 18h without the LIO
graphics module: ≈ 3.0 KiB (≈ 3% of the window).** The LIO
module (AH=40h–4Dh, eleven substantive drawing functions)
is the one genuinely large block — geometric drawing code,
estimated at 8–16 KiB by analogy with `basic/`'s 10,583-byte
interpreter; on the genuine ROM it is a separate banked
module for the same reason. **With LIO: ≈ 11–19 KiB
(≈ 12–20% of the window).** The INT 1Bh router adds
≈ 0.2 KiB; the class drivers (FD full command set, IDE /
SASI / SCSI) are separate option-ROM banks in the §7
packaging, not charges against this window. The LIO figure
is the softest number here (analogy, not measurement); at
twice its top end the window still fits.

**Verdict: C fits.** The minimal set lands at ≈ 4% of the
96 KiB window and the full INT 18h — even with the LIO
module — at ≈ 12–20%. No inline-asm allowance is needed on
size grounds; assembly stays where the ABI fixes the shape
(entry stubs, the IPL/BASIC hand-offs). M0's size gate is
passed.

## 9. Explicitly out of scope

Everything not listed in §§2–6: all other INT vectors'
services (INT 19h RS-232C, INT 1Ah, INT 1Ch, INT 1Dh,
INT 1Fh — their genuine provision is recorded in the census
material, but none is in the minimal set), kanji, sound
beyond the buzzer functions already excluded, fixed-disk
and option-ROM boot, the post-IPL continuation service,
memory switches and the setup screen, and every later
generation's delta. The FD boot attempt (§6 items 1–2) is
deferred to the FDD generation delta, not out of scope
permanently. The paired test spec (`tests/minimal-boot.md`)
states the same boundary from the verification side.
(Graphics note, 2026-12-04: the LIO set AH=40h–4Ah was
implemented after M0 as a growth step — see §11 — so
"graphics" above now refers to the remaining graphics
surface, including AH=4Dh, which is deferred to the
PC-9821 generation delta.)

## 10. UNVERIFIED items (summary)

- Original-generation IPL entry state and BASIC handover
  geometry (inherited from `../models.md` §1; owned by
  `boot-sequence.md`).
- Original-generation ROM arrangement — the minimal image
  uses the fork's banked container instead (§7).
- The initial CRT_MODE value the original POST publishes.
- Whether the minimal BIOS should publish [0597h] bit 7 as
  the genuine ROM does (§3).
- The FD READ register contract (no sheet yet; M1 work).
- The original generation's DIP-switch port contract
  (inherited from `../models.md` §1) — the minimal POST is
  specified to not depend on it.

## 11. Implementation notes (this implementation's choices)

Recorded so a reader can tell spec from choice; none of
these are spec facts, and the paired tests assert none of
them. (Added 2026-12-04, with the M0 implementation.)

- Memory size is published as a word at [0401h] in
  128 KiB units, counting conventional memory only (the
  §2 publishing cell, adopted without asserting the
  original generation's own cell or semantics).
- The key buffer stores (ASCII, make) pairs, two bytes
  per key in the 0502h-0521h ring. AH=01h returns the
  AH=05h result without dequeuing. (The [053Ah] bit map
  and the [052Ah] group-table maintenance, recorded here
  as implementation choices in M0, are §5 contract since
  2026-12-10.)
- Display module state lives in the CRT work block:
  cursor address [054Ah]; the lines-per-cell value in
  CRT_RASTER [053Bh]; the cursor-on, blink and display-on
  flags in the unnamed CRT work cells [053Eh], [053Fh]
  and [0540h]. (Revised 2026-12-04: the M0 placement used
  [054Ch]-[054Fh], which are the graphics extension cells
  PRXCRT / PRXDUPD / PRXGLS with established meanings —
  see ../memory-map.md — so the module state moved out
  before the graphics functions landed.)
- Graphics (LIO AH=40h-4Ah, added 2026-12-04 after M0):
  the drawing functions compute their pixel sets CPU-side
  into the plane windows (A8000h/B0000h/B8000h), the same
  guest-visible model NP21W's HLE handler implements; the
  genuine handler's GDC command stream (VECTW/VECTE/TEXTE)
  is not reproduced. AH=4Ah records its state change
  (PRXDUPD bit 3) and does not re-issue the slave SYNC
  programming; the genuine port sequence for that update
  is UNVERIFIED (spec-18-4a.md). AH=4Dh is not
  implemented: it is a PC-9821-generation function,
  deferred to that generation's delta (spec-18-4d.md).
  Smaller choices inside the settled contracts: a
  zero-length AH=45h run draws nothing (the reference
  chunk loop degenerates there); AH=46h stores each read
  byte fresh rather than OR-ing into the caller's buffer
  (the TDB leaves the buffer bits outside the run
  undefined).
- INT 1Bh: an unregistered class returns with CF set in
  the caller's stacked FLAGS. The far-call path to a
  registered class lands with the first stage that
  registers one (the FD stage).
- POST runs on a stack at 0030:FFFE and probes
  conventional memory in 16 KiB blocks below A0000h.
- Bank packaging: each composed bank's byte sum is
  adjusted to 0 mod 256 (last byte) - this project's own
  packaging gate, not a hardware requirement.

## Code-derived records (reverse audit, 2026-12-06)

Recorded from the implementation at main `d54ca4b` by a code-to-SPEC
reverse audit. These statements describe THIS implementation only;
they are not genuine-ROM measurements, and genuine behaviour is
UNVERIFIED for each item unless a measurement is cited.

### POST

- **PIC (8259 x2) programming.** The pair is programmed by the
  ITF alone (spec/itf/spec-itf.md section 3 step 2: master base
  08h, slave cascaded on IR7, ICW4 1Dh/09h, masks 7Fh/FFh).
  POST issues no ICW sequence of its own; it writes only the
  master mask 7Dh (keyboard IRQ1 and the cascade open, IRQ0
  left masked for the BIOS services to unmask on demand) and
  never touches the slave. Genuine contract per the fork
  bundled-firmware source (roms/pc98bios itf.S, pic_init
  header comment; bios.S, the POST mask write of 7Dh), which
  models the NEC Xa7 firmware; corroborated by two live fork
  diagnoses on 2026-12-09 under the earlier AT-style POST
  re-initialisation (slave on IRQ2, base 70h, master mask
  FDh): the bus mouse's IRQ13 misrouted to INT 75h instead
  of INT 15h, and a PIT channel 1 timer interrupt (INT 0Ah)
  never delivered because IRQ2 had been made the cascade
  line. Pinned by CORE-POST-PIC-HANDOVER.
  (`src/bios/post.c`, `pic_init`)
- **INT 08h is a served vector.** Its handler acknowledges
  the master PIC (EOI) before returning; it is the only
  hardware vector besides INT 09h that POST serves with a
  real handler rather than the IRET stub. The
  acknowledgement is the contract the interrupt hand-off
  depends on: a bare IRET leaves IRQ0 in service forever,
  inhibiting every lower-priority line -- measured on the
  fork on 2026-12-09, a guest that unmasked IRQ0 and
  hooked INT 0Ah never received it (PIC state: IRR2
  pending, ISR0 stuck, IF=1, CPU in its wait loop), while
  the same guest runs under the bundled firmware. The
  handler also runs the 10 ms interval-timer service of
  spec-1c-02.md and spec-1c-03.md: it counts [058Ah] down
  per tick, re-arms the channel through the INT 1Ch
  AH=03h sequence on every non-final tick, and at expiry
  masks IRQ0, acknowledges, and dispatches the callback
  through the INT 07h vector; the INT 1Ch AH=02h/03h
  services that arm it are implemented alongside.
  Pinned by CORE-POST-INT08-EOI and CORE-TIMER-IRQ.
  (`src/bios/int08.S`, `int08_entry`; `src/bios/timer.c`)
- **INT 0Ah (IRQ2, CRT VSYNC) is a served vector.** Its handler
  re-arms VSYNC (`out 64h, al`) and acknowledges the master PIC
  (`out 00h, 20h`) while preserving `AX` before returning (`iret`).
  Guests that hook `INT 0Ah` chain to the original BIOS vector via
  `lcall` expecting it to send the master PIC EOI; a bare `IRET`
  stub leaves `IRQ2` in service forever and blocks all subsequent
  VSYNC interrupts. Pinned by `CORE-POST-INT0A-EOI`.
  (`src/bios/int08.asm`, `int0a_entry`)
- **POST arms the interval timer.** Before the hand-off,
  POST programs PIT channel 0 to mode 3 with the 10 ms
  divisor (24576 at the 2.4576 MHz clock: control 77h =
  36h, divisor 71h = 00h, 60h) and leaves it
  free-running. The genuine POST reaches the same state
  through its INT 1Ch AH=02h arm for the boot hold: the
  single-shot expiry leaves mode 3 running at 24576 with
  [058Ah] counting down from FFFFh, IRQ0 masked, no
  timer source active. POST here writes the three bytes
  directly, because the AH=02h service would also
  unmask IRQ0 and plant a callback in the INT 07h
  vector, neither of which belongs to the hand-off
  state. Measured on the fork, 2026-12-09: the bundled
  firmware shows INT 08h at ~99.6/s at the DOS prompt,
  the set without the arm at 0/s. Pinned by
  CORE-POST-TIMER-ARM.
  (`src/bios/timer.c`, `timer_arm_freerun`; called from
  `pic_init` in `src/bios/post.c`)
- **Memory-probe algorithm.** Each 16 KiB block from segment 1000h is
  probed by writing 55AAh/AA55h at the block start and reading back,
  restoring the original word afterwards; the published [0401h] word
  is `blocks/8` (floor). Section 11 fixes only the cell unit and the
  block granularity. (`src/bios/post.c:76-97`)
- **[0501h] BIOS_FLAG1** is published by POST as
  `0x20 | ((units-1) & 7)` with `units = (blocks+4)/8` — a different
  rounding from the [0401h] value. The cell itself is specified in
  `spec/memory-map.md`; this note records that POST is the writer.
  (`src/bios/post.c:98-105`)
- **Display-init pre-writes.** Before the mode set, POST writes
  WA_CRT_AREA = 0, WA_CRT_CURAD = 0, CURON = 1, BLINK = 1, DISPON = 0,
  CRT_LINES = 8, then calls the mode set with AL = 00h, so the initial
  published CRT_MODE is 00h and the pre-written raster value 8 is
  overwritten by the mode set. Section 2 requires the mode set but
  fixes no initial values. (`src/bios/post.c:202-208`)
- **INT 19h / INT 1Ah vectors.** POST installs both vectors
  (`ivt_set(0x19, ...)` / `ivt_set(0x1A, ...)`). Section 9 lists both
  interrupts as outside the minimal set; this records the post-M0
  growth on the SPEC side. The functions themselves are specified in
  `int19-project.md` and `spec-1a-cmt.md`. (`src/bios/post.c:176-177`)

### Display (INT 18h, display.c)

- **40-column and high-resolution variants.** In the AH=0Ah mode set,
  AL bit 0 selects a distinct 8-byte SYNC table (`sync_40`) and AL
  bit 3 (MODE_HIRES_CRT) selects raster height 16 instead of 8 from
  the cell table; the table's 20-line column is never used. Section 4
  names AH=0Ah only and section 1 fixes the assumed 80x25 layout.
  (`src/bios/display.c:92-106, 158-171`; genuine-derived per the file
  header, NEC TDB BIOS vol. ch. 3.)
- **Text-GDC programming encodings.** Every GDC command waits for
  FIFO-empty (status port 60h bit 2) before writing port 62h; CSRFORM
  encodes blink as param bit 0x40 (steady 0x20), cursor-off as
  top = 0x1F, and the bottom param as `bottom | (12<<5)`; PRAM area
  entries OR 0x10 into the high lines byte; CURS always sends dot
  address 0. A mode set re-issues GDC START only if the display was
  already on. (`src/bios/display.c:108-154, 186-187`; genuine-derived
  per the file header, uPD7220 datasheet.)
- **AH=0Eh empties areas 1-3.** In addition to programming area 0
  from DX, slots 1, 2 and 3 are loaded with start 0 / lines 0.
  Section 4 describes AH=0Eh as a single-area set only.
  (`src/bios/display.c:235-243`)
- **AH=10h input domain.** Every non-zero AL is treated as "steady":
  `WA_CRT_BLINK = (AL == 0)`. No sheet states the behaviour for
  AL >= 2. (`src/bios/display.c:245-249`)
- **AH=16h fill semantics.** Both planes are filled with 4096 words
  each (character plane at A0000h, attribute plane at A2000h): the
  character word is DL zero-extended (high byte 00h), the attribute
  word is DH zero-extended, except that the eight published memory-switch
  bytes at A3FE2h + 4n are preserved. This compatibility behavior avoids
  corrupting the switches used by DOS after a boot selection; its exact
  behavior on genuine hardware is UNVERIFIED. Section 4 lists AH=16h by name only.
  (`src/bios/display.c:190-201`)

### Keyboard (INT 18h, keyboard.c)

- **The keymap.** Make codes 00h-34h map through JIS-layout
  unshifted/shifted tables (ESC at 00h, BS 0Eh, TAB 0Fh, CR 1Ch,
  space at 34h). XFER (35h) and non-ASCII keys 36h–6Fh queue as
  AX=scan code in AH, AL=00h; GRPH (73h) updates the modifier state
  and is not queued. XFER behavior is a project compatibility choice;
  genuine firmware and NECAI behavior remain UNVERIFIED. CTRL+XFER
  returns B500h (reference emulator); real firmware remains UNVERIFIED. Section 5
  specifies the function surface but no keymap. (`src/bios/keyboard.c:63-84`;
  genuine-derived layout claim in the file header.)
- **Modifier translation.** CTRL+letter (either case) yields
  `ASCII & 0x1F`; CTRL has no effect on non-letters; GRPH is tracked
  in [053Ah] but never alters translation; break codes of
  non-modifier keys are never queued (they clear the key's
  group-table bit per §5). Section 5 fixes the [053Ah] bit
  assignment. (`src/bios/keyboard.c`)
- **Buffer-full policy.** When the [0528h] count reaches 16 slots, a
  new key is silently dropped (no overwrite, no beep, no flag).
  Section 5 requires FIFO buffering only. (`src/bios/keyboard.c:88-102`)
- **8251 initialisation sequence.** Three 00h bytes, 40h (internal
  reset), mode 6Eh, command 15h to port 43h; the init also clears the
  shift-state byte [053Ah], which section 5's AH=03h description does
  not mention. (`src/bios/keyboard.c:124-142`)
- **ISR spurious-interrupt handling.** If RXRDY (status bit 02h) is
  clear, the ISR reads no data byte but still emits EOI (20h to
  port 00h); EOI is emitted on every path, including modifier-only
  and dropped keys. (`src/bios/keyboard.c:146-162, 178-180`)
- **AH=02h return shape.** AL := [053Ah] and AH is preserved (so AH
  returns as 02h). Section 5 lists AH=02h by name only.
  (`src/bios/keyboard.c:251-253`)
