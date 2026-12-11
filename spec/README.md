# Specification tree

The specifications are organised by ROM component: each
directory covers one part of the distributed firmware set.
Every specification is paired with tests under `tests/` (see
`tests/README.md`); the specification is the source of truth,
and the working loop is spec, then tests, then implementation.

## Machine-wide references (this directory)

- `models.md` — the model generations and how they differ.
- `io-map.md` — the I/O port map.
- `memory-map.md` — the memory map and the BIOS work area.

## Components

- `bios/` — the main BIOS: the per-function sheets
  (`spec-*.md`, indexed by `bios/INDEX.md`), the full function
  inventory (`bios/bios-functions.md`), the boot sequence
  (`bios/boot-sequence.md`), the FD IPL stage sheet
  (`bios/spec-fd-ipl.md`), and the minimal bootable
  configuration (`bios/minimal-boot.md`).
- `itf/` — the ITF. Not yet specified.
- `option-rom/` — PCI and add-in storage expansion ROMs;
  not yet specified. The on-board IDE disk class is tracked
  in `bios/spec-1b-ide.md`, separately from its emulator ROM
  image packaging.
- `font/` — the character font: image layout, glyph
  sources and generation rules (`font/font.md`).
- `sound-bios/` — the sound-board Sound BIOS. Not yet
  specified.
- `basic/` — N88-BASIC(86) language and numeric model, with the
  contract index in `basic/inventory.md` and statement sheets under
  `basic/statements/`.
