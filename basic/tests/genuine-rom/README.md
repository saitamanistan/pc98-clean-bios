# Local reference firmware for genuine BASIC comparisons

This directory holds local verification material only. The ROM files are
ignored by Git and must never be added to a commit, copied elsewhere, or
included in test output.

Place the firmware files from the VM's configured NP2kai ROM set here:

| File | Expected size | Use |
| --- | ---: | --- |
| `bios.rom` | 98,304 bytes (96 KiB) | Main BIOS image mapped at E8000h–FFFFFh |
| `itf.rom` | 32,768 bytes (32 KiB) | ITF image used at the reset window |

The 96 KiB BIOS size and address range are recorded in
[`spec/bios/boot-sequence.md`](../../../spec/bios/boot-sequence.md) and
[`spec/models.md`](../../../spec/models.md). The local NP2kai configuration
identifies the source set; the files are not distributed with this project.
The ROM is an execution oracle: only observed BASIC output and machine state
may be recorded. Do not copy ROM code, tables, or glyph data into the
repository.

If either file is absent or has the wrong size, `make -C basic genuine-diff`
reports the reference leg as skipped. The target is separate from `make test`.
