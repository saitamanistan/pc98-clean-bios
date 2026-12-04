# src/

ROM build sources, organised by image.

- `bios/`: production BIOS C modules, shared header, and linker script.
- `spike-display/`: throwaway display-module size measurement; it is not linked
  into any ROM image.
- `Makefile` and `pack.py`: build orchestration and bank packaging.

Language policy: C (gcc-ia16) wherever possible. Assembly is
used only as inline asm inside the C sources, and only where
the ABI fixes the code shape: entry points, bank switching,
and interrupt prologues/epilogues.
