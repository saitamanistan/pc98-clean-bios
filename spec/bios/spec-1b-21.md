# Spec: INT 1Bh AH=21h — floppy VERIFY (flag form 20h)

Census class (a) confirmed defect, phase-3 rank 10 (5 programs,
5 sites for this AH form). Pair unit: `test-1b-verify.c`
(expected red at 1ef291a74a).

## Identity

The same VERIFY command as spec-1b-01.md (command nibble 1),
called with the AH flag bit 20h set. In the INT 1Bh floppy
interface the AH high bits are modifiers (10h = seek-first,
40h = DMA form, 80h = media-check form on SENSE); the 20h form
is one of the shapes real callers use for VERIFY.

## Contract

Identical to spec-1b-01.md: inputs AL (device), CH (size
code), CL (cylinder), DH (head), DL (sector), BX (byte count),
ES:BP (buffer by convention); success returns AH=00h, CF=0;
failures return CF=1 with the status byte in AH.

## Caller expectations (census)

- 5 programs, 5 confirmed call sites — as many as the plain
  form, so an implementation that accepts only AH=01h exactly
  would still fail half the VERIFY callers. The command must
  be recognised by its low nibble, with the flag bits treated
  as modifiers.

## Free BIOS status at 1ef291a74a

Missing, with AH=01h: rejected as AH=40h, CF=1.

## UNVERIFIED

- The exact modifier semantics of the 20h bit for VERIFY
  (phase 3 fixed provision and the success contract; the pair
  test asserts the success contract on good media, where the
  modifier does not change the outcome).
