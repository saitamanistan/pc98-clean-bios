# BIOS implementation status — census of what is not yet in

Census date: 2026-12-10. Baseline: `main` at 827e367.
Scope: the BIOS proper — main BIOS, ITF, and the option
ROMs — not BASIC-language features. Every row was
re-checked against the current tree (the dispatch code in
`src/bios/` and `src/itf/`, the SPEC sheets' status and
UNVERIFIED markers, and the expectations in
`tests/cases.json`); where an older survey disagreed with
the code, the code was taken as correct.

Status key:

- **absent** — no handler / no publication; the call falls
  through or the cell is never written.
- **stub** — the entry exists but returns only the defined
  error.
- **done, unmerged** — implemented and tested on a topic
  branch; not on `main`.
- **divergent** — implemented, but the observable behaviour
  differs from the genuine contract as currently recorded.

Counts: 33 rows — absent 19, stub 3, done/unmerged 6,
divergent 5. (SASI appears twice: #15 is its state on
`main`, #17 the completed branch work.)

| # | Item | Where | Status | Notes |
|---|------|-------|--------|-------|
| 1 | INT 18h AH=15h light-pen position read | BIOS / display dispatch | absent | No `0x15` case in display.c and no test case. Census class P. Untouched. |
| 2 | INT 18h AH=17h/18h buzzer start/stop | BIOS / INT 18h | absent | CORE-BUZZER is expected-red (the port-37h BSR writes never happen). Sheets spec-18-17.md / spec-18-18.md exist; simply untouched. |
| 3 | INT 18h AH=1Bh KCG access mode | BIOS / INT 18h | absent | CORE-KCG-MODE is expected-red (CRT_MODE bit 3 / port 68h never change). Sheet spec-18-1b.md exists; simply untouched. |
| 4 | INT 18h AH=30h/31h CRT extension (banked-extension regime) | BIOS / INT 18h | absent | ITF publishes [0597h]=84h (bit 7 = extension regime selected) but the dispatch serves only the main table. The extension module's semantics are unmeasured — **genuine-side measurement pending**. |
| 5 | INT 18h AH=4Dh PEGC 256-colour mode control | BIOS / graphics dispatch | absent | spec-18-4d.md records this as deliberately held: a 9821-generation function, while the current target generation is the earlier one. A scope decision, not a measurement gap. |
| 6 | INT 1Ah AH=30h string print + printer nibbles 0/1/2 | BIOS / int1a.c | done, unmerged | Implemented on branch `bios/int1a-1c` (8f4fd0b); its CORE-1A-* cases expect pass there. On `main` the calls fall through with registers unchanged. |
| 7 | INT 1Ah device nibbles 7/8/9/A/B/D (IEEE 1284) | BIOS / int1a.c | done, unmerged | Same branch, measured form (CORE-1A-PRESENT/GATES, CORE-POST-1284 expect pass there). |
| 8 | INT 1Ah nibbles 5h/6h | BIOS / int1a.c | absent | Even on the branch, only "AH=00h no-op in the reference state" could be pinned; the activation condition is UNVERIFIED — **measurement pending**. |
| 9 | INT 1Ah AH=B4h PnP delegation | BIOS / int1a.c | absent | Deferred on the branch too (CORE-1A-PNP): the banked PnP module does not exist, and without it the contract is UNVERIFIED — **measurement pending**. |
| 10 | INT 1Bh fixed-disk FORMAT (command nibble Dh) | BIOS / ide.c (IDE class) | stub | Returns the defined error AH=40h only (the dispatch's fall-through). A corroborated contract exists on branch `spec/int1b-format` (4fc2933) — bundle SASI ROM + NP21W SXSI; the genuine form lives in the D8000h-side ROM, outside the measured bios.rom range, so it stays UNVERIFIED, as is the installer's call trace. This is the DOS 3.3D INSTDOS blocker; implementable on the corroborated contract. |
| 11 | INT 1Bh fixed-disk VERIFY (nibble 1) | BIOS / ide.c | stub | AH=40h only. NP21W has an entry, but its register/range behaviour is UNVERIFIED — **measurement pending**. |
| 12 | INT 1Bh fixed-disk RETRACT (nibbles 7/F) | BIOS / ide.c | stub | AH=40h only. NP21W has a success entry, but the hardware meaning is UNVERIFIED — **measurement pending**. |
| 13 | INT 1Bh FD command nibbles 9h/Ch | BIOS / fd.c | divergent | Ours takes the bad-command error (AH=40h; fd.c's dispatch comment records {8,9,B,C,F} → error). The genuine-measured sheet on branch `spec/int1b-format` routes 9h to the WRITE issuer and Ch to the READ issuer, contradicting spec-1b-01.md's command table. Not a measurement gap — **kaz adjudication pending** between two measured/spec sources. |
| 14 | INT 1Bh FD command nibbles 8h/Bh/Fh | BIOS / fd.c | divergent | Genuine-measured: a trivial AH=00h stub. Ours returns the error. Part of the same adjudication as #13. |
| 15 | INT 1Bh SASI class registration (`main`) | BIOS / POST | absent | `main`'s POST registers no SASI/SCSI class and prints "SASI/SCSI: NOT PROBED" (post.c). Superseded by #17 on its branch. |
| 16 | INT 1Bh SCSI class | BIOS, whole | absent | No implementation on any branch. |
| 17 | SASI as a separate ROM (pc98sasi.bin, C-Bus D000h) | option ROM | done, unmerged | Branch `spec/sasi-rom` (8d30af7): all 12 CORE-SASI-* pass, verified against the real device. (A DOS boot from a SASI disk could not be completed, but the same failure reproduces with the bundle BIOS — the blocker is on the FreeDOS(98)/BTNPART side.) On pc9821 the C-Bus window starts gated off; whether to gate in from POST is **kaz's call**. |
| 18 | IDE as a separate ROM (pc98ide.bin, D8000h) | option ROM / POST | done, unmerged | Branch `spec/ide-rom` (50c7352): structural split, service semantics unchanged; main-image free space 26 B → 1,879 B; DOS 6.20 / 3.30 HDD boots verified on pc9801 and pc9821. |
| 19 | FD frame write-back (restore the saved-register frame a data phase overwrote) | BIOS / fd.c | done, unmerged | Branch `bios/fd-frame-writeback` (7dcd6c4) implements it per spec-1b-fdd.md but does not link alone (+336 B over the gate). It is stacked on the IDE split in branch `bios/fd-writeback-ide-rom` (3aed0d7); that combination has no verification report yet. On `main`, under the DMAC harness (branch `tests/harness-dmac`, also unmerged), CORE-FD-STACK-OVERLAP fails for this real reason. |
| 20 | INT 1Ch AH=01h calendar write | BIOS / int1a.c (int1c dispatch) | done, unmerged | Branch `bios/int1a-1c` has cal_write + CORE-CAL-WRITE passing. On `main` the dispatch passes AH=01h through (code comment: "separate item"). AH=00h/02h/03h are implemented on `main`. |
| 21 | INT 19h AH=03h/05h/06h channel gate (divergence D1) | BIOS / int19.c | divergent | `main` is a silent no-op returning the caller's AH; the genuine contract returns AH=01h while the channel is closed. CORE-RS232C-SET is expected-red. Branch `bios/serial-genuine-parity` (90bc55b) implements the gate, but the open-channel body is UNVERIFIED even there — **partly measurement pending**. |
| 22 | INT 19h AH=01h "close" assignment (divergence D3) | BIOS / int19.c | divergent | On the genuine handler, 00h/01h/06h share one initialisation routine and 01h is not "close"; ours keeps the close assignment deliberately for BASIC (recorded as a decision on the branch). The genuine per-AH roles are UNVERIFIED — **caller-driven genuine measurement pending**. |
| 23 | INT 1Fh AH=91h protected-mode preparation | BIOS / int1f.c | absent | The dispatch handles AH=90h only; everything else is a CF=0 no-op. The census class-P outline exists (port-bit checks, descriptor reload, PIC re-initialisation) but there is no register-level sheet — **partly measurement pending**. |
| 24 | INT 1Fh AH=93h | BIOS / int1f.c | absent | Banked-module delegation; semantics UNVERIFIED — **measurement pending**. |
| 25 | INT 1Fh AH=CEh | BIOS / int1f.c | absent | As #24. |
| 26 | Generic option-ROM scan (C0000h–DFFFFh signature scan) | POST | absent | spec/memory-map.md records the genuine POST's scan. Ours composes bank 3 in pack.py and POST registers only its own FD/IDE classes; the branch SASI/IDE ROMs are also called at fixed windows, not discovered by scan. Simply untouched. |
| 27 | E800:0002 IPL hand-back service form | POST / BASIC bank entry | divergent | The genuine service is measured (entry-time [0500h] bit operations, a byte-sum check of the BASIC bank, registration scans over F320/F520/F758/F990/FD20 plus gated RAM areas). Ours is a project form: a 3-byte jump slot at the entry (+0002 slides over a NOP to the +3 entry), a project-format resident hand-over (implemented, tests pass), and a POST-side trampoline using port-043Fh paging + a "PC98BAS1" signature match (not a byte sum), halting in a loop on mismatch — recorded as the reason our set does not boot under NP2kai. Not a measurement gap — **design call pending**. |
| 28 | MSW/DIPSW handling in POST/ITF | POST / ITF | absent | Genuine: MSW validity check + defaults, publication into the text-VRAM work copy, the DIP result byte [05C0h], boot order from MSW5's high nibble. Ours consumes neither store (spec-itf.md §7 says so): POST only mirrors A3FE2h for the verbose display, there is no [05C0h], and boot order comes from the ITF menu cell or the fixed FD→IDE order. The contract is documented; simply untouched. (boot-sequence.md notes the boot-priority A/B re-measurement is currently impossible on the fork side.) |
| 29 | Work-area seed [0480h] SYS_TYPE | ITF | absent | The genuine VX ITF publishes 53h at stage 4 (measured). Ours never writes it; it rests at 00h after the POST clear. The role is known by name only (semantics UNVERIFIED); the Xa7 list shows D3h, a generation difference. |
| 30 | Work-area seed [0484h] | ITF | absent | The genuine VX ITF publishes 0Eh (measured). Ours never writes it. No genuine values are recorded in the tree for [0485h–0487h]. |
| 31 | Work-area seed [0457h] | ITF | absent | spec-itf.md §11 defers this explicitly; the genuine VX value is 3Fh. Our BIOS has no consumer of the cell (the sheet's own note). |
| 32 | Work-area seed [05AEh] F144_SUP | BIOS / ITF | absent | Named in spec/memory-map.md only; nothing in our source writes it, so it rests at 00h. No genuine value or semantics are recorded anywhere in the tree (UNVERIFIED). |
| 33 | ITF graphics-side display initialisation | ITF | absent | The genuine procedure also initialises the graphics-side mode registers (ports 6Ah/6Eh); our ITF initialises text only (spec-itf.md §11). Measured impact: commercial titles that drive the graphics hardware directly show a garbled first screen and hang on our set (normal on genuine/bundle). The register-level contract is not yet pinned — **measurement + specification pending**. |

## What kind of blocker

- **Genuine-side measurement pending** (the contract cannot
  be written yet): #4, #8, #9, #11, #12, #21/#22 in part,
  #23 in part, #24, #25, #33. #10's genuine form is also
  UNVERIFIED, but a corroborated contract makes it
  implementable today.
- **Simply untouched** (contract / SPEC / red case already
  in place): #1, #2, #3, #10, #26, #28, #29, #30, #31.
- **Adjudication / design pending** (kaz): #13, #14 (two
  measured sources conflict), #27 (project form vs genuine
  form).
- **Scope hold**: #5 (generation decision).

## Corrections to the older survey (not gaps)

The 2026-12-05 status material (branch `docs/bios-status`)
is stale in both directions; re-checking against the tree
found:

- **INT 18h AH=0Fh (display area, multiple set) is
  implemented**: display.c `h_area_set_multi`, and
  CORE-DISP-AREA-MULT expects pass. The old document lists
  it as unimplemented.
- **Seeds [05B0h] and [0598h–059Bh]**: in the 2026-12-09
  genuine-VX measurement these are also unwritten and rest
  at 0 — our resting 0 is no gap. (Non-zero values appear
  only in the Xa7 firmware-difference list.)
- **[05A4h] and [05CBh]**: no genuine value is recorded
  anywhere in the tree, so they can be counted neither as
  gaps nor as matches.
- **[053Ch] CRT_MODE**: our POST writes 00h via
  disp_mode_set(00h). The genuine POST's initial published
  value is UNVERIFIED in minimal-boot.md, so this is not
  counted as a divergence.
- **Services that are stubs on the genuine side too** —
  INT 18h AH=06h–09h/19h/1Ch–1Fh/20h–2Fh/32h–3Fh, LIO
  4Bh/4Ch/4Eh/4Fh, INT 1Ah nibbles 3/4/Ch, INT 1Dh, and
  the INT 10h–17h no-service range — are equivalent to
  our no-ops and are not gaps. The INT 1Ah cassette group
  (AH=00h–05h) is a project assignment against genuine
  class E and is not counted as a census leftover either.
