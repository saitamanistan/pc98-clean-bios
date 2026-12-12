# Minimal boot — test specification

The paired test spec for `spec/bios/minimal-boot.md`. This
document specifies the verification cases for the minimal
milestone (M0): for each case — setup, stimulus, observable
assertion, pass criterion. It is a specification of tests,
not test code; the harness form (probe/qtest style, per
`tests/README.md` and `spec/bios/INDEX.md`) is chosen when the
cases are implemented.

Conventions, inherited from `spec/bios/INDEX.md`:

- Assertions encode the SPEC only. A value the spec marks
  UNVERIFIED is recorded by the test, never asserted.
- Probes run under TCG, not the qtest accelerator (the BIOS
  boot path's device-timing waits do not complete under the
  virtual clock).

## 1. Environment matrix

The project's differential matrix (launch plan §5): the
same case runs across execution environments so a failure
separates into core/emulator-side vs BIOS-side.

| ID | Environment | Role |
|---|---|---|
| E1 | NP2kai + genuine ROM | Oracle — **later generations only**: NP21W's model line starts at the VF generation (`spec/models.md` §0). There is no oracle for the original generation in this matrix |
| E2 | qemu-pc98 fork + genuine ROM (via `-L`) | The bridge configuration: genuine BIOS on the fork's core |
| E3 | qemu-pc98 fork + current free BIOS | Baseline. Note: its bank-2 BASIC is the stub, not the in-tree BASIC — cases that need the real BASIC say so |
| E4 | qemu-pc98 fork + new BIOS (this project) | The target |
| E5 | CPU-only harness (Unicorn-style, as in `basic/`) | Core-only cases; no devices beyond the harness stubs |

Original-generation caveat, stated once for the whole
matrix: the genuine ROM available to E1/E2 is of the later
(VX-era unified) generation (`spec/models.md` §4/§6), and
no original-generation dump or emulator model is on hand.
Cases run in the *original-generation configuration* are
therefore specified against this project's spec sheets, with
genuine-side values recorded rather than oracle-checked;
cases run in the *later-generation configuration* can be
oracle-checked against E1/E2. Each case below states which
configuration it belongs to.

## 2. Cases

### MB-1 — Boot to BASIC (no disk)

- Configuration: original-generation behaviour, target E4
  (bank 2 = the in-tree BASIC build). Baseline comparison:
  E3 with bank 2 replaced by the same in-tree BASIC build
  (via the fork's `basic-rom` property or the equivalent
  split-file replacement) — the BASIC build is identical,
  so the screens must match.
- Setup: firmware set = the minimal image; no floppy
  drive attached (the M0 default configuration — kaz,
  2026-12-03); no fixed disk.
- Stimulus: power-on; when the files prompt
  (`How many files(0-15)?`) appears, answer it with Enter.
  (Revision, 2026-12-03: as first written this case asked
  for the banner after power-on alone, but the in-tree
  BASIC's no-program cold path prints the files prompt
  and blocks on a key read before the banner — measured
  behaviour of the consumer, `basic/src/entry.S` and its
  harness cold cases; the genuine resting state is
  likewise the files prompt, `boot-sequence.md` II-A.
  The prompt is therefore an asserted intermediate state
  and the Enter is part of the stimulus.)
- Assertions: within a bounded time after power-on, text
  VRAM page 0 shows the files prompt; after the Enter,
  the BASIC's banner (the "N-88 BASIC(86) compatible"
  banner the in-tree build prints, per `basic/STATUS.md`)
  followed by the `Ok` prompt; the machine has taken the
  BASIC fallback of `spec/bios/minimal-boot.md` §6 (not an IPL
  path).
- Pass: banner and `Ok` present, and the E4 screen matches
  the E3-with-same-BASIC screen cell for cell outside the
  reference POST's own screen furniture (next note).
  (Revision, 2026-12-04: as first written the comparison
  was unqualified cell-for-cell. Measured on E3, its POST
  (the later generation's ITF) prints two furniture lines
  before the handover - `MEMORY 640KB + 15360KB OK` and
  `BIOS DIAGNOSTICS OK   TAB: SETUP` - and the BASIC's own
  printing overwrites only the head of each line, leaving
  the tails ` + 15360KB OK` and `TAB: SETUP` standing next
  to `Disk version` and the files prompt. That furniture is
  the reference POST's, not the consumer's and not the
  minimal set's (the setup branch is out of scope,
  `spec/bios/minimal-boot.md` section 2), so the comparison
  blanks the two tails - everything past the BASIC's own
  text on lines 1-2 - in both screens and compares the
  rest strictly. The furniture text itself is recorded
  here, not asserted.)

### MB-2 — Typed input echoes; a one-line program runs

- Configuration: as MB-1, continuing from its end state.
- Setup: MB-1 completed (BASIC at the `Ok` prompt, i.e.
  after the files prompt was answered with Enter).
- Stimulus: inject the keystrokes `print 8/2` + Enter
  through the machine's keyboard path (device-level key
  injection; the mechanism is the harness's choice, the
  stimulus is fixed at the key level).
- Assertions: the typed line echoes into text VRAM as it
  is typed (the BASIC's line editor at work, fed by
  INT 18h AH=00h); after Enter, a result line `4` appears
  and a fresh `Ok` prompt follows (the in-tree BASIC's
  measured direct-mode behaviour, `basic/STATUS.md`).
- Pass: echo, `4`, and the returning `Ok` all present, in
  order. This is the end-to-end case for the whole minimal
  set: POST, display layout, keyboard ISR + buffer,
  AH=00h, handover.

### MB-3 — FD IPL hand-off state

**DEFERRED (2026-12-03):** FD boot is out of M0 scope —
kaz's FDD-less decision (`spec/bios/minimal-boot.md` §6).
This case belongs to the FDD generation stage and is kept
written for it; the registry marks it deferred.

- Configuration: two variants.
  - MB-3a (later-generation configuration; E4, with E1/E2
    as oracle): assert the measured entry state.
  - MB-3b (original-generation configuration; E4):
    record-only — the entry state is UNVERIFIED for this
    generation (`spec/bios/minimal-boot.md` §6).
- Setup: a bootable floppy — a raw 2HD image
  (77 cylinders x 2 heads x 8 sectors x 1024 bytes; the
  fork FDC presents it as N=3) — whose IPL is a probe in
  the pair-probe style of `spec/bios/INDEX.md`: it records its
  entry registers, the boot-device cell [0584h] and two
  load-size sentinels planted in the image to a fixed
  physical address, writes a done magic, and halts.
- Stimulus: power-on with the floppy inserted.
- Assertions (MB-3a): the measured contract of this
  medium class (`spec/bios/boot-sequence.md` I-3 / II-A):
  entry CS = 1FE0h, DS = 0000, BP = 0000, IF = 1;
  [0584h] = 90h; the load is 512 bytes (the sentinel at
  image offset 510 is present at load+1FEh, the sentinel
  at image offset 1022 is absent at load+3FEh). Recorded,
  never asserted: ES, SS:SP, AX, BX, CX, DX, SI, DI —
  class-dependent leftovers (the genuine 2HD-class values
  are recorded in `boot-sequence.md` II-A). (Revision,
  2026-12-03: the first-written assertion set was the
  128-byte-sector class measurement from NP2kai, whose
  leftovers — ES = 0000, SP = 00FAh, BX = 04E0h,
  DX = 0672h — do not hold for this case's 2HD medium;
  the two classes share only the asserted core, so the
  assertions are now stated for this case's class.)
  (MB-3b): the same fields are recorded to the case log
  and compared against nothing.
- Pass (MB-3a): every asserted field matches. (MB-3b):
  the probe ran and recorded — the case exists to produce
  the numbers `boot-sequence.md` will later settle.

### MB-4 — Fallback behaviour

**DEFERRED (2026-12-03):** as MB-3 — both variants belong
to the FD stage. (MB-4a's earlier open question stands
recorded for that stage: in the baseline runs the
reference environment also did not fall through within the
case budget on the unformatted image, and whether that was
VM load or media behaviour was not determined. The case is
not forced green.)

- MB-4a (unreadable FD): setup as MB-3 but the floppy is
  one from which no IPL sector can be read in any medium
  class (the harness form: a D88 whose track 0 is
  unformatted — no readable sector ID at cylinder 0).
  (Revision, 2026-12-03: as first written this case said
  "the first sector is not a bootable IPL", implying a
  readable data disk falls through. The measured boot
  model has no bootability signature check —
  `spec/bios/boot-sequence.md` I-3: a class succeeds iff its
  sectors read, so a readable data-disk sector is
  entered, not rejected; its own code then reports
  itself, as real data disks do. The fall-through
  contract is about read failure.) Stimulus: power-on.
  Assertion: the machine reaches the BASIC banner + `Ok`
  (as MB-1, through the files prompt) within the same
  bounded time as MB-1 — the IPL attempt must fail
  through, not hang. The exact genuine-side timeout is
  UNVERIFIED; the bounded-time assertion is the testable
  contract. Pass: MB-1's end state reached inside the
  bound.
- MB-4b (bootable FD wins): setup as MB-3a. Assertion:
  the probe's done magic appears and the BASIC banner
  never does — a bootable IPL suppresses the fallback.
  Pass: magic present, banner absent.

### MB-5 — Keyboard read semantics (the BASIC's contract)

- Configuration: E4 and E5 (the case is core+BIOS only);
  E2 as the genuine-side reference where the probe can
  boot. (Revision, 2026-12-03: the fork-leg probe reaches
  the machine through the FD boot path, which is deferred
  with the FD stage — kaz's FDD-less decision. The case's
  keyboard contract stays in M0 scope and is exercised on
  E5 as CORE-KBD-READ and CORE-KBD-BLOCK
  (`tests/harness/`); the fork leg stays expected-red with
  that reason until the FD stage lands.)
- Setup: a probe IPL (as MB-3) that issues INT 18h
  AH=00h twice and records both return values and a
  progress marker between the calls.
- Stimulus: boot with no keys queued; after a fixed
  delay, inject one key (`A`); after the first read
  returns, inject a second key (`B`).
- Assertions: the progress marker shows the first AH=00h
  still blocked before the first injection (a read with
  an empty buffer does not return); the first read
  returns 61h, the second 62h — the unshifted letter
  keys `a` and `b` return their lowercase ASCII codes
  (measured on E2, 2026-12-03) — FIFO order through the
  buffer, including a key that arrives while a read is
  pending.
- Pass: block-then-return behaviour and both codes, in
  order.

### MB-6 — Display layout the BASIC writes into

- Configuration: as MB-1.
- Setup: MB-1 completed.
- Stimulus: none (read-back only).
- Assertions: the banner characters sit in text VRAM as
  character words at A000:cell*2 with attribute byte E1h
  at A000:2000h+cell*2 — the layout the in-tree BASIC's
  machine layer writes (`basic/src/mdl_qemu.S`) — and a
  screendump of the text screen shows the same text (the
  GDC is displaying the page the BASIC wrote).
- Pass: VRAM layout and screendump agree with the banner
  MB-1 asserted. This case pins the handover surface:
  the new BIOS must leave the text display in exactly the
  state the unmodified BASIC expects.

### MB-IDE-READ - Project BIOS IDE detection and first-sector read

- Configuration: E4 project bank set on qemu-pc98 under TCG.
- Setup: attach a synthetic 100 MiB raw IDE disk as primary master and a 2HD raw floppy containing `probe-ide.S`.
- Stimulus: POST probes IDE; the floppy IPL probe invokes INT 1Bh AH=84h, then AH=06h for one sector at LBA 0.
- Assertions: `DISK_EQUIP` bit 8 is set; class 00h and 80h point to F800h; INT 1Bh points to the project router; AH=84h returns 512-byte sectors, nonzero geometry, and CF=0; AH=06h returns AH=00h/CF=0 and the destination bytes equal the synthetic disk's first sector. The disk hash is unchanged.
- Pass: every assertion matches. Geometry is checked for validity rather than a fixed CHS tuple because qemu-pc98's raw backend supplies its own IDENTIFY geometry.

### Case × environment summary

(Revision, 2026-12-03: MB-3a/MB-3b/MB-4a/MB-4b are
deferred with the FD stage; the rows below describe the
FD-stage matrix.)

| Case | E1 oracle | E2 genuine on fork | E3 baseline | E4 target | E5 CPU harness |
|---|---|---|---|---|---|
| MB-1 | — (no original-gen oracle) | record | compare (same BASIC build) | **assert** | — |
| MB-2 | — | record | compare | **assert** | — |
| MB-3a | assert (later-gen) | assert | assert | **assert** | record |
| MB-3b | — | — | record | record | record |
| MB-4a | — | record | compare | **assert** | — |
| MB-4b | assert (later-gen) | assert | assert | **assert** | — |
| MB-5 | — | reference | compare | **assert** | **assert** |
| MB-6 | — | record | compare | **assert** | — |
| MB-IDE-READ | - | - | - | **assert** | - |

## 3. Explicitly NOT covered

Everything outside the minimal set of
`spec/bios/minimal-boot.md` §9, from the verification side:

- DOS boot (any version), FORMAT enumeration, and fixed-disk boot. MB-IDE-READ covers only IDE POST, geometry query, and LBA 0 READ.
  only the IPL-load path of MB-3/MB-4 is exercised.
- FD boot itself (MB-3/MB-4) in this milestone — deferred
  to the FDD generation delta (kaz, 2026-12-03); the M0
  configuration is FDD-less.
- Fixed-disk boot, option ROMs, and the post-IPL
  continuation service (E800:0002).
- INT 19h / 1Ah / 1Ch / 1Dh / 1Fh services — the census
  pair tests in `tests/test-*.c` cover the defect units
  among them; this spec adds nothing there.
- Graphics (either GDC screen), LIO functions, kanji/KCG,
  gaiji, buzzer conformance (its pair test exists:
  `tests/test-18-17-18.c`), cursor-shape details beyond
  MB-6's layout check.
- Memory switches, DIP switches, the setup screen.
- Later generations' deltas (PEGC, ITF behaviour, the
  extension dispatch regime) except where MB-3a/MB-4b use
  the later-generation configuration as the oracle-backed
  variant.
- Timing equivalence (boot duration, key latency) beyond
  MB-4a's bounded-time assertion; performance is not a
  conformance axis for M0.
- The C size spike: it is a measurement with a recorded
  result (`spec/bios/minimal-boot.md` §8), not a test case, and
  has no pass/fail in this spec.
