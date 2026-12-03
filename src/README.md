# src/

The BIOS implementation, organised by bank/module.

Language policy: C (gcc-ia16) wherever possible. Assembly is
used only as inline asm inside the C sources, and only where
the ABI fixes the code shape: entry points, bank switching,
and interrupt prologues/epilogues.
