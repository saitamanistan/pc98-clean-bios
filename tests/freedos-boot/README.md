# FreeDOS boot regression test

The project's in-house test suites are Unicorn-only. This directory
holds the one exception, sanctioned because FreeDOS is free software:
an end-to-end boot test that runs the built ROM set on the qemu-pc98
fork, boots a real DOS, and checks that it takes keyboard input. It
guards the regression class the unit harness cannot see — a BIOS that
passes its harness cases but no longer boots a DOS, or boots it with
a dead keyboard (the INT 1Bh stack defect broke exactly this path:
FreeDOS's vectors on the interrupt vector page were overwritten per
INT 1Bh call, and FreeCom's keys died).

## Running it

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
