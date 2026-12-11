# src/

ROM build sources, organised by image.

- `bios/`: production BIOS C modules, shared header, and linker script.
- `test-rom-display/`: standalone test-ROM display code used for a size
  measurement; it is not linked into the production ROM image.
- `Makefile` and `pack.py`: build orchestration and bank packaging.

Language policy: C (gcc-ia16) wherever possible. Assembly is
used only as inline asm inside the C sources, and only where
the ABI fixes the code shape: entry points, bank switching,
and interrupt prologues/epilogues.
