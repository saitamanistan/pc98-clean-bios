# Expansion ROMs — specification

The on-board IDE disk ROM is specified in
[`spec-ide-rom.md`](spec-ide-rom.md) (placement, entry
contracts, POST interaction); its INT 1Bh service behaviour
is [`../bios/spec-1b-ide.md`](../bios/spec-1b-ide.md). It is
an on-board firmware component exposed in its own D8000h
window — not a C-bus option ROM.

Keep physical ROM placement distinct from emulator
packaging: the IDE ROM is stored in bank 3 of the system
firmware container and also shipped as the split file
`pc98ide.bin`; both forms carry the same image.

PCI and add-in SASI/SCSI ROM behavior remains to be
specified in this tree. Their boot behavior is governed by
the device-class registration table at 0000:04B0h and the
boot sequence in `../bios/boot-sequence.md`. Do not
generalize the on-board IDE placement to these add-in ROMs.
