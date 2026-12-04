# N88-BASIC(86) specifications

This directory is the canonical specification location for the in-tree BASIC. Each sheet records evidence and keeps ROM-specific unknowns explicit. Tests are traced from these contracts in [`../../basic/tests/README.md`](../../basic/tests/README.md).

- [`language.md`](language.md) — target/evidence rules, current language subset, program flow, LIST, REPL and references.
- [`inventory.md`](inventory.md) — every reserved word with manual page and the sheet that covers it (the list of contracts still to write).
- [`reserved-words.md`](reserved-words.md) — reserved words transcribed from appendix E.
- [`statements/README.md`](statements/README.md) — statement contracts (control flow, console output, serial and cassette I/O; more families follow).
- [`functions/README.md`](functions/README.md) — built-in function contracts.
- [`numeric-model.md`](numeric-model.md) — numeric types, literals, operators and arithmetic model.
- [`expressions.md`](expressions.md) — arithmetic expression behavior, precedence, division and remainder.
- [`console.md`](console.md) — cursor model, control codes and keyboard interaction.
- [`repl.md`](repl.md) — command level: direct mode, program lines and commands.
- [`genuine-basic-bios-calls.md`](genuine-basic-bios-calls.md) — the genuine N88-BASIC(86) as a BIOS consumer: its measured interrupt, work-area and port surface, and the gap analysis against the minimal configuration.
- BIOS handover: [`../bios/minimal-boot.md`](../bios/minimal-boot.md), [`../bios/boot-sequence.md`](../bios/boot-sequence.md).

The NEC N88-BASIC(86) Reference Manual OCR supplied as a project reference is available at [Internet Archive](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt). Page-level rules remain labeled with their evidence and applicability; MS-DOS manual facts are not silently treated as ROM measurements. Details the manual leaves open are marked UNVERIFIED and stay that way until a reference ROM is measured (for example under NP21W).

## Coverage gaps (ROM features absent from this manual)

The reference is the MS-DOS edition. It states that the following features of the ROM BASIC are not provided in that edition, so they have no entry here and no contract yet (UNVERIFIED until measured on a reference ROM):

- terminal mode;
- monitor mode (`MON` and the monitor commands);
- cassette tape input/output commands;
- light-pen control commands.

The reserved-word list in [`reserved-words.md`](reserved-words.md) therefore does not contain `MON` or the other names of those modes.
