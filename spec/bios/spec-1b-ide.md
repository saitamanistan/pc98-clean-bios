# SPEC: INT 1Bh IDE fixed-disk class (NP21W compatibility slice)

Updated: 2026-12-06

Status: **implementation contract for the IDE fixed-disk class
service**. The project targets NP21W's primary-master ATA path.
Genuine-BIOS compatibility and runtime execution through the
project BIOS remain UNVERIFIED; FORMAT behavior is specified
from corroborating secondary sources in section FORMAT (the
genuine fixed-disk ROM is not part of the measured `bios.rom`
set). Since 2026-12-10 the
service lives in the separate IDE option ROM at D8000h
(`../option-rom/spec-ide-rom.md`), not in the main BIOS image; this
sheet remains the service's behaviour contract, and the ROM sheet
governs placement, the entry contracts and the POST interaction.

## Scope and target

- First target: NP21W's IDE device path, using the project's BIOS image, a DOS
  boot floppy image, and an attached 100 MB HDI image. This is an emulator
  compatibility profile, not a claim about a particular physical PC-9821
  model or all IDE controllers.
- IDE only. SASI and SCSI remain separate work. The shared service surface in
  NP21W does not establish interchangeable hardware contracts.
- The broader DOS milestone completes when FORMAT lists the HDD as a target;
  verification must stop before executing the destructive format operation.
- Target: primary-master 100 MB HDI through a clean-room ATA PIO service.
  The callable slice covers geometry queries (cached in `0000:05F0..05F5h`
  after POST/INITIALIZE), sector transfers, primary-master fixed-disk IPL
  boot, and FORMAT (section FORMAT).
- The system INT 1Bh router is specified in `bios-functions.md`; the FD class
  contract is in `spec-1b-fdd.md`.

## Evidence and limits

### Project contract

- INT 1Bh selects a class from AL's high nibble. The project/genuine-measured
  registration table at 0000:04B0h contains one 16-bit segment word per class;
  the router calls the registered class entry at offset 18h. See
  `bios-functions.md` and `memory-map.md`.
- `DISK_EQUIP` is the word at 0000:055Ch. The FDD sheet establishes attached
  floppy units in its low byte. The upper byte (055Dh) is the dense
  fixed-disk unit bitmap: bit n of the byte is set exactly when BIOS
  fixed-disk unit n (drive 80h + n) is present, assigned densely from
  unit 0 by the provider that owns INT 1Bh classes 0/8 (the reading the
  reference models share; `spec-1b-sasi.md`, class claiming). For this
  project's IDE slice as owner, bit 8 (055Dh bit 0) is IDE unit 0, the
  primary master, published by the IDE ROM's initialise / INITIALIZE.
  A provider that does not own the classes - this service, when a SASI
  board's ROM has claimed them - publishes nothing in 055Dh. Genuine
  upper-byte semantics remain UNVERIFIED; the dense rule is the
  project's contract, not a genuine-BIOS claim.

### NP21W reference observations

- NP21W exposes an IDE option-ROM image at D8000h by default, with an 8 KiB
  image; the emulator can configure another segment. This is an emulator
  placement contract, not a universal board-level ROM map. The project packer
  reserves bank 3 for an IDE image, but that 32 KiB container slot alone does
  not prove how an emulator maps or initializes the ROM.
- In the current NP21W profile, the emulator's automatic IDE BIOS was enabled.
  Runtime memory at D8000h contained an option-ROM header, and the emulator's
  class table contained D8h for the IDE path. This is the emulator-provided
  BIOS, not code from this project. A passing DOS check with automatic IDE BIOS
  enabled would therefore not prove this project implements IDE.
- NP21W's internal INT 1Bh dispatcher accepts the 00h and 80h device classes
  for its IDE/SASI service when that path is selected. The IDE option ROM's
  class registration and the internal dispatcher are distinct paths.
- Important representation difference: NP21W's internal dispatch table uses
  a byte selector interpreted as a segment high byte. The project router uses
  16-bit segment words. Do not copy the NP21W table representation or use the
  emulator's preloaded table as the project's registration contract.
- NP21W's modeled IDE ports are listed in `../io-map.md`. Per-model decode,
  timing, reset behavior, and controller transfer details are not established
  for genuine hardware.
- In the NP21W source, the task-file registers are byte accesses at 0642h,
  0644h, 0646h, 0648h, 064Ah, 064Ch, and 064Eh; the data register is a word
  access at 0640h. The 064Eh command register accepts ATA IDENTIFY DEVICE
  (ECh), and the selected disk reports its response through status and 256
  words of identify data. This observation specifies only the emulator
  compatibility slice; no source implementation or identify byte template
  may be copied.

### Current runtime observation

A read-only query of the existing NP21W MCP profile showed the BASIC startup
screen, `DISK_EQUIP=0003h`, class 0 at `D800h`, and an option-ROM header at
`D8000h`. That profile had `AIDEBIOS=true`, so it could not verify the project
IDE path. `DISK-B.d88` was inspected read-only; its BPB and root directory
contain the DOS system files, but that does not prove the emulator booted it.

An isolated profile used independent copies of the DOS floppy and 100 MB HDI.
The new `bios.rom` matched the project build image and its bytes were present
at E8000h. However, MCP memory showed the reset vector at FFFF0h as a far jump
to FD80:0000 and INT 1Bh at 0000:006Ch pointing to FD80:A800; the IDE class
table pointed to D800h. These observations show NP21W's HLE paths were active
rather than the project's POST/class entry, despite the image being loaded.
Both the new-ROM and old-ROM profiles reported `DISK_EQUIP=0103h` with the HDI
and `0003h` without it. This verifies NP21W detects the mounted image, not the
project IDENTIFY implementation. `D8000h` contained an HLE stub signature even
with `IDE_BIOS=false` and `AIDEBIOS=false`.

The supplied HDI header describes 512-byte sectors, 17 sectors/track, 8 heads,
and 1505 cylinders. This is the input used for the extended SENSE unit test;
NP21W's runtime IDENTIFY words have not been directly captured. No disk writes
were issued. DOS boot and FORMAT enumeration remain unverified. To verify the project BIOS at runtime, use the
qemu-pc98 fork under TCG or an NP21W build that does not override reset and
INT 1Bh with HLE paths.

An additional read-only Unicorn probe used the supplied HDI's own header and
sector-zero payload to seed the ATA device model. POST set the project's fixed-
disk presence bit using IDENTIFY geometry from the header. The probe then
called the project INT 1Bh READ service (AH=06h, class 00h); it returned
AH=00h/CF=0 and the 512-byte buffer exactly matched the image payload at its
declared data offset. The image hash remained unchanged. This verifies the
project BIOS code path against actual image bytes through modeled ATA PIO; it
does not verify a real emulator's mounted-drive path or hardware timing. The
committed IDE test cases remain independent and use synthetic sectors.

### Runtime verification (qemu-pc98, TCG)

The project bank set was run on the PC-9821 machine with a 100 MB IDE image
and a probe floppy. Since qemu-pc98 consumes a raw disk here, the IDE device
used a temporary copy of the HDI payload after removing its 4096-byte HDI
header; the source HDI was not attached or changed. The reset vector executed
the project entry at F800:0000, POST published `DISK_EQUIP=0101h`, and both
class 00h and 80h pointed to F800h. The active INT 1Bh vector was F800:0B95,
inside the project router. The probe received 512-byte sectors and geometry
203 cylinders / 16 heads / 63 sectors from qemu-pc98 IDENTIFY, then AH=06h
read LBA 0 byte-for-byte from the raw payload. The temporary disk payload hash
matched the source HDI payload before and after the run. The QEMU-reported
geometry differs from the HDI header's 1505/8/17; it is specific to this raw
backend and must not replace the HDI/NP21W geometry expectation.

This establishes POST and INT 1Bh sector READ execution under qemu-pc98 TCG.
It does not establish NP21W runtime behavior: the available NP21W profile
still routes reset and INT 1Bh through HLE. DOS boot to a prompt and FORMAT
target listing remain unverified. The repeatable project-ROM integration
check is tracked as `MB-IDE-READ` in `tests/cases.json`; it uses a synthetic
raw disk and does not depend on the supplied HDI. The checked-in probe source
was not rebuilt in the latest Windows run because gcc-ia16 was unavailable
and WSL returned E_ACCESSDENIED; an equivalent temporary probe ran
successfully earlier.

## NP21W command inventory — reference only

The following low-nibble command entries are present in NP21W's IDE/SASI
service. This is a starting inventory, not a genuine-BIOS contract.

| AH request | Function | Evidence / open point |
|---|---|---|
| 1h | VERIFY | Entry exists; register and range behavior UNVERIFIED. |
| 3h | INITIALIZE | NP21W reports ready fixed disks in the upper byte of `DISK_EQUIP` (bits 8–11 for its four HDD slots). Genuine upper-byte semantics UNVERIFIED. |
| 4h | SENSE | Returns a media-type value in AH in the NP21W service; the value for the 100 MB HDI is not measured. |
| 84h | Extended SENSE form | NP21W places sector size in BX, cylinder count in CX, head/surface count in DH, and sectors per track in DL. Genuine behavior and exact unit mapping UNVERIFIED. |
| 5h / 6h | WRITE / READ | Entries exist in the reference service. The project contract below is an emulator-target implementation choice; genuine behavior UNVERIFIED. |
| 7h / Fh | RETRACT | Successful entries in NP21W; exact hardware meaning UNVERIFIED. |
| Dh | FORMAT | See section FORMAT. The fixed-disk contract is established from the bundle SASI ROM and NP21W's SXSI BIOS, which agree; DOS FORMAT / installer call traces remain UNVERIFIED. |
| Other values | Unsupported | NP21W returns AH=40h for unsupported commands. |

NP21W reports AH=60h when its IDE interface or requested unit is unavailable;
its disk router sets CF when the returned status is 20h or greater. These are
reference observations only. An out-of-range data address is reported as
AH=D0h by the NP21W service; genuine return behavior remains UNVERIFIED.

## FORMAT (nibble Dh)

Added 2026-12-10. The motivating caller is the NEC DOS 3.3D
installer's fixed-disk preparation (領域確保）, which issues
FORMAT through the fixed-disk classes and stalls when the
service does not answer.

**Where the genuine contract lives.** On the genuine
PC-9801VX the fixed-disk classes 0 (LBA form) and 8 (CHS
form) are served by an option ROM at D8000h, not by the
main BIOS: POST reaches it through the far-call cell, and
NP21W's IDE BIOS stub registers the same segment byte for
both classes. That ROM is not part of the `bios.rom` image
measured for the floppy contract (`spec-1b-fdd.md`), so no
genuine-static grade is available here. The contract below
rests on two independent secondary sources that agree on
every point: the fork bundle's SASI ROM source (whose
header states its function set mirrors the reference SASI
BIOS) and NP21W's SXSI BIOS (`sasibios_format`). Grade:
**Bundle + NP21W, mutually corroborating; genuine
UNVERIFIED.** The DOS 3.3D installer's case is a SASI-class
call; this project serves classes 0/8 with its IDE service,
so the SASI-derived contract is the behaviour the project's
FORMAT must reproduce at the register level.

- **Addressing forms.** The parameter form follows the
  arrival class, as for READ/WRITE. Class 0 (AL bit 7
  clear): the LBA form below. Class 8 (AL bit 7 set):
  CHS parameters — CX = cylinder, DH = head, DL =
  zero-based sector — and the track at that cylinder
  and head is formatted; an out-of-range cylinder,
  head or sector → AH=D0h, CF=1. The class-8 CHS form
  is caller-measured: the DOS 3.3D installer's traced
  allocation walk issues AH=0Dh with exactly these
  parameters, cylinder by cylinder, head by head
  (emulator trace, 2026-12-10). This corrects the
  earlier reading of this sheet, which had the class-8
  arrival taking the LBA form; that reading was an
  inference from the SASI sheet, and the trace
  disproves it for this service. (The SASI ROM itself
  rejects the class-8 FORMAT arrival with AH=D0h — a
  different class ROM's contract, not this one's.)
- **AH=8Dh: AH=D0h, CF=1, nothing formatted** (both
  sources, for SASI). (NP21W's SCSI class instead formats
  the whole disk track by track in this form; that is a
  different class's behaviour and does not transfer.)
- **LBA form: DL must be 00h; DL ≠ 0 → AH=30h, CF=1.** The
  addressed track is the one containing the LBA whose low
  16 bits are CX (the SASI command block carries CX as LBA
  bits 15–0 and zeroes above; NP21W masks a SASI position
  to 21 bits and range-checks it against the disk size,
  out-of-range → AH=D0h).
- **One track per call.** The controller's format-track
  command fills the addressed track with its format
  pattern. No interleave or sector-layout parameter is
  passed by the BIOS.
- **No caller data buffer is consumed**: ES:BP and BX play
  no part in the fixed-disk FORMAT (contrast the floppy
  FORMAT, § FORMAT of `spec-1b-fdd.md`, where ES:BP/BX
  carry the ID table). NP21W's source carries a
  commented-out read of a caller block at ES:BP with count
  BX, which suggests the question was considered there;
  whether the genuine SASI ROM reads such a block (e.g. an
  interleave table) is **UNVERIFIED**.
- **Returns.** Success AH=00h, CF=0. A unit that does not
  answer ready → AH=60h. A controller-reported failure is
  mapped from its sense data (bundle: sense class 7Fh →
  60h, 0Fh → D0h, anything else → 80h). A bus timeout is
  answered with a bus reset and AH=80h (bundle).
- **Divergence:** the bundle's IDE ROM implements no
  FORMAT at all — nibble Dh falls into its
  no-op-success group and returns AH=00h without touching
  the medium. That is a bundle stub, not a contract; a
  caller that trusts the AH=00h believes a track was
  formatted when none was.
- UNVERIFIED (dynamic measurement would settle): the exact
  INT 1Bh call sequence the DOS 3.3D installer issues for
  領域確保 (class, unit, CX/DL values, whether it verifies
  after formatting) — trace it on cloned media in NP21W or
  on the fork, stopping before any real format; whether
  DOS FORMAT's own fixed-disk path uses the same form; the
  genuine SASI ROM's ES:BP question above; and the
  behaviour for a unit beyond unit 1 (the bundle rejects
  classes with AL bits 2–6 set and units that fail its
  ready check with 60h).
- **Implementation (this project, 2026-12-10).** FORMAT is
  implemented in the IDE option ROM (`src/ide/ide.c`):
  AH=0Dh with the parameter form following the arrival
  class (class 0 LBA form, class 8 CHS form); AH=8Dh
  returns AH=D0h before any other check but the
  unit gate. The ATA device on the emulator path honours
  no format-track command, so the ROM effects the format
  the way the reference device model does: it writes every
  sector of the addressed track with the pattern E5h
  through ATA WRITE SECTORS. On the ATA path the sense
  mapping has no counterpart: a unit that fails IDENTIFY
  returns AH=60h, and an ATA error or a bounded-wait expiry
  during the fill returns AH=D0h, the same failure this
  service's READ/WRITE report. Pinned by CORE-IDE-FORMAT
  and CORE-IDE-FORMAT-ERRORS.

## VERIFY (nibble 1h)

Added 2026-12-10, from a live caller trace. With FORMAT
implemented, the DOS 3.3D installer's allocation phase
(領域確保) still did not complete: after formatting
part of the disk it walks the partition track by track
issuing **AH=01h** through the fixed-disk class, and the
walk only advances on success. The traced caller (the
installer's own code, register- and code-level evidence
on the emulator) loads AH=01h, AL = its stored class/unit
byte masked to 7 bits, CX = the track LBA's low 16 bits
with DX as the high word of a DX:CX pair it advances by
the sectors-per-track count each step, and loops over the
head count; on CF it leaves the walk through its error
path. So VERIFY is part of the same allocation contract
as FORMAT: one track per call, success AH=00h / CF=0.

- **Addressing** follows the arrival class, as for
  READ/WRITE: class 0 takes the LBA form, the LBA is
  (DL << 16) | CX; class 8 takes CHS parameters
  (CX = cylinder, DH = head, DL = zero-based sector).
  The track verified is the one containing the
  addressed LBA. No caller buffer is consumed.
- **The AH=21h form.** The same traced walk issues
  AH=21h (nibble 1h with the 20h bit) with class-8 CHS
  parameters immediately before each FORMAT call, one
  per track. It is served as VERIFY: the walk advances
  identically, and no other fixed-disk meaning for the
  20h bit is evidenced. Whether the genuine ROM gives
  21h a distinct shade (e.g. a format-availability
  check) is **UNVERIFIED**; a caller that needs the
  track freshly formatted issues FORMAT itself, as
  this one does. Also observed in the trace: the
  installer issues AH=8Eh a few times early on and
  ignores its AH=40h failure; it is left unsupported.
- **Returns.** Success AH=00h, CF=0. A unit that does
  not answer ready → AH=60h. An out-of-range LBA
  → AH=D0h. A device error → AH=D0h (the failure
  form this service's READ/WRITE use on the ATA path).
- **Evidence grade:** the function's existence and its
  register surface are caller-measured (above) plus the
  NP21W command inventory ("1h VERIFY — entry exists;
  register and range behavior UNVERIFIED"). The return
  forms are this service's own conventions, chosen to
  match FORMAT/READ on the same path. **Genuine
  UNVERIFIED**, including whether a CHS-form AH=81h
  exists; only the measured AH=01h form is implemented.
- **Implementation (this project, 2026-12-10).** VERIFY
  (AH=01h and AH=21h) issues one ATA VERIFY SECTORS
  command covering the addressed track and reports
  completion. Pinned by CORE-IDE-VERIFY.

## Initial fixed-disk class query contract

This is a project implementation target for NP21W compatibility, not a claim
about genuine PC-98 BIOS behavior. The NP21W service routes class bytes 00h
and 80h to its IDE/SASI handler. The IDE ROM's install entry registers both class-table
entries to the ROM's own service entry (segment D800h) by claiming
them while unclaimed (`../option-rom/spec-ide-rom.md`); POST itself
registers nothing for IDE. AL's low nibble selects a unit; this slice
supports units 0 and 1 on the primary channel (master/slave). Classes
1/3/7/9 remain the floppy class's, served by the main BIOS's own entry.
The unit reaches the ATA task file as bit 4 of 064Ch (`0xB0`/`0xF0` for
unit 1), and each unit has its own published geometry cache
(05F0h/05F2h/05F4h for unit 0, 05E6h/05E8h/05EAh for unit 1) and
`DISK_EQUIP` bit (bit 8/bit 9).

| Request | Input | Successful output | Failure |
|---|---|---|---|
| INITIALIZE | AH=03h, AL class/unit | Recheck both primary-channel units; set/clear only `DISK_EQUIP` bits 8/9; AH=00h, CF=0; preserve other registers | No separate no-media error |
| SENSE | AH=04h, AL=00h/01h/80h/81h | AH=0Fh for a mounted IDE disk; CF=0; other registers preserved | AH=60h, CF=1 if unit unavailable |
| Extended SENSE | AH=84h, AL=00h/01h/80h/81h | AH=0Fh; BX=logical sector size; CX=cylinders; DH=heads; DL=sectors/track; CF=0 | AH=60h, CF=1 if unit unavailable |
| READ | AH=06h, BX=byte length, ES:BP=destination | Read 512-byte sectors; AH=00h, CF=0; preserve other registers | AH=60h unavailable; AH=D0h range or ATA I/O failure |
| WRITE | AH=05h, BX=byte length, ES:BP=source | Write 512-byte sectors; AH=00h, CF=0; preserve other registers | AH=60h unavailable; AH=D0h range or ATA I/O failure |
| Unsupported request | Other AH low nibble | — | AH=40h, CF=1 |

For this first transfer slice, BX is a nonzero multiple of 512 bytes; BX=0,
partial-sector lengths, and requests larger than 64 KiB are unsupported and
return AH=20h, CF=1. Units 0 and 1 are supported; unit selection is AL's low
nibble for every service above (IPL boot remains fixed to unit 0). For class
00h (AL bit 7 clear), the 100 MB profile uses a 24-bit LBA in `DL:CX`, with CX as the low
word. For class 80h (AL bit 7 set), CX is the cylinder, DH the head, and DL
the zero-based sector within the track. Multi-sector requests advance across
sectors and heads, then cylinders. Range or ATA status errors return AH=D0h.
The transfer is PIO through 0640h and uses no DMA. Core tests cover LBA
multi-sector transfers and a CHS transfer crossing from cylinder 0/head 7 to
cylinder 1/head 0, plus a two-sector WRITE with the adjacent sector guarded.
The service waits for DRQ and command completion with finite polling bounds;
ATA ERR, absent status, or a wait timeout returns AH=D0h/CF=1. CPU tests
inject ERR and persistent BSY on data commands to verify these error exits.

For the supplied 100 MB HDI, its header records 512-byte sectors, 17 sectors
per track, 8 heads, and 1505 cylinders. The expected extended SENSE tuple is
`BX=0200h`, `CX=05E1h`, `DH=08h`, `DL=11h`. These are image-header values;
their agreement with NP21W's runtime IDENTIFY response is not directly
observed yet. Committed Unicorn cases model sector PIO with synthetic sectors;
the separate read-only probe above checked sector zero from the supplied HDI.
Whether these queries suffice for DOS FORMAT to list the disk remains
UNVERIFIED; do not claim enumeration until tested.

## Fixed-disk IPL boot (primary-master unit 0)

After the floppy IPL attempt (`spec-fd-ipl.md`) returns without booting,
POST far-calls the IDE ROM's boot entry
(`../option-rom/spec-ide-rom.md`), which attempts fixed-disk IPL boot
from primary-master unit 0 when the ROM's own initialise probe found
the disk. The attempt is gated on that probe result, not on the shared
`DISK_EQUIP` bit: under the dense publication rule bit 8 of the word
may belong to a co-resident SASI ROM that owns the fixed-disk classes,
and the IDE attempt follows the IDE device, not the bitmap:

- **Load address and size**: reads 1024 bytes (LBA 0 and LBA 1, two 512-byte
  sectors) via ATA PIO into physical `1FC00h` (`1FC0:0000`), matching the
  measured fixed-disk IPL1 entry in `boot-sequence.md` II-A.
- **IPL1 signature check**: transfers control only when bytes `+04h..+07h` of
  the loaded sector match `"IPL1"` (`49h 50h 4Ch 31h`); an unformatted or
  non-IPL1 fixed disk leaves `0000:0584h` unchanged (`00h`) and falls through
  to ROM BASIC.
- **Boot-device publication**: on a successful read and signature match, writes
  `80h` to `0000:0584h` (`DISK_BOOT`) before transferring control.
- **Entry state**: `CS:IP = 1FC0:0000`, `DS = 0000`, `BP = 0000`, `IF = 1`.
- **Failure / fallback**: if primary-master unit 0 is not present or the PIO
  read fails (ATA ERR or timeout), `0000:0584h` is left unchanged (`00h`) and
  POST falls through to ROM BASIC.

## Enumeration behavior required by this slice

1. POST selects the primary channel through 0432h and the master at 064Ch.
   Status 00h or FFh before the command means no usable selected device for
   this emulator slice. Otherwise POST waits with a finite bound for any
   existing BSY state to clear, issues IDENTIFY DEVICE at 064Eh, and again
   waits with a finite bound. A valid response has neither ERR nor BSY set,
   has DRQ set before transfer, supplies 256 words through 0640h, then clears
   BSY and DRQ. Absent or failed responses do not advertise a disk. Other
   reset/unready status details remain UNVERIFIED.
2. On a valid response, the IDE ROM's initialise sets bit 8 of
   `DISK_EQUIP` at 055Ch - this service's unit-0 bit under the dense
   publication rule - clearing exactly that bit first and preserving
   all other bits; without a valid response it clears only bit 8, and
   it also publishes the probed geometry in the cache at
   `0000:05F0..05F5h` (zeros when no disk answers). Publication happens
   only while this service owns classes 0/8; when a SASI ROM has
   claimed the classes first (POST runs its install before the IDE
   ROM's), this service publishes nothing in 055Dh. The bit is this
   project's contract, not a genuine-ROM claim. The initial fixed-disk
   query contract above governs the service; the ROM sheet governs
   when classes 0 and 8 are claimed.
3. The BIOS reads IDENTIFY data during POST, INITIALIZE, or extended SENSE.
   READ and WRITE transfer only the requested sectors. No other disk data is
   modified by these commands.
4. The DOS FORMAT utility can query the selected class/device and display the
   IDE HDD as an available target. Which exact INT 1Bh commands the utility
   uses, what drive label/geometry it displays, and whether it requires a
   formatted medium are still UNVERIFIED and must be measured in NP21W.
5. With no IDE image attached, no HDD target is advertised. A present but
   unready or unsupported image must follow a measured error path; do not
   invent its status.
6. The verification path must run the project BIOS under an environment where
   its reset and INT 1Bh entries are active (qemu-pc98 TCG or NP21W without
   HLE overrides), boot the DOS image, inspect FORMAT's target list, then
   exit without executing a format.

## Open SPEC measurements
- Confirm which boot device produced `0584h=0080h` in the isolated profile and
  whether the copied DOS floppy boots under the project BIOS.
- Determine which INI file(s) the MCP executable loads; align their test-image
  settings and ensure only one emulator instance owns each image.
- Measure the FORMAT utility's exact BIOS calls and the minimum BIOS
  enumeration/geometry responses needed for its HDD row.
- Measure class/unit encoding, `AH=03h`, `AH=04h`/`84h`, work-area changes,
  register preservation, and carry/status behavior with absent, present, and
  unready IDE images.
- Verify the 100 MB image's reported geometry and sector size; keep unsupported
  geometry behavior UNVERIFIED until observed.
- Measure FORMAT's exact caller sequences (DOS FORMAT and
  the DOS 3.3D installer); the register-level contract is
  specified in section FORMAT and implemented in the IDE
  ROM.
- Verify the IDE handler at runtime where the project reset and INT 1Bh paths
  are active.

Reference source may establish interfaces and observable contracts only; no
reference code or byte sequences may be copied into this repository or shipped
ROMs.
