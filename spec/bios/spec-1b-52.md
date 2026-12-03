# Spec: INT 1Bh AH=52h — floppy diagnostic READ

Census class (a) confirmed defect, phase-3 rank 17 (1 program,
1 site). Pair unit: `test-1b-verify.c` (expected red at
1ef291a74a).

## Identity

INT 1Bh floppy command nibble 2 is the diagnostic READ: a
read variant kept for diagnostics, distinct from the plain
READ (nibble 6). AH=52h is the caller form with flag bits
50h set (40h DMA form + 10h seek-first). The plain form
AH=02h is in the same unit (the pair test covers both).

## Genuine provision — evidence

- Phase-3 (§2.4): command nibble 2 (diagnostic READ) is in
  the genuine FD command set; the free handler omits it.

## Inputs

- As for READ: AL = device (9xh | unit), CH = sector-size
  code N, CL = cylinder, DH = head, DL = first sector,
  BX = byte count, ES:BP = destination buffer.

## Outputs / return convention

- Success: AH = 00h, CF = 0, with the read delivered to
  ES:BP.
- Failure: CF = 1 with the INT 1Bh status byte in AH (see
  spec-1b-01.md).

## Work-area side effects

- None defined beyond the handler's own status bookkeeping.

## Caller expectations (census)

- 1 program, 1 confirmed call site for AH=52h. Low frequency,
  but the command exists on the genuine BIOS and a diagnostic
  caller has no substitute.

## Free BIOS status at 1ef291a74a

Missing: nibble 2 is rejected as AH=40h, CF=1 (both the 02h
and 52h forms).

## UNVERIFIED

- How the diagnostic READ's delivered data differs byte-for-
  byte from a plain READ (e.g. whether it returns raw track
  content including ID fields). The pair test asserts only
  the success return (AH=00h, CF=0) on a known-good sector
  and records the first delivered bytes without asserting
  them; the byte-level semantics need a genuine-ROM
  measurement before they can be specified.
