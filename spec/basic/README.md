# BASIC — specification pointer

The BASIC is developed in-tree at the repository root under
`basic/`; its specification lives with its code there (see
`../../basic/README.md` and `../../basic/STATUS.md`).

What the BASIC requires of the BIOS — the cold-start
handover surface and its single BIOS call, INT 18h AH=00h —
is specified in `../bios/minimal-boot.md`.
