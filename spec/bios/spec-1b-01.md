# Spec: INT 1Bh AH=01h — floppy VERIFY

Census class (a) confirmed defect, phase-3 rank 10 (5 programs,
9 sites for this AH form). Pair unit: `test-1b-verify.c`
(expected red at 1ef291a74a).

## Identity

INT 1Bh is the storage BIOS. For the floppy class (AL high
nibble 9xh), the low nibble of AH is the command: nibble 1 is
VERIFY — check that the named sectors exist and are readable,
without transferring their data to memory. The genuine command
set includes VERIFY and diagnostic READ (nibble 2), which the
free floppy handler omits.

## Genuine provision — evidence

- Phase-3 (§2.4): the genuine FD command nibbles are
  {0 SEEK, 1 VERIFY, 2 diagnostic READ, 3 INIT, 4 SENSE,
  5 WRITE, 6 READ, 7 RECALIBRATE, A READ ID, D FORMAT,
  E MODE SET}. Nibbles {8,9,B,C,F} are errors on the genuine
  side too — VERIFY's absence from the free handler is a real
  divergence, not a shared rejection.

## Inputs

- AL = device: high nibble 9xh selects the floppy interface;
  the low bits select the unit (0–3).
- AH = 01h for the plain form (flag bits modify it — see
  spec-1b-21.md and spec-1b-31.md).
- CH = sector-size code N (3 = 1024-byte sectors on 2HD).
- CL = cylinder, DH = head, DL = first sector.
- BX = byte count to verify.
- ES:BP = buffer address (carried by convention; VERIFY
  transfers no data — see UNVERIFIED).

## Outputs / return convention

- Success: AH = 00h, CF = 0.
- Failure: CF = 1 with AH holding the INT 1Bh status byte
  (the family's established values: 20h bad parameter, 60h
  not ready, D0h I/O error; 40h is reserved for a bad command,
  which a genuine VERIFY never is).

## Work-area side effects

- None defined beyond the handler's own status bookkeeping.

## Caller expectations (census)

- 5 programs, 9 confirmed call sites for AH=01h. Callers use
  VERIFY as a fast media/integrity check; on the free BIOS
  they receive AH=40h/CF=1 (bad command) for a command the
  hardware BIOS accepts, so media checks report failure on
  good media.

## Free BIOS status at 1ef291a74a

Missing: the free floppy handler accepts nibbles
{0,3,4,5,6,7,A,D,E} and rejects nibble 1 with AH=40h, CF=1.

## UNVERIFIED

- Whether the genuine VERIFY touches the ES:BP buffer (the
  FDC-level verify operation transfers no data; the pair test
  does not assert buffer contents).
- VERIFY-specific error values for marginal media (the status
  values above are the interface's general ones).
