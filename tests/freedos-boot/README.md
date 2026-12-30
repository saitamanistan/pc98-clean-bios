# FreeDOS boot regression test

The project's in-house matrix suites are Unicorn-only. This directory
holds the FreeDOS fixtures, sanctioned because FreeDOS is free
software: an end-to-end boot test on the qemu-pc98 fork and a CPU-only
counterpart on the Unicorn BIOS harness. Both boot a real DOS and
check that it takes keyboard input. They guard the regression class
the function-contract harness cannot see — a BIOS that passes its
cases but no longer boots a DOS, or boots it with a dead keyboard
(the INT 1Bh stack defect broke exactly this path: FreeDOS's vectors
on the interrupt vector page were overwritten per INT 1Bh call, and
FreeCom's keys died).

## Running the qemu-pc98 test

    python3 run_freedos_boot.py [--roms DIR]

`--roms` defaults to `build/roms` of the checkout; `--qemu` defaults
to `$QEMU_PC98_BIN` or `~/qemu-pc98/build/qemu-system-i386`. The test
starts its own QEMU session with the standard bench configuration
(pc9821, dipsw=0xcece7c, memsw=0x6e00000100040548, icount shift=7,
OPNA on irq=12), boots the floppy image below from a scratch copy,
waits for the FreeCom prompt, types `DIR`, and requires the listing
and a fresh prompt. Exit status 0 is PASS, 1 is FAIL; on failure the
final screendump and text screen land in `failures/`. Timeouts are
bounded (600 s to the prompt, 60 s for DIR by default; the boot
bound is generous because under icount the guest advances at host
speed and a contended bench stretches wall-clock boot times).

## Running the Unicorn test

    python3 run_freedos_boot_unicorn.py [--banks DIR] [--image IMG]
                                        [--ext-mib N] [--timer-irq]

`--banks` defaults to `dist/banks` of the checkout. The script runs
the same floppy image on the CPU-only harness (`unicorn-harness/bios/
bios_harness.py`): reset → POST → floppy IPL → `KERNEL.SYS` →
FreeCom, then types `DIR` and requires the listing and a fresh
prompt. It needs the Unicorn Python binding (the `.venv` has it).

The harness has no wall-clock device timing, so its GDC status stub
is static `04h` by default; FreeDOS's display delay also polls status
bit 5 (VSYNC) and would stop at the `Press F8 ...` screen. The script
enables the harness's `gdc_vsync` model, a square wave in status
reads (see `Machine` in `unicorn-harness/bios/bios_harness.py`).
A periodic IRQ0 model is available with `--timer-irq`; the boot and
`DIR` path do not need it and do not unmask IRQ0, so the tick count
may legitimately stay zero.
The harness reads the raw image through `load_raw_fd`, using the
image's BPB (1024-byte sectors here), so no FDI/D88 conversion is
needed.

The Unicorn test is a CPU+FDC+keyboard smoke test, not a replacement
for the qemu-pc98 boot: IDE/HDD and SASI are not modelled there. A20
and extended RAM are modelled
when `Machine(ext_mib=N)` is used: the mask aliases the first 64 KiB
above 1 MiB (the whole real-mode reach) and opening the gate restores
real extended RAM. The full FreeDOS(98) distribution image installs
its XMS driver with:

    python3 run_freedos_boot_unicorn.py --image <fd98_2hd.img> --ext-mib 15

The test then requires the driver's "bytes extended memory detected"
line as well as the DIR listing and a fresh prompt.

### The boot fixture is built locally, not kept in git

The boot image `freedos98-min.img` is a generated artifact and is
deliberately not in the repository (decision, 2026-12-10). The flow
is: clone the repository, run the test, and on the first run — when
the image is missing — the test builds it with `make_image.py` from
the public FreeDOS(98) distribution image `fd98_2hd.img`. The
distribution image is located via `--fd98-source PATH` or the
`FD98_SOURCE_IMAGE` environment variable; the default is the bench
VM's copy of the FreeDOS(98) 20220123 set:

    /mnt/hgfs/share/fd98_2hd144_20220123/fd98_2hd.img

If neither the fixture nor the distribution image is present, the
test fails with a message saying where to get the distribution and
how to point the test at it. The build is deterministic (fixed
directory timestamps), so a rebuild from the same distribution image
is byte-identical. To rebuild by hand:

    python3 make_image.py /path/to/fd98_2hd.img freedos98-min.img

## The boot image: provenance

`freedos98-min.img` is a minimal FreeDOS(98) 2HD floppy (1024
bytes/sector, FAT12, 1,261,568 bytes), built by `make_image.py` from
the public FreeDOS(98) distribution image `fd98_2hd.img` (FreeDOS(98)
20220123 set, distributed at
http://bauxite.sakura.ne.jp/software/dos/freedos.htm; kernel project:
https://github.com/lpproj/fdkernel). It contains, byte for byte from
that distribution:

- the boot sector (FreeDOS(98) boot code and BPB),
- `KERNEL.SYS` — the FreeDOS kernel, PC-98 port, GPLv2,
- `COMMAND.COM` — FreeCOM 0.84pre6, the FreeDOS shell, GPLv2,
- `COPYING` — the GPLv2 text, as shipped on the distribution disk.

`FDCONFIG.SYS` and `AUTOEXEC.BAT` in the image are minimal files
written for this test (no DEVICE lines, no external programs).

Deliberately excluded: everything else on the distribution disk —
the XMS/EMS drivers (FDXMS, HIMEMX, EMM386), the KWC font/display
drivers, COUNTRY.SYS, and the utilities (DEBUG, EDLIN, MEM, SYS,
FDFORMAT, BTNPART). The test needs only a kernel and a shell (DIR is
a FreeCOM internal command), and some of the excluded components
carry separate or less clear licensing, so they do not belong in
this repository. No MS-DOS content of any kind is in the image.

The GPL obligations travel with the locally built fixture: the
kernel and FreeCOM inside it are GPLv2, the `COPYING` file is part
of the generated image, and anyone redistributing a built fixture
must honour the GPL for those components. Keeping the image out of
git does not change its licence.

## XMS acceptance (#18)

The 15 MiB run executes MEM on the unmodified distribution disk, requires
the Extended (XMS) row and a fresh prompt, then runs DIR. The 20220123
image reports 15,199 KiB at this stage.

Add --probe-xms for the earlier direct query (GNU x86 as and ELF i386 ld).
This option checks the original 20220123 image digest before using
fixed FAT12 offsets. Only a temporary copy reuses DEBUG.COM storage and
a commented FDCONFIG line to INSTALL XMS.COM before FreeCom starts.
Other memory sizes retain the original boot checks.

The probe uses INT 2Fh AX=4300h/4310h and XMS AH=08h. DX must report
3BC0h KiB free (15360 minus 64 for HMA), followed by the shell prompt.
The same MEM and DIR checks follow. Run python3 test_xms.py for screen checks.

### DOS application test API

`dos_test_harness.py` exposes `DosSession`, `DosSnapshot`, `build_disk`,
`extract_file`, `validate_files`, `key_sequence`, and `wait_for` for
application integration tests. Supply clean BIOS banks, a FreeDOS(98) minimal
2HD boot image and a mapping of 8.3 names to bytes. `DosSession` boots once
with CI-minimal defaults (`gfx_enabled=False`, `audio_enabled=False`,
`log_ports=False`, `slice_instructions=1_000_000`), reads TVRAM, waits for text
with an instruction budget and register diagnostics on timeout, injects ASCII
commands or named special keys, reads generated files back, and can snapshot
and restore the booted prompt state without rebooting. Only an ephemeral copy
is writable; no DOS or disk image is distributed here. The C Unicorn backend
and its Python dependencies must be available.

See [dos-test-harness.md](dos-test-harness.md) for the contract and
[../../docs/dos-testing-manual.md](../../docs/dos-testing-manual.md) for the
full manual (including Issue #338 changes, CI speedup patterns, special key
codes, and GUI/MCP debugging).

```python
from dos_test_harness import DosSession

with DosSession(banks_dir, freedos_image, {"TEST.COM": binary}) as dos:
    dos.wait("A:\\>")
    prompt = dos.snapshot()
    try:
        dos.command("TEST")
        dos.wait("TEST PASSED")
        assert b"OK" in dos.read_file("RESULT.TXT")
        dos.restore(prompt)
    finally:
        prompt.close()
```

Opt in to `gfx_enabled=True`, `audio_enabled=True`, or `log_ports=True` only
when a test needs graphics hooks/font loading, OPNA audio, or port logging.
`command()` adds Enter. Use `press()` for named special keys such as `ENTER`,
`ESC`, `UP`, `F1`, `CTRL+C`, or `SHIFT+TAB`. Waits use instruction budgets
rather than wall-clock timeouts.
