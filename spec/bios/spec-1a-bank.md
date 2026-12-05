# Spec: INT 1Ah — the banked low-nibble module and the legacy default

Measured on the genuine set 2026-12-05 (handler probes of
every nibble in the device-absent reference state and in
each gate state). This sheet refines the census account in
bios-functions.md §INT 1Ah where the probes resolved what
the census walk left open; the per-function sheets carry
the contracts.

## Dispatch (measured)

- The INT 1Ah entry tests AH bit 4 (10h):
  - Bit 4 clear — the legacy family: AH = 00h–05h is the
    cassette group (spec-1a-cmt.md); AH = 30h is print
    string (spec-1a-30.md); EVERY other bit-4-clear value
    (measured: 06h, 07h, 0Eh, 20h, 40h) returns at once
    with AH = 00h and no other effect — no ports, no
    work-area writes, all other registers preserved.
  - Bit 4 set, AH ≠ B4h — chains to the banked module,
    which dispatches on the LOW NIBBLE of AH only. The
    rest of the high nibble is ignored (measured: 90h/91h
    = 10h/11h, F0h/F1h = 10h/11h, B1h = 11h, D7h = 17h).
  - AH = B4h — does not enter the nibble dispatch; see
    §B4h below.

## Nibble table (measured)

| Nibble | Contract | Sheet |
|---|---|---|
| 0h | printer initialize | spec-1a-10.md |
| 1h | printer write character | spec-1a-11.md |
| 2h | printer status | spec-1a-12.md |
| 3h | stub: AH = 00h, no other effect | — |
| 4h | stub: AH = 00h, no other effect | — |
| 5h | class P in the census, but in the measured reference state returns AH = 00h with no I/O and no work-area effect; the activating condition is UNVERIFIED | — |
| 6h | as 5h | — |
| 7h | device function, gated on [0458h] bit 1 only | spec-1a-17.md |
| 8h | device function, gated on [0458h] bit 1 only; same return shape as 7h | — |
| 9h | flag sense over both gate cells, no I/O | spec-1a-19.md |
| Ah | gated on [0458h] bit 1: two device writes, then the nibble-0 printer initialize | spec-1a-1a.md |
| Bh | device function, gated on [05B3h] bit 7 only | — |
| Ch | stub: AH = 00h, no other effect | — |
| Dh | gated on [05B3h] bit 7: AH = 06h return, no I/O in the measured state | — |
| Eh | AH = 00h, no effect (measured; the census walk had not covered E/F) | — |
| Fh | AH = 00h, no effect (measured) | — |

## The device nibbles (7h, 8h, Bh) — measured part and gap

- Gate cells: [0458h] bit 1 and [05B3h] bit 7 are the
  device-present flags (../memory-map.md). The census
  described the device nibbles as gated on both flags;
  measurement refines this: 7h/8h/Ah read [0458h] bit 1
  alone, Bh/Dh read [05B3h] bit 7 alone, and 9h reads
  both.
- Device absent (the gate flag clear): AH = 00h no-op
  return, no I/O, all other registers preserved. This is
  the operative contract in every environment this BIOS
  targets: POST never sets either flag unless the device
  is installed.
- Device present (gate flag set; measured against a stub
  device answering FFh): 7h, 8h and Bh perform activity
  at ports 140h–14Eh (an 8251-style data/status pair at
  140h/141h plus control ports 142h, 149h, 14Eh) and
  return AH = 04h, AL = 4Dh. The device's identity and
  its protocol semantics are UNVERIFIED — provision, the
  gate and the return values are measured; naming the
  device would need its service manual.
- Implementation position (this tree): the gates and the
  measured returns are implemented; the 140h port
  protocol is NOT reproduced — it belongs to an
  unidentified device, and transcribing the trace would
  be implementation copying, which the clean-room rules
  forbid. The port-protocol part is registered as a
  deferred sub-part (CORE-1A-GATES in tests/cases.json
  asserts the gate + return contract only).

## AH = B4h — the Plug-and-Play delegation

B4h does not enter the nibble dispatch. The measured path
leaves the 1Ah module into the F000-segment Plug-and-Play
code (ports 63Ch and 31h are touched) and walks the
D8000h expansion window. Its caller-visible contract
depends on that banked PnP module — a separate-bank item
of the same kind as the IDE/SCSI option banks, and out of
this item's scope. In an environment without the module
the delegation's result is environment-dependent (the
probe returned AX = 0023h, BX = 00EAh after walking an
empty window), so no contract is asserted: the case
CORE-1A-PNP is deferred with this reason, and B4h's
semantics stay UNVERIFIED here.

## Implementation note (this tree)

The genuine set serves the nibbles from a banked module;
this tree serves the same dispatch from the resident
image. The contract is the dispatch semantics — the
physical banking is the genuine set's layout, not a
caller-visible fact (the INT 1Bh class drivers are served
the same way, fd.c).
