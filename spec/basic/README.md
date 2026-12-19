# N88-BASIC(86) specifications

This directory specifies **N88-BASIC(86)** — the standard ROM BASIC of the
PC-98 series, the ROM-resident interpreter that runs without a system disk.
Only the ROM BASIC surface is specified here; DISK-mode features are named in
[`rom-vs-disk.md`](rom-vs-disk.md) and [`rom-boundary.md`](rom-boundary.md)
as the boundary but have no sheets.

This directory is the canonical specification location for the in-tree BASIC. Each sheet records evidence and keeps ROM-specific unknowns explicit. Tests are traced from these contracts in [`../../basic/tests/README.md`](../../basic/tests/README.md).

Secondary reference used for product-line and mode differences (not a
measurement source, and not reproduced here): *N88-BASIC(86) 補足情報*
(radioc.dat), <https://radioc.web.fc2.com/column/pc98bas/n8886column.htm>.
Display reference, whose statement page cites the N88-日本語BASIC(86) Ver. 6.2
reference manual (NEC, 1991) and therefore describes the DISK edition:
*N88-BASIC(86) SCREEN命令*, <https://radioc.web.fc2.com/column/pc98bas/n88func/screen.htm>.
Display-mode and page-count reference: *PC-98標準の表示機構*,
<https://radioc.web.fc2.com/column/pc98bas/pc98dispcfg.htm>.
DRAW rotation reference: *N88-BASIC(86) DRAW命令*,
<https://radioc.web.fc2.com/column/pc98bas/n88func/draw.htm>.

- [`rom-vs-disk.md`](rom-vs-disk.md) — ROM mode v. DISK mode, and the scope of this tree.
- [`rom-boundary.md`](rom-boundary.md) — what stays in the ROM bank, what the DISK overlay owns, and the shared-services contract.
- [`int-c4.md`](int-c4.md) — the resident `INT C4h` callback dispatcher contract, work-area cells, implemented DI commands, and explicit limitations.
- [`product-family.md`](product-family.md) — the N88-BASIC product genealogy and which member this tree specifies.

- [`language.md`](language.md) — target/evidence rules, current language subset, program flow, LIST, REPL and references.
- [`memory-model.md`](memory-model.md) — conventional-RAM layout, 640 KB area partitioning (`FRE(0..3)`), and `gcc-ia16` far-segment addressing.
- [`inventory.md`](inventory.md) — every reserved word with manual page and the sheet that covers it (the list of contracts still to write).
- [`coverage.md`](coverage.md) — ROM BASIC scope counts, current case corpus, first-pass untested-word estimate, and handoff procedure for completing the behavior-level ledger. Recalculate fixture presence with [`../../basic/tools/coverage_audit.py`](../../basic/tools/coverage_audit.py).
- [`reserved-words.md`](reserved-words.md) — reserved words transcribed from appendix E.
- [`statements/README.md`](statements/README.md) — statement contracts (control flow, console output, serial and cassette I/O; more families follow).
- [`functions/README.md`](functions/README.md) — built-in function contracts.
- [`numeric-model.md`](numeric-model.md) — numeric types, literals, operators and arithmetic model.
- [`numeric-runtime.md`](numeric-runtime.md) — the in-house numeric runtime contract (the libgcc replacement): value model, required operations, conversion and edge behaviour, judged against genuine BASIC behaviour, not libgcc.
- [`numeric-accuracy.md`](numeric-accuracy.md) — the measured accuracy contract of the genuine ROM: SIN/COS/TAN/ATN algorithms and fitted coefficient tables, routine-level rounding of + − * / (ties away from zero), per-operation underflow flush points, the single/double overflow asymmetry, and the MBF-only discriminators against IEEE 754.
- [`expressions.md`](expressions.md) — arithmetic expression behavior, precedence, division and remainder.
- [`console.md`](console.md) — cursor model, control codes and keyboard interaction.
- [`editor.md`](editor.md) — the full-screen editor: cursor motion, Return re-reading the screen, insert/overwrite, word keys, the function-key row, and INPUT's use of the same editor (measured on the genuine ROM).
- [`kanji-display.md`](kanji-display.md) — kanji display: the text path (codes to text RAM, hardware CG renders) and the graphics path (glyph fetch from the font ROM, dots plotted by software), with the in-tree gap list.
- [`kanji-strings.md`](kanji-strings.md) — kanji strings: the KI/KO-bracketed representation, the K-functions, and how the ordinary byte operations treat double-byte text.
- [`repl.md`](repl.md) — command level: direct mode, program lines and commands.
- [`genuine-basic-bios-calls.md`](genuine-basic-bios-calls.md) — the genuine N88-BASIC(86) as a BIOS consumer: its measured interrupt, work-area and port surface, and the gap analysis against the minimal configuration.
- Bench boot environment: the post-POST state, interrupt delivery and stub substitutions under which the genuine interpreter boots on the project's Unicorn bench — and why the full POST does not complete there — are recorded with the differential rig in [`../../basic/tests/genuine_diff/README.md`](../../basic/tests/genuine_diff/README.md).
- [`graphics-lio.md`](graphics-lio.md) — the genuine BASIC graphics path through graph LIO, BIOS resident services and the separate INT 18h graphics API; unresolved entry contracts are explicit.
- Measured Unicorn output regressions: [`unicorn-regressions.md`](unicorn-regressions.md).
- BIOS handover: [`../bios/minimal-boot.md`](../bios/minimal-boot.md), [`../bios/boot-sequence.md`](../bios/boot-sequence.md).

The NEC N88-BASIC(86) Reference Manual OCR supplied as a project reference is available at [Internet Archive](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt). Page-level rules remain labeled with their evidence and applicability; MS-DOS manual facts are not silently treated as ROM measurements. Details the manual leaves open are marked UNVERIFIED and stay that way until a reference ROM is measured (for example under NP21W).

## Coverage gaps

`SCROLL` appears only in the appendix E reserved-word list of this reference.
It is the high-resolution-mode graphics scroll of later machines (the PC-98XL
generation); it cannot be used in the normal PC-9801 modes, where `ROLL` does
the scrolling. It is therefore outside the ROM baseline of this tree.

The reference is the MS-DOS edition and states that it does not provide
terminal mode, monitor mode, cassette tape input/output commands or
light-pen control commands. The PC-9800 series BASIC line in general also
does not carry the PC-8001/PC-8801-style built-in machine-code monitor; `MON`
and the other names of those modes are therefore outside the scope of this
specification tree and absent from [`reserved-words.md`](reserved-words.md).
If a specific ROM turns out to provide one of them, it enters the tree only
through a measured contract.

A ROM-era reference (the PC-9801UX BASIC reference manual, OCR of the scan)
agrees: it documents `MON` as a DISK-mode command, marks 16-colour display and
double-precision numeric functions as DISK mode only, and contains no GP-IB or
`SCROLL` entry.

## Language surface of the ROM bank

Sheets marked "DISK-mode edition" describe the MS-DOS-edition file system:
program files, sequential and random files, device files, and the directory
commands. The ROM BASIC language surface has no file operations; those sheets
are therefore informational for DISK-mode conformance and do not define
required behaviour of the ROM bank.

Per chapter 1 of the reference, disk file input/output is one of the
extensions that DISK mode adds to ROM mode. Having a floppy drive installed
does not add the file commands to ROM mode; DISK mode is entered by booting
the disk BASIC system. Whether a particular ROM revision exposes disk access
from ROM mode without that system is UNVERIFIED. The reference does not state
how that system disk was supplied (bundled or optional); that is a product
question outside this specification.
