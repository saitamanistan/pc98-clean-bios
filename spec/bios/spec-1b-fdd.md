# Spec: INT 1Bh floppy class — command contracts (FDD delta)

Companion to `spec-fd-ipl.md` (boot, stack rule, registration)
and the VERIFY / diagnostic-READ sheets (`spec-1b-01.md`,
`spec-1b-21.md`, `spec-1b-31.md`, `spec-1b-52.md`). This sheet
collects the contract of the remaining floppy commands: SEEK/
INITIALIZE, SENSE, READ ID, RECALIBRATE, READ, WRITE, FORMAT,
MODE SET, and the error returns.

Evidence grades used below (rule 6 of AGENTS.md):

- **Ref-observed** — the register-level behaviour of the fork's
  bundled free BIOS and of public documentation summaries of
  the NEC disk BIOS. Established as *what the interface does*;
  not yet measured against a genuine ROM. Every Ref-observed
  item is therefore also **UNVERIFIED against the genuine set**
  until a probe has measured it (§ Measurement queue).
- **Measured** — already measured on the genuine set elsewhere
  in `spec/` (cited).
- **Measured (static)** — established by reading the genuine
  ROM's code (PC-9801VX `bios.rom`, 2026-12-10) rather than by
  a runtime probe: the behaviour the code implements, stated
  as a contract. No genuine code is transcribed; a runtime
  probe remains the stronger evidence where one exists.

Public documentation summaries disagree with one another on
several status-code assignments; the codes in § Status bytes
are only those the project's own measurements already fix
(`spec-1b-01.md`), the rest are listed as open.

## The 1-MiB FDC interface (hardware facts the handler relies on)

Register-level facts from NP21W (the reference emulator, with
a long record of booting from this interface), from the
open-source PC-98 port of QEMU 0.10.6 (2012 snapshot), both
consulted for the interface's behaviour only (nothing
transcribed), and from the project's own io-map (`../io-map.md`). **Ref-observed, UNVERIFIED
against the genuine set.**

| Port | Access | Meaning |
|---|---|---|
| 90h | R | uPD765 main status |
| 92h | R/W | uPD765 data |
| 94h | W | control: bit 7 nRESET (controller runs only while set), bit 6 FRDY (force-ready), bit 5 AIE, bit 4 DMAEN (clear = no-DMA/PIO transfers), bit 3 MTON (motor, honoured only when EMTON is set in BEh) |
| 94h | R | interface status: bit 2/3 type (internal/external priority), bit 4 RDY, bit 5 DMA, bits 6/7 interrupt lines. **On the 1-MiB window (90h/92h/94h) the RDY and DMA bits are not set**: NP21W sets them only on the 640-KB alias window (C8h-CCh), and the 2012 QEMU port returns only constant type/interrupt bits. Hence a READY gate must not read bit 4 of 94h |
| BEh | R/W | interface mode: **the 90h/92h/94h window answers only while bit 0 is set** (NP21W returns FFh and ignores writes otherwise); bit 1 also records the 2HD media class in NP21W. Bit 0 selects the 1-MiB interface (IRQ 11, DMA channel 2) vs the 640-KB interface (IRQ 10, DMA channel 3); bit 2 EMTON; bits 1/3 port/DIP-switch exchange |
| 4BEh | R/W | 1.44 MB extension: bit 4 enables programming, bits 6:5 select the drive, bit 0 sets that drive's 1.44 MB mode |

Consequences for the handler (contract, pending measurement):

- **The controller must be brought out of reset by the BIOS**
  (94h with nRESET set) and set to the 1-MiB interface (BEh
  bit 0) before the first command; an emulator that models
  the reset state faithfully keeps the controller silent
  otherwise. PIO transfers require DMAEN clear.
- The drive-ready gate may **not** depend on a RDY bit read
  from 94h on every emulator; where the interface status
  carries no RDY bit, readiness is learned from the
  controller (SENSE DRIVE STATUS READY, a failed command's
  ST0 NOT-READY). Which source the genuine BIOS uses is
  UNVERIFIED (measurement queue item 8).
- SENSE DRIVE STATUS for a unit with no drive attached sets
  FAULT (ST3 bit 7); with a drive but no medium it answers
  without READY.

## Common inputs

| Reg | Meaning |
|---|---|
| AL | device: high nibble = class (9xh / 1xh / 3xh / 7xh / 5xh / 0xh / 2xh, see § Classes), low 2 bits = unit 0–3; **bit 2 (04h) of AL is the head-select XOR** for transfers (Ref-observed) |
| AH | low nibble = command; high bits are modifiers (10h seek-first, 40h DMA form, 80h media-check on SENSE; 20h/30h VERIFY forms, `spec-1b-21.md`/`-31.md`) |
| CH | sector-size code N (0=128, 1=256, 2=512, 3=1024 bytes) |
| CL | cylinder |
| DH | head |
| DL | first sector (R); for FORMAT the data fill byte |
| BX | byte count |
| ES:BP | buffer |

Return convention (Measured, `spec-1b-01.md`): success AH=00h,
CF=0; failure CF=1, AH = status byte. All other registers,
including ES, DS, BP, SI, DI, are preserved except where a
command below states an output.

The handler's working data are addressed with **DS = 0000**
(Ref-observed; the caller's DS is restored on return).

## Classes

- Class = high nibble of AL (`spec-fd-ipl.md`, router). The
  floppy command set of this sheet serves the 1-MiB-interface
  classes (10h, 30h, 70h, 90h in the reference; 90h is Measured
  as the boot class). Whether 5xh/0xh/2xh floppy (640-KB
  interface) classes are served by the same handler is
  UNVERIFIED.
- A class with no registered handler returns CF=1 (Measured,
  `spec-fd-ipl.md`). The AH value on that exit is not asserted;
  the reference leaves AH=40h.

## Command table (low nibble of AH)

| Nibble | Command | Outputs | Grade |
|---|---|---|---|
| 0h | SEEK / initialise | AH, CF. With the 10h modifier the drive is positioned on CL (head per DH); without it the command only (re)initialises the interface | Ref-observed |
| 3h | INITIALIZE | AH, CF; same as 0h without positioning | Ref-observed |
| 4h | SENSE | see § SENSE | Ref-observed |
| 7h | RECALIBRATE | AH, CF; the drive's recorded position becomes cylinder 0 | Ref-observed |
| Ah | READ ID | see § READ ID | Ref-observed |
| 1h/2h | VERIFY / diagnostic READ | `spec-1b-01.md`, `spec-1b-52.md` | Measured provision |
| 5h/6h | WRITE / READ | see § Transfers | Ref-observed |
| Dh | FORMAT TRACK | see § FORMAT | Ref-observed |
| Eh | MODE SET | see § MODE SET | Ref-observed |
| 8h 9h Bh Ch Fh | — | AH=40h, CF=1 | Measured provision (`spec-1b-01.md`), 40h Ref-observed |

## Status bytes

Fixed by the project's measurements (`spec-1b-01.md`): 20h bad
parameter, 40h bad command, 60h not ready, D0h I/O error.
Rules the reference follows and this sheet adopts as contract
until measured otherwise:

- N greater than 3 on a transfer or FORMAT → **20h**.
- CH is not a parameter of the other commands at all:
  SEEK, INITIALIZE, SENSE, RECALIBRATE, READ ID and
  MODE SET ignore it, however stale.  Measured in the
  MS-DOS 3.3D boot trace (2026-12-06): the kernel loader
  issues RECALIBRATE and SENSE with CH=126 left over from
  its own state, SENSE answers AH=01h, and the kernel
  load proceeds; an earlier build of this class rejected
  both with AH=20h and IO.SYS stopped with its MSDOS.SYS
  load error (case CORE-FD-STALE-N).
- A controller that does not answer or an unavailable unit →
  **60h**.
- A transfer or positioning that the controller reports as
  failed → **D0h**. The finer-grained status values that
  public summaries list for specific faults (write-protect,
  CRC classes, sector-not-found) are **UNVERIFIED**; this
  sheet does not assign them.

## SENSE (nibble 4)

- Outputs: CF=0, **BX preserved**, AH:
  - plain form (AH=04h, bit 7 clear): **AH=01h** (ready).
  - media-check form (AH bit 7 set, e.g. 84h/C4h): **AH=0Dh**
    for a 2HD (1024-byte-sector) medium.
  The AH values for other media kinds (2DD, 2D, 1.44 MB) in
  the media-check form are UNVERIFIED.
- No drive ready / controller silent: AH=60h, CF=1.
- A readable ID whose N exceeds 3: AH=D0h, CF=1.
- The medium kind is derived from the medium itself (its ID
  field), not from a stored mode byte.

## READ ID (nibble Ah)

- Outputs on success: **CH = N, CL = C, DH = H, DL = R** of
  the first readable ID on the track; AH=00h, CF=0. Other
  registers preserved.
- With the 10h modifier the drive is first positioned on
  CL / DH from the call.
- ID unreadable: AH=D0h, CF=1 (the finer fault classes are
  UNVERIFIED).

## Transfers (READ 6h, WRITE 5h, diagnostic READ 2h, VERIFY 1h)

- An INT 1Bh request from the BASIC public stack (`0060h`, with its
  stack pointer at or above `F400h` on class entry) with a transfer
  buffer disjoint from that stack does not use text VRAM as firmware
  workspace. The existing shallow-stack and overlapping-buffer paths
  retain their separate compatibility handling.

- The transfer starts at (CL, DH, DL) and runs BX bytes,
  advancing sector, then head, then cylinder, by the medium's
  geometry (see § Geometry).
- N=3 → 1024-byte sectors, 8 per track. N=2 → 512-byte
  sectors, 18 per track. N=0 → **128-byte sectors, 26 per
  track** (used by single-density/game IPL tracks such as
  26-sector Track 0 loaders; updated 2026-12-28). N greater
  than 3 → AH=20h.
- **N=1 → 256-byte sectors, 26 per track on the 1.2 MB 2HD
  media (classes 1xh/3xh/9xh) and 16 per track on the
  640-KB-class media (class 7xh).** The 2HD figure is an
  owner requirement (the 256-byte, 26-sector 2HD format must
  be served; project owner, 2026-12-05); the 16-per-track
  640-KB figure is Ref-observed. Both UNVERIFIED against the
  genuine set. A multi-sector transfer on N=1 media walks
  sectors 1-26, then the next head, then the next cylinder.
- **Positional drive (Ref-observed).** The class keeps a
  current cylinder per unit. With the 10h modifier the drive
  is positioned on CL first; without it the transfer runs at
  the recorded position and CL names only the sector ID
  sought. After a transfer the recorded position is the last
  cylinder used; RECALIBRATE sets it to 0. UNVERIFIED against
  the genuine set (loaders written for other machines depend
  on it).
- The issued head is **DH XOR bit 2 of AL**.
- A transfer's byte count that is not a whole number of
  sectors transfers the tail partially (the last sector is
  read whole, only the remainder is delivered).
- **No staging outside the caller's buffer.** The data
  phase writes only the caller's buffer (on WRITE it reads
  only the caller's buffer, plus filler for the tail). No
  fixed RAM address may stage a sector: every
  conventional-memory address belongs to the caller once an
  OS is resident. Measured the hard way (2026-12-10): this
  implementation staged DMA through `9E000h-9E3FFh`, and
  MS-DOS 6.20's SYSINIT relocates IO.SYS across exactly
  that span (segment `9A5Dh`; its resident code occupies
  `9E000h-9E3FFh`), so a staged transfer silently destroyed
  the resident DOS code and the DOS 6.20 FD boot stalled
  after its banner; the same media boots on the reference
  BIOS. A sector that cannot move directly between the
  controller and the caller's buffer -- the partial tail
  above, a VERIFY (no buffer at all), or a buffer crossing
  a 64 KiB boundary (the DMAC wraps inside its page) --
  therefore moves in non-DMA mode through the data port,
  the undelivered remainder drained (READ) or filler-fed
  (WRITE) in place. The fork's bundled reference BIOS moves
  every sector this way (its SPECIFY sets ND=1;
  source-observed). How the genuine BIOS moves such a
  sector internally is UNVERIFIED; the observable contract
  pinned here is the partial delivery above plus "no
  memory outside the caller's buffer is written". The
  sole exception is the stack-overlap case of the next
  bullet: a direct transfer whose delivery would land on
  the caller's live stack span is staged, and the span's
  bytes are written back over the caller's frame only
  after the data phase, as that bullet specifies.
- **The buffer may overlap the caller's own stack.** A
  loader may read a whole track over the memory its own stack
  occupies; the call must still return through its frame:
  AH/CF as for the transfer, SP restored, all registers
  preserved. The BIOS therefore works from its own stack
  (`spec-fd-ipl.md`, "The IPL's stack") and writes the
  caller's frame back after the data phase (Ref-observed;
  case CORE-FD-STACK-OVERLAP).

## FORMAT TRACK (nibble Dh)

- Inputs: CH=N, CL=cylinder, DH=head, DL=fill byte,
  **ES:BP → ID table of 4 bytes (C, H, R, N) per sector**,
  **BX = table size in bytes**.
- N=3: 8 sectors per track; N=1: 26 (class 7xh: 16); N=2:
  15 sectors per track (18 for the 1.44 MB class 30h); any
  other N → AH=20h.
- **BX smaller than 4 × sectors-per-track → AH=20h, CF=1**,
  and nothing is formatted.
- Failure of the controller: AH=D0h; not ready: AH=60h.
- UNVERIFIED: the behaviour for write-protected media; the
  geometry for N=2 on classes other than 30h (the reference's
  15 vs 18 here is a reference-side figure, and the transfer
  geometry above uses 18 for the same N; both are carried
  as observed, neither is measured).

## MODE SET (nibble Eh)

Measured on the genuine ROM (`pc9801`, 2026-12-05, probe IPL on
`qemu-pc98`):

- POST seeds both `0493h` (`F2HD_MODE`) and `05CAh`
  (`F2DD_MODE`) with `FFh`.
- On the 1-MiB classes (`AL=9xh`, `AL=3xh`), `MODE SET`
  returns `AH=00h, CF=0` and updates `0493h` with the low
  nibble of `AL` (the unit number `0..3` in `AL & 0Fh`):
  - `AH` bit 7 clear (`0Eh`, `2Eh`, `4Eh`): writes `AL & 0Fh`
    into the **low nibble** of `0493h`, preserving the high
    nibble (measured: `FFh` + `0E/90` → `F0h`, `FFh` +
    `0E/91` → `F1h`).
  - `AH` bit 7 set (`8Eh`, `AEh`, `CEh`): writes `AL & 0Fh`
    into the **high nibble** of `0493h`, preserving the low
    nibble (measured: `FFh` + `8E/91` → `1Fh`, `00h` +
    `CE/92` → `20h`).
- `05CAh` is untouched by `9xh` calls. On `pc9801` with 2HD
  drives, `AL=7xh` is unregistered and returns `AH=40h, CF=1`.
- The transfer geometry does not depend on `0493h`.

## Unit map published by POST

- `DISK_EQUIP` at 055Ch holds one bit per floppy unit
  (bit 0 = unit 0 … bit 3 = unit 3) set when a drive is
  **attached** to the unit, **independent of whether a
  medium is inserted** (Ref-observed; the genuine word's
  upper-byte fixed-disk bits are UNVERIFIED). This BIOS's
  POST probe writes only the low byte. NP21W's IDE HLE uses
  bits 8–11 for fixed-disk units; see `spec-1b-ide.md`.
  A drive that is empty at boot is published, so a medium
  inserted later is accepted.
  Case CORE-FD-UNITMAP.

## Work-area cells touched

| Cell | Role | Grade |
|---|---|---|
| 0564h (DISK_RESULT) | per-unit result block: eight bytes per unit holding the controller's last result phase for that unit — bytes +0..+6 are the raw result bytes (ST0, ST1, ST2, C, H, R, N for a seven-byte result); byte +7 is not written by the result phase (INITIALIZE clears it) | layout Measured (static), 2026-12-10 |
| 055Ch (DISK_EQUIP) | unit map above | Ref-observed |
| 0493h / 05CAh | mode bytes above | Ref-observed |

The 0564h block **is written per call**: the completion
interrupt handler stores the result bytes into the unit's
block as they are read from the controller (Measured
(static), 2026-12-10). What a *failed* call leaves in the
bytes beyond the faulting result — and the block's state
after commands with no result phase — remains a probe item
(measurement queue item 3).

## Measurement queue (probes to write against a genuine ROM)

1. SENSE AH=04h/84h/C4h on 2HD, 2DD, 2D media: AH, BX.
2. MODE SET: bytes 0493h/05CAh before/after, per AH form.
3. DISK_RESULT block after success and after each failure
   class; status byte for write-protect, CRC, no-sector.
   (The layout and the per-call write are settled by static
   analysis, 2026-12-10 — § Work-area cells. Remaining: the
   block's residue after a failed call, and a dynamic
   confirmation of the status bytes.)
4. Positional drive: read without 10h after a seek to
   another cylinder; effect of CL.
5. FORMAT: sector count per N and class; BX shortfall.
6. Unit map at 055Ch with 0–4 drives attached, empty bays.
7. AH of the unregistered-class exit. 7b. N=1 sectors per
   track on 2HD and 2DD media (owner requirement above).
8. Interface bring-up: which of BEh / 94h / 4BEh the genuine
   BIOS writes before the first command, in what order, and
   how readiness is determined (94h RDY bit vs controller).

## Test side

New core cases (written red-first against the current
`fd.c`, expectations in `tests/cases.json`):

- CORE-FD-SENSE — AH=04h → 01h; AH=84h → 0Dh on 2HD; BX kept.
- CORE-FD-READID — AH=0Ah returns CH/CL/DH/DL from the ID.
- CORE-FD-RESULTPUB — a result phase stores ST0..N at
  +0..+6 of the addressed unit's 0564h slot; +7 and the
  other slots untouched; a call with no result phase
  publishes nothing.
- CORE-FD-BADCMD — nibbles 8/9/Bh/Ch/Fh → AH=40h, CF=1;
  N>3 transfer → AH=20h, CF=1.
- CORE-FD-STALE-N — the non-transfer commands issued with
  a stale CH=126 (the MS-DOS kernel-load pattern) behave
  as with a well-formed CH; the transfer commands still
  reject the same CH with AH=20h, CF=1.
- CORE-FD-FORMAT-PARAM — BX < 4 × spt and unsupported N →
  AH=20h, CF=1.
- CORE-FD-MODESET — AH=0Eh / 8Eh succeed, AH=00h CF=0.
- CORE-FD-STACK-OVERLAP — a READ whose buffer covers the
  caller's stack returns through its frame with the sector
  delivered.
- CORE-FD-UNITMAP — POST publishes 055Ch from attached
  drives, empty bay included.
- CORE-FD-UNREG — an unregistered class returns CF=1.
- CORE-FD-BOUNCE — with the harness's opt-in DMAC model,
  a partial READ, a partial WRITE, a VERIFY and a
  64 KiB-straddling READ deliver byte-correct data and
  leave the former staging span `9E000h-9E3FFh` untouched;
  a whole, boundary-contained READ still moves by DMA.

## Real-ROM runtime deltas (2026-12-06)

Verified under NP21W with HLE BIOS disabled:

- **DMAC ch.2 transfer**: sector transfers program 8237 DMAC ch.2
  (ports `09h`/`0Bh`/`23h`/`15h`/`17h`/`19h`), enable `DMAE` on port `94h`
  (`98h`), specify DMA mode (`00h`), and wait for DMAC ch.2 Terminal Count
  (`inb(11h) & 04h`) with a bounded timeout (falling back to PIO when the
  controller asserts `NDM`). The bounce buffer at `9E00:0000` this
  record originally named (for boundary-crossing buffers such as
  1024-byte IPL loads at `1FE0:0000`, and for partial tails) was
  this implementation's own device, not reference behaviour; it
  is the defect behind the DOS 6.20 FD stall (see the Transfers
  section, "No staging outside the caller's buffer"), and since
  2026-12-10 such sectors run in non-DMA mode instead.
- **MFM READ ID**: `READ ID` issues `4Ah` (MFM) first and falls back to `0Ah`.
- **Seek completion and cylinder wrap**: `fdc_sense_int` retries on `ST0=80h`
  with `5Fh` I/O waits; multi-sector walks issue `fdc_seek` when advancing to
  the next cylinder.
- **Parameter scope**: `N > 3` validation applies only to transfer/format
  commands (`01h`/`02h`/`05h`/`06h`/`0Dh`), not to `SENSE (04h)` or
  `INITIALIZE (03h)`.
- **INT 1Bh internal stack**: the FD entry switches to the shared BIOS stack
  at `0A1C0:0400` (`A1C00h`-`A1FFFh`) when not already on it, rather than
  using an IVT-page stack or overlapping DOS buffers.
## Code-derived records (reverse audit, 2026-12-06)

Recorded from the implementation at main `d54ca4b` (`src/bios/fd.c`).
These describe THIS implementation only; genuine behaviour is
UNVERIFIED for each item unless a measurement is cited.

- **SPECIFY parameter bytes.** `fdc_specify` issues opcode 03h with
  parameters DFh (step-rate/head-unload) and 01h (head-load,
  non-DMA). It is issued by INITIALIZE, by SEEK-without-modifier's
  else-path, and once by the IPL attempt. This sheet names
  INITIALIZE's contract only. (`fd.c:147-154`; "conventional" per
  the code comment.)
- **Transfer command framing and result-echo check.** READ/WRITE are
  issued as 9-byte commands with EOT = the sector number itself
  (single-sector transfers), GPL = 1Bh, DTL = FFh. After the result
  phase, the echoed C/H/R/N (res[3..6]) must equal the requested
  values or the transfer fails as an I/O error. The Transfers
  section above covers geometry and the partial-tail rule only.
  (`fd.c:212-220, 239-243`)
- **Write-side filler byte.** When BX is not a whole number of
  sectors, the remainder of the final write sector is fed 00h bytes
  to the data port. The Transfers section covers the read tail only.
  (`fd.c:227-228`)
- **Bounded-poll discipline.** Every FDC wait is capped at
  FDC_SPIN = 0xFFFF polls of the MSR, after which the command fails.
  `spec-fd-ipl.md` states a bounded-time contract for the IPL
  fall-through; no poll bound for class-handler calls appears above.
  (`fd.c:59-73`)
- **Recorded-position cell.** The per-unit current-cylinder state
  lives at [05F6h + unit]. The Transfers section specifies the
  positional behaviour but not the cell; the cell appears in no SPEC
  sheet. (`fd.c:134-142`)
- **Interface bring-up composed bytes and repetition.** `fd_if_init`
  writes BEh = 07h and 94h = 88h and is re-executed on every
  fd_dispatch entry, every probe and the IPL attempt — so any
  INT 1Bh call, including SENSE, rewrites BEh/4BEh/94h. The
  interface table above describes the individual bits and requires
  bring-up "before the first command"; the composed values and the
  per-call repetition are not stated there. (`fd.c:125-132, 446`)

## Divergence notes (reverse audit, 2026-12-06)

- **Class 7xh MODE SET is served.** POST registers class 7 to the
  same FD handler (`src/bios/post.c:191`), so an AL=7xh MODE SET
  updates [0493h] and returns AH=00h, CF=0 (`fd.c:479-489`). The
  MODE SET section above states the measured genuine behaviour on
  `pc9801` with 2HD drives as "AL=7xh is unregistered and returns
  AH=40h, CF=1" (measured 2026-12-05), while the Classes section
  lists 70h among the classes the reference serves. The measured
  MODE SET statement is the more specific claim; the contradiction
  inside this sheet and the code's choice both need an owner
  decision. Neither side has been changed.
- **Bad-command nibbles are gated by readiness first.** The
  dispatch checks `fd_ready(unit)` (AH=60h) at `fd.c:490-493`
  before the command switch, so nibbles {8,9,B,C,F} on a not-ready
  drive return AH=60h, not the AH=40h the command table assigns
  them; the Status bytes section separately assigns 60h to an
  unavailable unit. This sheet does not state the precedence; the
  code chooses readiness-first. Recorded as a divergence; neither
  side has been changed.
