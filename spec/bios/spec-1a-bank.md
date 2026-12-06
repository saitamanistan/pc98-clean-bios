> **Carried over from branch `bios/int1a-1c`** by the 2026-12-06 reverse audit (branch `docs/spec-from-code-audit`), so that the audit additions below sit on the sheet they describe. The implementation this sheet specifies lives on that branch, not on main.

# Spec: INT 1Ah — the banked low-nibble module and the legacy default

Measured on the genuine set 2026-12-05 (handler probes of
every nibble in the device-absent reference state and in
each gate state) and 2026-12-06 (the present-state round:
the same probes with a stateful model of the 140h block
attached — the harness's PP1284Stub). This sheet refines
the census account in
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
| 7h | full Centronics mode set, gated on [0458h] bit 1 only; the present-state protocol below | spec-1a-17.md |
| 8h | full Centronics status acquisition, gated on [0458h] bit 1 only; same return transform as 7h | — |
| 9h | printer-mode readout over both cells, no I/O | spec-1a-19.md |
| Ah | gated on [0458h] bit 1: two device writes, then the nibble-0 printer initialize; clears the recorded mode bits | spec-1a-1a.md |
| Bh | I/O mode set, gated on [05B3h] bit 7 only; the present-state protocol below | — |
| Ch | gated on [05B3h] bit 7: with the block equipped, AH = 06h and no I/O; without it, the AH = 00h stub | — |
| Dh | gated on [05B3h] bit 7: AH = 06h return, no I/O in every measured state | — |
| Eh | AH = 00h, no effect (measured; the census walk had not covered E/F) | — |
| Fh | AH = 00h, no effect (measured) | — |

## The device nibbles — the present-state contracts (measured 2026-12-06)

The device is the printer interface's IEEE STD 1284
block (spec-parallel-1284.md; the identification
addendum below). Gate cells: [0458h] bit 1 and [05B3h]
bit 7 are the device-present flags (../memory-map.md).
The census described the device nibbles as gated on
both flags; measurement refines this: 7h/8h/Ah read
[0458h] bit 1 alone, Bh/Ch/Dh read [05B3h] bit 7 alone,
and 9h reads both. Device absent (the gate flag clear):
AH = 00h no-op return, no I/O, all other registers
preserved.

Two recorded state bits steer the present-state
behaviour, both measured this round:

- [0458h] bit 2 — the recorded current mode (1 = full /
  extended). Set by 7h and Bh, cleared by Ah, branched
  on by 7h/8h/Bh, reported by 9h.
- [05B3h] bit 5 — I/O mode in effect. Set by Bh, cleared
  by 7h and Ah, reported by 9h (with bits 7 and 6 of
  the same cell).

### The conversion-adapter test (7h, 8h, Bh share it)

Run on entry when the recorded mode is simple, inside a
mode-switch wrapper: 149h <- 10h, 14Eh <- 00h,
142h <- 04h, then the data test, then 142h <- 04h,
149h <- 00h (back to simple) on both outcomes. When the
recorded mode is already full, 7h/Bh run the data test
directly (one 142h <- 04h first, no mode writes); 8h
does not test at all (below).

The data test: 140h <- 7Fh, read 141h (s1). If s1
bit 1 (+5V) is set, the test is over — the second
write/read is skipped. Otherwise 140h <- FFh, read
141h (s2); if s2 bit 1 is now set, the call fails:
AH = 06h, AL preserved, nothing further (in the wrapper
path the mode has already been restored to simple).
The signature is the status line following data bit 7
low → high through the simple-Centronics conversion
adapter's loopback — the published mode error's
detection, resolved by this round's scripted-status
probes (each status bit swept independently; only
bit 1 decides).

### Nibble 7h — full Centronics mode set

After the test: 149h <- 10h (already written, on the
short path), 14Eh <- 00h, the INIT pulse
142h <- 04h, 00h, 04h, and a final status read, whose
transform (below) is the return. Side effects:
[0458h] bit 2 set, [05B3h] bit 5 clear, the mode
register left at 10h.

### Nibble 8h — status acquisition

Recorded mode full: one bare 141h read, return its
transform; nothing else is touched. Recorded mode
simple: the adapter test, then 149h <- 10h,
142h <- 04h, the acquisition read, 142h <- 04h,
149h <- 00h; the return is the acquisition read's
transform, and the recorded mode is left untouched.

### Nibble Bh — I/O mode set

As 7h, except the set writes 14Eh <- 20h (not 00h)
and the side effects are [0458h] bit 2 set and
[05B3h] bit 5 set. AL carries no parameter (swept:
00h–03h identical).

### The status transform (7h, 8h, Bh)

The return is a pure function of the final status byte
s read from 141h — AL an exact bit map, AH a small
boolean combination; both verified against the genuine
handler at all 256 status bytes:

- AL = (¬s4)·80h | s3·40h | (¬s5)·20h | (¬s1)·10h |
  s7·08h | s7·04h | s6·01h (bit 1 always 0) — the
  function-12h port-status layout.
- AH bit 2 = ¬s1 ∨ s5; AH bit 1 = s1 ∧ ¬s5 ∧ ¬s3;
  AH bit 0 = ¬( s1 ∧ ( s5 ∨ (s3 ∧ s7) ) ); AH bits
  7:3 = 0.

Checks: s = C8h (a ready printer in the model) ->
AX = 05FDh; s = FFh (the open bus) -> AX = 044Dh,
which is all the 2026-12-05 round could see; s = 00h ->
AX = 05B0h.

### Nibbles 9h, Ah, Ch, Dh — completions this round

- 9h: the full readout is AH = 01h | ([0458h] bit 2 ?
  02h : 0) | ([05B3h] & E0h) under [0458h] bit 1, else
  00h — the [05B3h] bits 7:5 pass through (bits 6–5
  are the published IEEE 1284 mode field), and no other
  bit of either cell contributes (both cells swept).
- Ah: also clears [0458h] bit 2 and [05B3h] bit 5
  (selecting the simple mode leaves I/O mode too).
- Ch: the gate is [05B3h] bit 7 alone; with the block
  equipped the return is AH = 06h, AL preserved, no
  I/O — not the stub the 2026-12-05 round recorded in
  the flag-clear state.
- Dh: AH = 06h with no I/O in EVERY measured state —
  gate set alone, the [05B3h] mode field at 20h/40h/
  E0h, and I/O mode armed by a genuine Bh call in the
  same machine, with receive bytes queued. This ROM
  provides no input handshake; the published reading
  ("input attempted while not in I/O mode") does not
  cover the armed state, so the input protocol stays
  UNVERIFIED against some other path, and the measured
  contract here is the defined error return.

Implementation (this tree): all of the above is
implemented (int1a.c), and POST publishes the two gate
flags through the published 149h bit-4 flip test
(spec-parallel-1284.md). Pair coverage: CORE-1A-GATES
(the absent and open-bus contracts) and
CORE-1A-PRESENT / CORE-POST-1284 (the present-state
contracts).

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
| Ch | Check the transfer function of the connected device (published) | gate [05B3h] bit 7; the AH = 00h stub only while the flag is clear — with the block equipped it answers AH = 06h, no I/O (measured 2026-12-06) |
| Dh | Data input (nibble/byte mode) | gate [05B3h] bit 7; AH = 06h with no I/O in every measured state, I/O mode armed included (2026-12-06) — this ROM provides no input handshake |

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
  19h's bit 1. (2026-12-06: no longer an inference —
  the present-state round measured bit 2 directly: 7h
  and Bh set it, Ah clears it, 8h branches on it, and
  9h reports it.)
- [05B3h] bit 7 = IEEE STD 1284 equipped / I/O
  possible. It gates the I/O family Bh/Dh. The
  published source annotates the whole 05B3h byte
  "[IEEE STD 1284 equipped machine]".

The measured states exercised only bits 0 and 7 of the
function-19h readout; bits 6–5 (IEEE 1284 mode) follow
the same published layout. (2026-12-06: measured — the
readout passes [05B3h] bits 7:5 through verbatim, and
[0458h] bit 2 lands on bit 1; see the present-state
section above.)

POST sets the flags when it finds the hardware. The
canonical presence test for the block is the mode
register at 149h: bit 4 must flip both ways under
write/read-back (FreeBSD's ppc probe performs exactly
this test; writing 10h to 149h selects the
bidirectional/extended mode, 00h the simple Centronics
mode). This project's POST now performs that test and
publishes both flags (spec-parallel-1284.md,
CORE-POST-1284). That the genuine POST's own probe is
this test remains an inference — settling it needs a
genuine POST run in a rig that models the block (e.g.
NP2kai in a 9821-class configuration) with the two
cells observed; the from-reset Unicorn route stalls in
the ITF self-test, so the genuine POST is not directly
observable in this project's rig.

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

What a protocol implementation still needs — the
2026-12-06 present-state round closed most of this
list; the resolutions are in the present-state section
above:

- The mode-set sequences measured against a stateful
  model of the block: DONE (the adapter test, both
  mode-set sequences, the status transform, and the
  current-mode bookkeeping, [0458h] bit 2 included).
- Nibble Dh probed with I/O mode pre-set (via 1Bh):
  DONE, with a negative result — the genuine handler
  returns AH = 06h with no I/O even then; this ROM
  provides no input handshake, and the input protocol
  remains unknown (the published file records it as
  unknown too).
- The conversion-adapter detection behind the
  AH = 06h mode error: DONE — the data-path test on
  status bit 1 (above).
- POST's flag publication observed directly on the
  genuine set: still open (the rig limit above); this
  project's POST implements the published test.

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
  (gates, port traces, returns); 2026-12-06: the
  present-state round (spec-parallel-1284.md).

## Code-derived record (reverse audit, 2026-12-06)

Recorded from the implementation on branch `bios/int1a-1c`
(`src/bios/int1a.c:466-472`). AH=B4h is currently a
register-preserving no-op placeholder: the dispatch returns with
all registers keeping the caller's values until the banked PnP
module exists. Section B4h above states only the genuine side
(delegation; semantics UNVERIFIED); the implementation's own
placeholder behaviour was not stated anywhere.

## Divergence note (reverse audit, 2026-12-06) — summary sheet lag

`spec/bios/bios-functions.md` on branch `bios/int1a-1c` still
carries the pre-refinement summary (lines 211-225 of that copy):
nibble 9h "senses both (AH = 00h / 01h / 81h)", device-present
returns for 7h/8h/Bh as "AH = 04h, AL = 4Dh", and gates "Bh/Dh
read [05B3h] bit 7 alone". The code follows THIS sheet's refined
contracts (`src/bios/int1a.c:299-376, 404-410`), and this sheet
declares itself the refinement of `bios-functions.md` — but the
summary sheet on the same branch was not updated and, read alone,
describes different behaviour. Recorded so the lag is visible;
neither sheet has been rewritten.
