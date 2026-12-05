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

## Identification addendum (2026-12-06): the device is the printer interface's IEEE STD 1284 block

The open question above — which device nibbles 7h/8h/Bh
serve — is resolved by published PC-98 references,
cross-checked against this project's measurements and the
NP21W-family emulator model. The "device" is not a
separate peripheral: it is the later-generation register
block of the same printer interface whose legacy block
sits at 40h–46h — the IEEE STD 1284 parallel port block
at 140h–14Eh, fitted to the IEEE-1284-equipped models
(PC-9801BA2/BS2/BX2/NS/A, PC-9821Ap2/As2/Bf/Bp/Bs/Be/Ts/
Cs2/Ce2 and their successors). Nibbles 7h–Dh are the
printer BIOS's mode and input functions for that block:

| Nibble | Published name (Undocumented 9801/9821 Vol.1, INT 1Ah) | Fit with the measured behaviour |
|---|---|---|
| 7h | Printer interface full Centronics (switch to full Centronics mode + initialize) | gate [0458h] bit 1; 140h-block activity; status return |
| 8h | Status acquisition (full-Centronics status, any current mode) | same return shape as 7h |
| 9h | Get printer mode | the measured flag sense (below) |
| Ah | Printer interface simplified Centronics (+ initialize) | measured: 149h <- 00h (mode register: simple Centronics), 142h <- 04h, then the nibble-0 initialize |
| Bh | Printer interface I/O (set I/O mode; enables 1Ch/1Dh) | gate [05B3h] bit 7 alone; 140h-block activity; status return |
| Ch | Check the transfer function of the connected device (published) | stub on this ROM (AH = 00h no-op) — a per-ROM difference; stays not-provided here |
| Dh | Data input (nibble/byte mode) | gate [05B3h] bit 7; the measured AH = 06h with no I/O is the published mode error: input attempted while not in I/O mode |

The two gate cells are the POST-published capability
flags for this facility, and nibble 9h's sense is their
published readout (INT 1Ah function 19h: bit 0 = full
Centronics available, bit 7 = IEEE STD 1284 usable /
I/O possible):

- [0458h] bit 1 = full Centronics available — the
  machine's printer interface can do full Centronics
  (PC-H98 normal, which implements it through port
  0448h, or an IEEE-1284-equipped machine, through the
  140h block). It gates the full-Centronics family
  7h/8h/Ah. The same source's function-17h entry also
  names [0458h] bit 2; the natural reading is bit 2 =
  current mode (full vs simple), mirroring function
  19h's bit 1 — that bit assignment is an inference
  from the published layout, not separately measured.
- [05B3h] bit 7 = IEEE STD 1284 equipped / I/O
  possible. It gates the I/O family Bh/Dh. The
  published source annotates the whole 05B3h byte
  "[IEEE STD 1284 equipped machine]".

The measured states exercised only bits 0 and 7 of the
function-19h readout; bits 6–5 (IEEE 1284 mode) follow
the same published layout.

POST sets the flags when it finds the hardware; in this
project's measurement environment the 140h block is not
modelled, so both stay clear and the device-absent
contract above is the operative one. The canonical
presence test for the block is the mode register at
149h: bit 4 must flip both ways under write/read-back
(FreeBSD's ppc probe performs exactly this test;
writing 10h to 149h selects the bidirectional/extended
mode, 00h the simple Centronics mode). That POST's own
probe is this test is an inference — settling it needs
a genuine POST run in a rig that models the block
(e.g. NP2kai in a 9821-class configuration) with the
two cells observed.

The device-present return AH = 04h, AL = 4Dh also
resolves: it is not a signature. AH is the
full-Centronics end status (04h = paper end) and AL is
the printer port status byte (the function-12h layout,
read from I/O 0141h on IEEE machines) — the values the
handler computed against the probe's stub device
answering FFh. The 'M' (4Dh) reading is discarded. One
correction to the text above: the 140h/141h pair is
not "8251-style"; it is the standard parallel port's
data/status pair (140h data, 141h status, 142h
control), with 149h the mode register and 14Bh–14Eh
the EPP/ECP-side registers (14Ch FIFO data, 14Eh the
extended control register) in the emulator model.

Candidates weighed and rejected:

- A serial / modem / MIDI device at 140h: the port
  pair's layout suggested a USART, but nibble Ah runs
  the printer initialize after its two device writes,
  the census classes the neighbouring nibbles 5h/6h as
  printer functions (the published file gives them as
  the Hi-Res printer outputs AH = 15h/16h, inert in
  this ROM's normal regime — their likely activating
  condition), and every published port map assigns
  140h to the parallel port. No published source puts
  a serial device at 140h on this machine class (the
  later-generation FIFO serial block is at 130h,
  ../io-map.md).
- A separate add-on device behind a generic dispatch:
  the bank's other members are the printer functions
  themselves (0h/1h/2h, and the legacy family's print
  string), and the published INT 1Ah file classifies
  17h–1Dh as PRINTER BIOS throughout.

Confidence: high for the identification and for the
two flags' meanings — the published function file, the
FreeBSD/pc98 driver (which treats 0x140 as "the
default IEEE-1284 port of NEC PC-98x1" and probes it
on real hardware), the Japanese port-map literature
and the NP2kai model (io/printif.c, "IEEE standard
parallel port") all agree with the measured gates,
traces and returns. The per-nibble names rest on the
Undocumented file, a reverse-engineered public source
whose 1Bh–1Dh entries are themselves marked
"Undocumented"; those three names sit one notch below
the rest.

What a protocol implementation still needs (not done
here):

- The mode-set sequences measured against a stateful
  model of the block (NP2kai's printif) rather than an
  FFh stub: 17h's write sequence (149h mode bit +
  initialize), 1Bh's I/O-mode entry sequence, and the
  resulting current-mode state ([0458h] bit 2, if that
  inference holds).
- Nibble Dh probed with I/O mode pre-set (via 1Bh), to
  capture the actual input handshake (nibble/byte)
  beyond the mode-error path; the published file
  itself records the input details as unknown.
- How the BIOS detects the simple-Centronics
  conversion adapter behind the AH = 06h mode error
  on 17h/18h/1Bh (the published file states the
  condition, not the detection).
- POST's flag publication observed directly (above).

Sources (accessed 2026-12-06):

- Kodaka & Kono, "Undocumented 9801/9821 Vol.1
  (BIOS / Interrupts)", (C)1994–1997 — INT 1Ah
  printer BIOS file (functions 10h–1Dh, 30h), English
  translation: http://hackipedia.org/browse.cgi/.cnv:txt2html/Computer/Platform/PC, NEC PC-98/Collections/Undocumented 9801, 9821 Volume 1 English translation/INT1A10.TXT
- FreeBSD-5.3 sys/pc98/pc98/ppc.c (2004-06-07):
  PC98_IEEE_1284_PORT 0x140 and the 149h bit-4 flip
  test ("IEEE STD 1284 Function Check and Enable").
  Real-hardware boot evidence: FreeBSD/pc98 on a
  PC-9821V13 (kernel of 2010-02-13) — "ppc0: <Parallel
  port> at port 0x140-0x147 irq 14", "SMC-like chipset
  (ECP/EPP/PS2/NIBBLE)", with olpt0 on the legacy
  40h/42h/44h/46h block.
- "Parallel port memo No.2" (2010-06-26, diarywind):
  PC-9821 (bidirectional) registers 140h–142h, 149h,
  14Bh–14Eh; 149h <- 10h = bidirectional mode, 00h =
  simple Centronics mode; cites WebTech's
  Undocumented 9801/9821 Vol.2 (memory / I/O ports).
- NP2kai io/printif.c (reference emulator source on
  this machine): the 140h block modelled as the IEEE
  1284 printer port (data/status/control at
  140h/141h/142h, mode at 149h citing the same "Undoc"
  bit-4 rule, 14Bh–14Eh registers).
- Project measurements, 2026-12-05: this sheet and
  spec-1a-17.md / spec-1a-19.md / spec-1a-1a.md
  (gates, port traces, returns).
