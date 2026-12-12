# HELLO WORLD expansion ROM — sample

A minimal PC-98 expansion (option) ROM, written in C, that a
user can copy and modify to build their own ROM. Its
initialisation entry writes `HELLO WORLD` into the text RAM
and returns; everything else in the directory is the
scaffolding a real expansion ROM needs — header, entry glue,
flat-image build, checksum, and a runnable check.

Files:

- `hello.c` — the ROM: header and far-call entry glue as
  inline asm (the ABI fixes their shape), the payload in C.
- `hello.ld` — linker script laying the flat image out with
  the header at offset 0 and the entry at offset 3.
- `Makefile` — builds `hello.bin`, pads it to the declared
  size, and fixes the checksum byte.
- `test_hello.py` — a Unicorn check that far-calls the entry
  and verifies the text RAM contents.

## The contract this sample relies on

From this project's specification:

- The expansion ROM window is **C0000h–DFFFFh**, and POST
  scans it from C0000h upward for ROM signatures
  (`spec/memory-map.md` §2).
- The text RAM holds one word per character cell: the
  character code word at **A0000h + 2n**, the attribute word
  at **A2000h + 2n** (`spec/memory-map.md` §3). The payload
  writes the code in the low byte of the code word (high byte
  zero) and the attribute byte E1h — the normal-text
  attribute this project's firmware uses.
- An expansion ROM that wants to be a boot device registers
  through the boot-device registration table at 0000:04B0h
  (`spec/bios/boot-sequence.md`, `spec/option-rom/README.md`).
  This sample registers nothing and is not a boot device.

**Assumptions** — the specification does not yet pin these
down, so the sample follows the classic expansion-ROM
conventions and marks them as such:

- The header layout beyond the signature: size byte at +2
  counted in 512-byte units, initialisation entry at +3.
- The scan calls the entry with a **far call** to
  segment:0003, and the entry returns with RETF.
- The scan's step and alignment within the window.
- The caller's register state on entry. The sample assumes
  only that a usable stack exists; the glue preserves DS,
  sets DS to the ROM segment for the C payload, and clears
  DF. Nothing else is relied on — or preserved.
- Whether the BIOS verifies the image checksum. The image
  carries one anyway (the bytes sum to 0 mod 256 over the
  declared size), as classic ROMs do.

## Build

Needs gcc-ia16 (`ia16-elf-gcc`, `ia16-elf-objcopy`) on PATH:

```
make            # writes hello.bin (2048 bytes)
```

The header declares the image size (4 × 512 = 2048 bytes).
If the payload outgrows it, the build fails; bump the size
byte in `hello.c` (and nothing else — the Makefile reads the
declaration from the image).

## Test

Needs Python 3 with the `unicorn` package importable by the
interpreter named by `PYTHON` (default `python3`):

```
make test       # or: python3 test_hello.py hello.bin
```

The check maps 1 MiB of RAM, loads the image at C000:0000,
far-calls C000:0003 with DS deliberately set to a foreign
segment, stops when the entry returns, and asserts the text
RAM holds `HELLO WORLD` with attribute E1h.

## Running it in the qemu-pc98 fork

As of this writing the fork has **no generic user-ROM slot**;
verified against its source:

- The standard `-option-rom` command-line option is parsed
  (`system/vl.c`) but the pc98 machine never maps those
  files into the expansion window — only the AT-compatible
  `pc` machine consumes them (`hw/i386/pc.c`).
- The fork maps C-bus ROMs only through dedicated device
  models: `pc98-sasi` (window at D0000h) and `pc98-scsi`
  (window at D2000h), each with a `romfile` property whose
  file is resolved through the `-L` firmware directories
  (`hw/scsi/pc98-sasi.c`, `hw/scsi/pc98-scsi.c`,
  `hw/i386/pc98-mem.c`). Those slots belong to those disk
  controllers and expect their disk-board ROM ABI, which
  this sample is not.

So today the runnable check is the Unicorn test above; on
real hardware the image goes on a C-bus ROM board in the
expansion window, like any other expansion ROM. A generic
C-bus ROM device for the fork would close the gap.

## Adapting it

- Change the message: edit `message` in `hello.c`. Longer
  payloads may need a bigger declared size (see Build).
- Where the entry contract bites:
  - The payload runs at POST time, on the BIOS's stack,
    before DOS or most BIOS services exist. The sample
    calls no services at all; it writes the text RAM
    directly. Keep initialisation short and self-contained.
  - There is no startup code: `.data` is not copied and
    `.bss` is not zeroed. Keep writable static state out,
    or initialise it yourself in the payload.
  - DS is your own responsibility — that is what the entry
    glue is for. If you extend the glue, keep the far
    return: the scan calls far, so the entry must return
    far.
  - SS is the caller's, and gcc-ia16's default convention
    reaches static data through SS. The Makefile's
    `-mno-callee-assume-ss-data-segment` switches the
    payload to DS-relative data (the glue points DS at the
    ROM); without it the payload silently reads the BIOS's
    stack segment as its data. Do not drop the flag.
  - Writing the text RAM directly is generation-dependent
    in general (later machines add graphics modes and
    windowing); for a first ROM it is the simplest thing
    that is visible on every generation.
