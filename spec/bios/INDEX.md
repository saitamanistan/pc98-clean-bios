# BIOS spec/test pairs — index

This index covers the main-BIOS sheets in this directory
(`spec/bios/`). For the map of the whole specification tree,
see `../README.md`.

Hand-off material for the confirmed BIOS defects from the call
census (phase 3, `../../bios-call-census-phase3.md` §5.1/§6).
Kaz's design (2026-12-03): every defect unit gets a **pair** — a
specification sheet and a test that encodes the contract — so
any implementer (human, Codex, another agent) can verify an
implementation against the spec by running the test. Test-first:
the tests are written from the spec, never from the current
implementation's behaviour, and the implementation comes later.

The hand-off material is committed in this repository (the
sheets and tests live here); the fork-baseline run record at
the end of this index is the historical baseline, and the
clean-suite coverage audit below is the current state.

## Companion spec documents

- `implementation-status.md` — the census of what is
  not yet in the BIOS (main BIOS, ITF, option ROMs):
  absent / stub / done-but-unmerged / divergent, with
  the blocker for each item. Census dated 2026-12-10
  against `main` 827e367; re-checked against the
  dispatch code, the sheets, and `tests/cases.json`.

- `harness-timer.md` — the Unicorn harness's test-system model
  for the periodic PIT/PIC IRQ0 (instruction-based virtual clock,
  mask/EOI/in-service semantics, opt-in delivery). Not a firmware
  contract; the firmware side is `spec-1c-02.md` and the timer
  entries in `spec-1a-1c.md`. Its test side is
  `CORE-TIMER-FREERUN` plus `TimerIrqTests`.

- `harness-gui-back-console.md` — GUI Back Console & Interactive
  Debugger specification (Issue #43): live 640×400 screen, PC-98
  special keys, access lamps (including COM1 TX/RX and FM OPNA),
  memory write-heatmap, single-step & execution/memory/I/O-port
  breakpoints, tabbed HEX Dump / File View & Edit, and Disk Explorer.

- `spec-1b-ide.md` — NP21W-targeted IDE POST, query, and sector PIO contract;
  genuine BIOS behavior remains UNVERIFIED. Eight IDE cases cover POST,
  INITIALIZE/SENSE, geometry, LBA/CHS READ, WRITE, ATA errors, and invalid requests.
  qemu-pc98 TCG executed project POST/READ against a cloned HDI payload;
  the checked-in runtime case build, DOS prompt, and FORMAT enumeration remain open.

- `boot-sequence.md` — the boot-sequence specification
  (milestone M1-2): Part I is the original PC-9801's boot
  sequence as the base spec; Part II records the VM/VX and
  9821/ITF generations as delta sections, including the
  measured IPL entry states and the E800:0000/0002 hand-back
  service. Not a pair document — its test side is the boot
  regression gate — and its UNVERIFIED items are listed where
  they stand.
- `spec-fd-ipl.md` — the FD IPL stage sheet for the FDD
  generation delta: the IPL load and entry contract, the
  boot-device publication, the fall-through, the INT 1Bh
  surface the stage registers, and the scope boundary that
  leaves fixed-disk IPL to the registered disk-firmware
  path. Its test side is the deferred MB-3/MB-4 and CORE-FD-*
  cases.

- `spec-dos-fixed-entry.md` — the two addresses NEC
  MS-DOS hard-codes in the FD80 page (the FD80:091Eh
  return-to-BIOS exit target and the FD80:27ECh INT 1Eh
  seat), the DOS-side evidence across the 3.3C/3.3D/
  5.00A/6.20 IO.SYS binaries, and the entries this BIOS
  deliberately provides there (a warm re-entry island
  in the BASIC cold image; a safe-return thunk in the
  tail gap). Not a pair document in the (INT, AH)
  sense — its test side is the CORE-DOS-ENTRY-* cases.
  The exit's invoker is unidentified and the sheet says
  so.

## Pair format

**Unit.** One (INT, AH) value, or a tight group that shares one
dispatch entry or one mechanism (the INT 19h vector set; the
buzzer start/stop pair; the INT 1Bh VERIFY flag forms). Units
are listed below in the phase-3 priority order.

**Spec sheet** — `spec-<int>-<ah>.md` (e.g. `spec-18-1b.md`),
technical content only:

- Identity: what the function is.
- Genuine provision — evidence: why the genuine BIOS is known
  to provide it (census phase-3 classification; register-level
  facts measured from the genuine handler's observable
  contract where the pair work needed them).
- Inputs: the register contract.
- Outputs / return convention: result registers and CF.
- Work-area side effects: BIOS work-area cells written.
- Caller expectations: census frequency and what callers rely
  on.
- Free BIOS status at the baseline commit (1ef291a74a).
- UNVERIFIED: parts of the contract the census could not
  settle, marked explicitly rather than guessed. A test never
  asserts an UNVERIFIED fact; probes may record such values
  for later analysis.

Clean-room rule: spec sheets state spec-level facts only
(function existence, register in/out contract, return
conventions, work-area effects). No implementation code is
transcribed or paraphrased from the genuine ROM or NP21W, in
either direction.

**Test** — `test-<int>-<ah>.c`, in the fork's qtest style,
meant to be compiled into `tests/qtest/pc98-machine-test.c`:

- The test boots a raw 2HD floppy image whose first sector is
  a small hand-assembled probe IPL (assembly source in
  `probes/probe-*.S`, byte array embedded in the test). The
  probe sets up its own segments, issues the unit's BIOS
  calls, stores the observed results at physical 0x70000,
  writes the done magic 0xD00D there last, and halts.
- The shared helper `test-probe-common.h` (`pc98_probe_run`)
  builds the image, boots it, polls for the magic, and hands
  the result block to the test.
- Assertions encode the SPEC contract only (return registers,
  CF, work-area effects, hardware-observable state).
- Wiring: paste `test-probe-common.h` and the test file into
  `pc98-machine-test.c` before `main()`, and add the
  `qtest_add_func()` line given at the end of each test file.

**Red/green convention.** A defect's test is EXPECTED RED on
the current build (baseline 1ef291a74a): red confirms the pair
detects the defect. Green on the baseline would mean the pair
disagrees with the census classification — that is a finding
to investigate and record here, never a reason to adjust the
test to match the implementation. After an implementation
lands, the same test must turn green without modification.

## Unit list (phase-3 priority order)

Status key: spec ✓ = sheet written; test ✓ = test written and
run against the baseline; result = red (expected) / green.

| # | Unit | Spec | Test | Result vs 1ef291a74a |
|---|------|------|------|----------------------|
| 1 | INT 18h AH=18h buzzer stop | spec-18-18.md ✓ | test-18-17-18.c ✓ (pair unit) | **red** (expected) |
| 2 | INT 18h AH=17h buzzer start | spec-18-17.md ✓ | test-18-17-18.c ✓ (pair unit) | **red** (expected) |
| 3 | INT 18h AH=0Fh display area multiple | spec-18-0f.md ✓ | test-18-0f.c ✓ | **red** (expected) |
| 4 | INT 19h AH=00h RS-232C | spec-19-00.md ✓ | test-19-set.c ✓ (vector unit) | **red** (expected) |
| 5 | INT 19h AH=04h RS-232C receive | spec-19-04.md ✓ | test-19-set.c ✓ | **red** (expected) |
| 6 | INT 18h AH=1Bh KCG access mode — **first fix candidate** (only boot-window defect) | spec-18-1b.md ✓ | test-18-1b.c ✓ | **red** (expected) |
| 7 | INT 19h AH=03h RS-232C | spec-19-03.md ✓ | test-19-set.c ✓ | **red** (expected) |
| 8 | INT 19h AH=02h RS-232C | spec-19-02.md ✓ | test-19-set.c ✓ | **red** (expected) |
| 9 | INT 19h AH=01h RS-232C | spec-19-01.md ✓ | test-19-set.c ✓ | **red** (expected) |
| 10 | INT 1Bh AH=01h/21h/31h floppy VERIFY | spec-1b-01.md, spec-1b-21.md, spec-1b-31.md ✓ | test-1b-verify.c ✓ | **red** (expected) |
| 11 | INT 1Ah AH=19h / AH=1Ah banked device fn | spec-1a-19.md, spec-1a-1a.md ✓ | tests/harness CORE-1A-GATES (clean suite) | — |
| 12 | INT 19h AH=06h RS-232C | spec-19-06.md ✓ | test-19-set.c ✓ | **red** (expected) |
| 13 | INT 18h AH=4Ah LIO graphics | spec-18-4a.md ✓ | — (parameter contract UNVERIFIED) | — |
| 14 | INT 1Ah AH=17h (+97h) banked device fn nibble 7 | spec-1a-17.md, spec-1a-97.md ✓ | tests/harness CORE-1A-GATES, CORE-1A-PRESENT (clean suite; the present-state protocol measured 2026-12-06) | — |
| 15 | INT 1Ah AH=F0h / AH=F1h bank aliases | spec-1a-f0.md, spec-1a-f1.md ✓ | tests/harness CORE-PRT-INIT, CORE-PRT-WRITE (clean suite) | — |
| 16 | INT 19h AH=05h RS-232C | spec-19-05.md ✓ | test-19-set.c ✓ | **red** (expected) |
| 17 | INT 1Bh AH=52h diagnostic READ (+02h form) | spec-1b-52.md ✓ | test-1b-verify.c ✓ | **red** (expected) |
| FDD | INT 1Bh floppy class: SENSE, READ ID, transfers, FORMAT, MODE SET, unit map, error returns | spec-1b-fdd.md ✓ (Ref-observed, UNVERIFIED vs genuine) | tests/harness CORE-FD-* | all pass |
| IDE | POST IDENTIFY, INITIALIZE, SENSE, extended SENSE, sector READ/WRITE, error exits | spec-1b-ide.md (NP21W compatibility; genuine behavior UNVERIFIED) | eight CORE-IDE-* cases | all pass in Unicorn; NP21W HLE prevents project-ROM runtime attribution |
| CF | INT 1Fh: AH=CDh CF=0 contract + AH=90h extended-memory block move | spec-1f-cd.md ✓ / spec-1f-90.md ✓ | CORE-INT1F-NOOP / -DISPATCH / -MOVE-LOW / -MOVE-EXT / -MOVE-WRAP / -MOVE-LIMIT | all pass |
| CMT | INT 1Ah AH=00h-05h cassette group - cassette load item (original generation) | spec-1a-cmt.md ✓ (+ ../basic/statements/cassette-load.md) | - (item spec; test pair at implementation) | - |

Spec sheets: 23 (22 defects + the CF-contract item; the
VERIFY flag forms and the 97h alias get their own sheets as
listed). Test units written in this batch: 5 files covering
units #1–#10, #12, #16, #17 (the INT 19h set is one file; the
buzzer pair is one file).

## Clean-suite coverage audit (2026-12-05)

The unit list above records each pair's status against the
**fork baseline** (1ef291a74a): the `tests/test-*.c` files
assert the contracts against the fork's bundled BIOS inside
the fork's qtest harness, and they are not wired into this
repository's own runner. This audit records, for every
census sheet, whether an executable test runs against
**this** BIOS in the clean suite (`tests/cases.json`, core
layer unless noted), so the coverage state is explicit
rather than implied by the pair list.

| Sheet(s) | Clean-suite test | State |
|---|---|---|
| spec-18-17.md + spec-18-18.md (buzzer pair) | CORE-BUZZER | expected-red: not implemented; fails on the missing port-37h BSR writes, the value the census predicts |
| spec-18-0f.md | CORE-DISP-AREA-MULT | expected-red: not implemented; the four parameter cells keep their sentinels |
| spec-18-1b.md | CORE-KCG-MODE | expected-red: not implemented; CRT_MODE bit 3 and port 68h never change |
| spec-18-14.md (font pattern read) | CORE-FONT-READ-ANK, CORE-FONT-READ-KANJI | deferred: not implemented, and the core harness models no font ROM / CG store a pattern could be read from; the registry entries pin the contracts |
| spec-18-1a.md (gaiji definition) | CORE-FONT-GAIJI | deferred: as spec-18-14.md — no CG store model in the core harness; the registry entry pins the register/read-back contract |
| spec-19-00.md … spec-19-06.md (vector set) | CORE-RS232C-SET | expected-red on AH=03h–06h only (deviation D1, `../basic/statements/serial-output.md`); AH=07h and the gated AH=02h already match; AH=00h/01h returns recorded (UNVERIFIED) |
| spec-1b-01.md, spec-1b-21.md, spec-1b-31.md (VERIFY) | CORE-FD-VERIFY | deferred with the FD stage (`spec-fd-ipl.md`): the FD class registration lands there; the case function is written and fails on CF today |
| spec-1b-52.md (diagnostic READ) | CORE-FD-DIAGREAD | deferred with the FD stage, as CORE-FD-VERIFY |
| spec-1f-cd.md (CF-contract item) + spec-1f-90.md (AH=90h block move) | CORE-INT1F-NOOP / -DISPATCH / -MOVE-* | **pass** (implemented 2026-12-09 on bios/int1f-move: real INT 1Fh handler, CF=0 dispatch + AH=90h move) |
| spec-18-4a.md | CORE-GFX-MODE | **pass** (settled state contract; also part of the graphics group below) |
| spec-1a-cmt.md (cassette group) | CORE-CMT-OPEN / -RECV / -XMIT / -LOAD (+ -LOAD-TRUNC, -LOAD-BIG) | **pass** (project assignments, original generation) |
| spec-1c-00.md, spec-1c-01.md (calendar) | CORE-CAL-READ, CORE-CAL-WRITE | **pass** (measured 2026-12-05: the uPD4990A serial protocol on ports 20h/33h, the reversed 6-byte BCD block) |
| spec-1c-02.md, spec-1c-03.md (interval timer) | CORE-TIMER-SET, CORE-TIMER-CONT, CORE-TIMER-IRQ, CORE-TIMER-NOOP | **pass** (measured 2026-12-05: count/vector stores, PIT 10 ms, IRQ0 unmask, the countdown delivery through INT 07h) |
| spec-1a-10.md, spec-1a-11.md, spec-1a-12.md, spec-1a-30.md (printer) | CORE-PRT-INIT, CORE-PRT-WRITE, CORE-PRT-STATUS, CORE-PRT-STRING | **pass** (measured 2026-12-05) |
| spec-1a-bank.md (dispatch, stubs, B4h) | CORE-1A-DEFAULT, CORE-1A-STUBS, CORE-1A-GATES, CORE-1A-PRESENT; CORE-1A-PNP deferred | **pass** for the dispatch/stub/gate contracts and the 2026-12-06 present-state contracts; CORE-1A-PNP deferred: AH=B4h delegates to the banked PnP module, a separate-bank item, contract UNVERIFIED without it |
| spec-1a-17.md, spec-1a-97.md | CORE-1A-GATES, CORE-1A-PRESENT | **pass** for the full measured contract (gate on [0458h] bit 1 alone, device-absent no-op, the adapter test, the mode-set sequence and the status transform, measured 2026-12-05/06); implemented |
| spec-1a-19.md, spec-1a-1a.md | CORE-1A-GATES, CORE-1A-PRESENT | **pass**: nibble 9 measured as the full printer-mode readout (AH = 01h | current-mode bit | [05B3h] bits 7:5 under [0458h] bit 1) and nibble A as two device writes + the printer initialize + the mode-bookkeeping clears; both implemented (measured 2026-12-05/06) |
| spec-parallel-1284.md (the 140h IEEE 1284 block) | CORE-1A-PRESENT, CORE-POST-1284 | **pass**: the device sheet the harness stub implements; POST's bit-4 flip probe publishes [0458h] bit 1 / [05B3h] bit 7 (the genuine POST's own probe stays an inference — the from-reset rig limit) |
| spec-1a-f0.md, spec-1a-f1.md | CORE-PRT-INIT, CORE-PRT-WRITE | **pass**: the nibble-0 / nibble-1 handlers' contracts are settled in spec-1a-10.md / spec-1a-11.md and the F0h/F1h (and 90h/91h, B1h) aliases are measured identical |

Graphics group: the "no test pairs yet" note in the next
section predates the core layer. AH=40h–49h and AH=4Ah are
covered by the CORE-GFX-* cases and pass. AH=4Dh
(spec-18-4d.md, 9821 generation) has no case; it belongs to
that generation's delta.

## Graphics (LIO) sheets — spec only, no test pairs yet

Added 2026-12-04 at kaz's instruction: one sheet per function
of the INT 18h graphics set (AH=40h–4Dh), written from the
census provision inventory, the TDB BIOS 1992 ch. 4 contracts
(auxiliary source; OCR-level, cross-checked against the free
implementation where one exists) and the free BIOS's status.
The genuine ROM governs any disagreement; parts the sources
could not settle are marked UNVERIFIED in each sheet, so no
test pairs are written for this group yet.

| Unit | Sheet |
|---|---|
| INT 18h AH=40h graphics display start | spec-18-40.md |
| INT 18h AH=41h graphics display stop | spec-18-41.md |
| INT 18h AH=42h display mode / area set | spec-18-42.md |
| INT 18h AH=43h palette register set | spec-18-43.md |
| INT 18h AH=44h border colour set | spec-18-44.md |
| INT 18h AH=45h dot write | spec-18-45.md |
| INT 18h AH=46h dot read | spec-18-46.md |
| INT 18h AH=47h line / rectangle draw | spec-18-47.md |
| INT 18h AH=48h circle / arc draw | spec-18-48.md |
| INT 18h AH=49h graphic character draw | spec-18-49.md |
| INT 18h AH=4Ah drawing mode set | spec-18-4a.md (defect unit #13 above; TDB identity added 2026-12-04) |
| INT 18h AH=4Dh 256-colour (PEGC) mode control | spec-18-4d.md |

AH=4Bh/4Ch/4Eh/4Fh are not provided (bare returns) and have
no sheets; they are recorded in bios-functions.md.

Units without tests yet are blocked on UNVERIFIED contract
parts, not on effort: their sheets say exactly what must be
measured on the genuine ROM before assertions can be written.

## Font-access sheets — spec written, cases deferred

Added 2026-12-05 at the owner instruction: the font-access pair
behind kanji display — INT 18h AH=14h (font pattern read,
`spec-18-14.md`) and AH=1Ah (user-character / gaiji
definition, `spec-18-1a.md`) — with the KCG access mode
(AH=1Bh, `spec-18-1b.md`) as the related mode switch. Both
functions are provision class P, sit outside the minimal
set (`minimal-boot.md` §5) and are unimplemented at
fc6e212. Their clean-suite cases are registered deferred:
the core harness models no font ROM or CG store, so no
layer can yet observe a pattern read or a registration.
The registry entries pin the contracts — buffer form and
size codes, the pattern source being the project font
image (`../font/font.md`), and the gaiji register /
read-back round trip — for the kanji/graphics growth
stage that implements them.

## Baseline run (2026-12-03)

Baseline: fork commit 1ef291a74a, built in a separate worktree
on VM1 (`~/spec-wt`, detached at 1ef291a74a; the main tree was
not modified — its working copy was left exactly as found).
The five pair tests were pasted into the worktree's
`tests/qtest/pc98-machine-test.c` per the wiring above and run
with `QTEST_QEMU_BINARY` pointing at the worktree build.

All five test units are **red, as expected**, and each one
fails on the exact value the census predicts for the current
implementation — the probes run to completion and the contract
assertions are what fail:

- `/i386/pc98/bios/int18-kcg-mode` — after AL=0, CRT_MODE bit 3
  is still set (0x08): the missing AH=1Bh never cleared it.
- `/i386/pc98/bios/int18-buzzer` — after AH=17h, system-PPI
  port C bit 3 is still set: the buzzer gate never opened.
  (The probe's own forced-state self-check passed, so the PPI
  port model is not the cause.)
- `/i386/pc98/bios/int18-display-area-multiple` — work-area
  cell 0053Eh still holds the probe's sentinel 0x1111: the
  missing AH=0Fh never published the table pointer.
- `/i386/pc98/bios/int19-rs232c-set` — AH=07h returns AH=07h
  (registers unchanged through the bare-IRET vector) instead
  of the genuine immediate AH=00h.
- `/i386/pc98/bios/int1b-verify-diagread` — the first VERIFY
  (AH=01h) returns AH=40h (bad command) with CF=1 instead of
  AH=00h/CF=0.

No test came out green: no pair disagrees with the census
classification.

Sanity: with the five new tests and the two known pre-existing
failures (opna/pcm-fifo-irq, vvfat98/boot-layout) skipped, the
rest of the suite in the same binary passes 46 ok / 0 not-ok —
the harness patch regresses nothing.

Harness note for implementers: the probe helper runs the
guest under TCG, not the qtest accelerator. Under the qtest
virtual clock the BIOS boot path's real device-timing waits
(floppy spin-up/seek timeouts) did not complete within 3000
1 ms clock steps; with TCG the same probes complete in a few
seconds of wall time. The qtest protocol is used only to read
guest memory.

The worktree and its build are left in place on VM1
(`~/spec-wt`, build dir 358 MB) so an implementer can re-run
the red tests immediately; the probe assembly sources are
also in `~/specprobes/` there.
