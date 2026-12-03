# Spec: INT 1Bh AH=31h — floppy VERIFY (flag form 30h)

Census class (a) confirmed defect, phase-3 rank 10 (1 program,
2 sites for this AH form). Pair unit: `test-1b-verify.c`
(expected red at 1ef291a74a).

## Identity

The same VERIFY command as spec-1b-01.md (command nibble 1),
called with AH flag bits 30h set — the 10h seek-first modifier
plus the 20h bit. With seek-first, CL is first used as the
seek target, as in the interface's SEEK command.

## Contract

Identical to spec-1b-01.md: success returns AH=00h, CF=0 on
readable media; failures return CF=1 with the status byte in
AH. The command must be recognised by its low nibble.

## Caller expectations (census)

- 1 program, 2 confirmed call sites.

## Free BIOS status at 1ef291a74a

Missing, with AH=01h: rejected as AH=40h, CF=1.

## UNVERIFIED

- Whether the genuine VERIFY performs the seek as a separate
  FDC step before verifying in this form, or folds it into the
  verify operation; on the good-media success path the pair
  test asserts, the distinction is not observable.
