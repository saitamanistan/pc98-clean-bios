# Expansion ROMs — specification

Status: expansion-ROM specifications not yet written.

Keep physical ROM placement distinct from emulator packaging. An on-board
firmware component can be stored in a bank of the system ROM and still be
exposed by an emulator as a separate image/window. In particular, the
on-board IDE disk class is being specified in
[`../bios/spec-1b-ide.md`](../bios/spec-1b-ide.md); it is not assumed to be a
C-bus option ROM.

PCI and add-in SASI/SCSI ROM behavior remains to be specified. Their boot
behavior is governed by the device-class registration table at 0000:04B0h
and boot sequence in `../bios/boot-sequence.md`. Do not generalize the
on-board IDE placement to these add-in ROMs.
