# Spec: INT 1Ah cassette group (AH=00h–05h) — the cassette load item

## Scope — read this first (two layers)

This item has two layers, and they must not be confused:

- **Layer A — ROM side (implementation requirements).** Genuine-
  equivalent cassette reading for the original PC-9801 generation:
  the INT 1Ah cassette functions' contracts (this sheet) and the
  BASIC-side LOAD behaviour that consumes them
  ([../basic/rom-vs-disk.md](../basic/rom-vs-disk.md)). A
  program loaded this way arrives through the same route as on
  the genuine machine.
- **Layer B — test bench (facilities, NOT shipped).** The
  virtualisation: a host byte stream fed in at the cassette
  interface, and WAV encode/decode standing in for the tape
  drive during debugging. Bench facilities live on the bench
  (the Unicorn tool / harness side); nothing bench-side enters
  the ROM set, and the ROM side gains no bench hooks.

The genuine facts below serve both layers: they define the
ROM-side contract and, simultaneously, what the bench must
present at the port.

## Identity

INT 1Ah, AH = 00h–05h: the cassette group at the INT 1Ah entry
(the bit-4-clear family; the vector's other families are in
[bios-functions.md](bios-functions.md)). Target generation: the
original PC-9801, where the cassette interface is live hardware
(the PC-9801-03 CMT interface board). On the VX-era genuine set
the same group returns defined errors only (census class E) —
that is the group's later degeneration, not the contract this
item implements.

## Genuine provision — evidence

- The genuine BASIC bank calls AH=01h, 02h and 04h of this
  group (plus AH=30h print-string, a different family) —
  [../basic/genuine-basic-bios-calls.md](../basic/genuine-basic-bios-calls.md) §1.
  The receive path is real, exercised code wherever the
  interface exists.
- The N88-BASIC(86) reference manual documents the cassette
  device names CAS1: (1200 baud) and CAS2: (600 baud), usable
  only when the CMT interface board is installed; LOAD accepts
  a cassette descriptor; LOAD? is a cassette-only command;
  MOTOR is the recorder-motor statement.
- The VX-era BIOS collapses the group to defined errors
  (AH ← 00h for AH in {0,1,2,3,5}; AH ← 02h for AH = 4),
  which fixes one contract fact that survives the degeneration:
  the group returns its status in AH.

## Hardware reference facts (what both layers answer to)

- **Board.** The original main unit has no built-in cassette
  interface; it is the C-bus option board PC-9801-03 (later
  PC-9801-13). One μPD8251 USART does the serial work; the FSK
  modem between the USART and the tape is board-side analogue
  hardware. At the port, only bytes exist.
- **Ports.** The board decodes the window of addresses matching
  binary 1001 0xx1 — 91h, 93h, 95h, 97h. The 8251's C/D select
  is wired to an address line, placing its data and
  command/status registers in one half of the window; a 16-bit
  control latch (2× 74LS175) is written through the window and
  carries, among others: bit 0 = TxRDY interrupt enable,
  bit 1 = RxRDY interrupt enable, bit 2 = TxEMP interrupt
  enable, and (on the -13) bit 4 = the 8251 clock-divider
  select. Source: a published board-level analysis of the
  PC-9801-03 (single source; the exact per-address register
  assignment and the remaining latch bits are UNVERIFIED).
- **Baud.** 600 or 1200 bit/s, board-selected (8251 clocks at
  ×16: 9.6 kHz / 19.2 kHz). BASIC-level mapping: CAS2: = 600,
  CAS1: = 1200 (reference manual).
- **Interrupt.** The board occupies a fixed C-bus interrupt
  line, no jumpers (the board analysis says INT1); the TDB
  HARDWARE volume notes INT2 is used for CMT on the original
  PC-9801 only. The two sources use different numberings;
  which line a driver must expect is UNVERIFIED.
- **Software view.** An asynchronous byte stream at the 8251
  data register; the 8251 status register reports TxRDY /
  RxRDY / TxEMPTY and the parity / overrun / framing error
  flags. The 8251 serialises LSB-first by design. Its mode
  word (character length, parity, stop bits, baud factor) is
  programmed by the driver; the genuine driver's chosen mode
  word is UNVERIFIED.

## The ROM-side contract (Layer A)

Stated at the level the evidence supports; per-function
register detail beyond this is UNVERIFIED.

- The group provides the byte-stream primitives the BASIC
  loader/saver consumes: prepare the interface at the
  requested rate (the CAS1:/CAS2: selection); receive bytes
  with error reporting (a failed or error-flagged byte must be
  distinguishable from a good byte); transmit bytes (the SAVE
  and LOAD? mirror path); and the recorder-motor backing (the
  MOTOR statement exists at the language level; its route
  through this group is UNVERIFIED). Which AH performs which
  primitive is UNVERIFIED — the genuine BASIC's use of
  AH=01h/02h/04h proves at least three working members.
- Return convention: status in AH, with 00h the no-error
  value wherever the later collapsed set preserves the shape.
  The original generation's per-function code assignments are
  UNVERIFIED; the VX-era error values must not be read as the
  original semantics — on the original generation these calls
  work, and the genuine BASIC depends on them.
- Work-area side effects: none established. UNVERIFIED.

## Project assignment (this project's internal contract)

The genuine record fixes the group's shape (byte-stream
primitives; status in AH with 00h the no-error value; the
genuine BASIC calling AH=01h/02h/04h) but leaves the
per-function assignments and the register map UNVERIFIED
(consolidated list below). The assignments in this section
are therefore **this project's own**, chosen so every
established fact holds — the three called values are working
members, the return convention is the established one — and
are not claimed as genuine behaviour. If genuine evidence
for the original generation appears, this section is revised
through the gap loop before the code changes.

- **AH=00h — open / prepare.** AL selects the rate,
  mirroring the device numbering: 01h = CAS1: (1200 bit/s),
  02h = CAS2: (600 bit/s). Programs the USART (below) and
  the rate latch. Returns AH=00h.
- **AH=01h — receive one byte.** Blocks until a byte
  arrives or an error is seen. Success: AL = the byte,
  AH=00h. A parity / overrun / framing error — including
  the bench's end-of-stream presentation, below — returns
  AH=01h (AL undefined); the error flags are reset before
  returning.
- **AH=02h — transmit one byte.** AL = the byte; AH=00h
  once it has been taken, 01h on an error seen while
  waiting.
- **AH=04h — close.** Transmitter and receiver disabled;
  returns AH=00h.
- **AH=03h / AH=05h — not provided.** The call returns
  AH=00h with no action: the only behaviour measured
  anywhere for these two values is the collapsed set's
  no-error return. Their original-generation semantics
  stay UNVERIFIED.

Port map (project assignment, consistent with the published
decode window 1001 0xx1 and the C/D-select-on-an-address-
line fact):

- 91h — USART data register.
- 93h — USART command (write) / status (read).
- 95h — control latch, low byte; 97h — high byte.
- Latch bit 4 of the low byte is the clock-divider select:
  set = 600 bit/s, clear = 1200 bit/s (project assignment;
  the genuine polarity is UNVERIFIED). Every other latch
  bit is written 0: no motor control is driven, the motor
  bit's position being among the UNVERIFIED facts.

USART programming (project choice): asynchronous, baud
factor x16 (the board clocks are the established x16
clocks), 8-bit character, no parity, 1 stop bit; the run
command enables transmit and receive and resets the error
flags, at open and again after a reported error.

End of stream: real hardware has no end-of-stream signal —
a receive on a stopped tape waits. The bench presents
exhaustion of its byte supply as a framing error at the
status register, which AH=01h reports as AH=01h; that is
what makes a truncated stream a load error on the bench.
The presentation is a bench model, recorded here so the
bench and the driver agree; it is not a hardware fact.

## Tape format — BASIC program files

Established from the surviving specimen (project note
basic-rom-spec §9.3; the specimen itself is local verification
material with provenance recorded, never in this repo):

- **Leader:** D3h repeated 10 times.
- **Name block:** 6 bytes — the file name, padded with 00h
  (the specimen carries "test" + 2× 00h).
- **Payload:** the tokenized program image verbatim. The
  specimen's payload is byte-identical, record for record, to
  the genuine interpreter's own tokenization of the same
  source lines.
- **Terminator:** in the specimen file the payload is followed
  by 1Ah and zero padding.
- **Checksum:** no checksum field is present in the specimen's
  framing.
- The specimen is a short single program distributed as a test
  file for a hobbyist CMT-BIOS reimplementation and is accepted
  by the genuine loader (`load "test"`). It proves the framing
  a loader accepts; whether genuine SAVE output adds
  checksums, repeats blocks, or splits long programs into
  multiple blocks is UNVERIFIED.
- Files are searched by name: the loader skips a file whose
  name block does not match and keeps searching (the Found:/
  Skid: console behaviour is documented for N88-BASIC in the
  PC-8801 user's guide; the (86) manual's LOAD entry is this
  project's contract base).

## Machine-code files — no genuine cassette format

- The N88-BASIC(86) reference manual heads both BSAVE and
  BLOAD "(disk mode)" and scopes their file descriptors to
  files "on disk or on the RS-232C line"; cassette is not
  among their media. The PC-8801 N88-BASIC V2 manual states
  the same from the other side: BLOAD against cassette cannot
  be executed.
- This item therefore defines **no** machine-code tape format.
  BSAVE/BLOAD semantics (DEF SEG base + start address +
  length; BLOAD defaults to the BSAVE start address, an
  explicit address overrides, ,R executes from the load
  address) are language facts recorded with the language docs.
  A bench-side machine-code feed, if one is ever built, is a
  debugging convenience — not a genuine format, and it must
  not be presented as one.

## The WAV layer (Layer B — test bench only, not shipped)

- The bench interchanges the byte stream as WAV: stream → FSK
  audio (encode — for comparison, or for playback toward real
  hardware) and WAV → stream (decode — so a recording of a
  real tape can be fed in).
- Parameters: baud 600 / 1200 (established above, matching
  CAS2:/CAS1:). Bit order LSB first (8251). FSK mark/space
  frequencies: **UNVERIFIED** — no source ties them down for
  this board; a bench codec treats them as bench-side
  calibration, never as spec facts. Start/stop framing is set
  by the 8251 mode word (genuine setting UNVERIFIED, above).
  Audio leader: at the stream level a file begins with the
  D3h leader bytes; any continuous pre-data tone and its
  duration are UNVERIFIED.
- Layering rule (the project's standing rule): stubs live on
  the test side. The WAV codec and the byte supply live
  entirely on the bench; the ROM side sees only the port-level
  byte stream, exactly as real hardware presents it.

## Debugging use (bench session shape)

The bench attaches a byte-stream source (a framed stream
file, or a WAV it decodes) to the cassette port stub; the
running BASIC issues LOAD "CAS1:name" (or CAS2:); the loader
consumes the stream through the Layer A receive path and
installs the program
([../basic/rom-vs-disk.md](../basic/rom-vs-disk.md));
RUN executes it. Programs whose strings carry kanji codes
arrive as data and never pass through the keyboard — the
motivating use of the whole item.

## UNVERIFIED (consolidated)

- Per-function AH assignments and register contracts within
  AH=00h–05h on the original generation; its success/error
  code table; the group's work-area side effects.
- The exact per-address register map of the 91h–97h window;
  the full control-latch bit map; which interrupt line the
  driver uses.
- The genuine driver's 8251 mode word (framing, parity, stop
  bits).
- Genuine SAVE-side grammar beyond the specimen: checksums,
  block splitting or repetition, leader length on real tapes,
  terminator/padding rules.
- FSK mark/space frequencies and any pre-data leader tone
  (bench calibration, above).

## Sources

- BIOS-call census phase 3 (project note) and
  ../basic/genuine-basic-bios-calls.md — provision and the
  genuine BASIC's caller set.
- N88-BASIC(86) Reference Manual (NEC) — device table
  (CAS1:/CAS2:), the LOAD / LOAD? / MOTOR / BSAVE / BLOAD
  entries.
- PC-8801 N88-BASIC reference manual (cassette BLOAD
  prohibition) and PC-8801 user's guide (Found:/Skid:) —
  neighbouring-machine language evidence, marked as such
  where used.
- PC-9801-03 board analysis (sanguisorba, "CMT IF board"
  notes) — USART, decode window, clocks, latch bits,
  interrupt occupancy.
- NEC PC-9800 Technical Data Book HARDWARE 1993 — the
  INT2/CMT note. The TDB BIOS volume documents INT 1Ah as the
  printer BIOS and carries no cassette function tables
  (checked); the absence is consistent with the group's later
  degeneration.
- Specimen: basic-rom-spec §9.3 (project note).

## Code-derived records (reverse audit, 2026-12-06)

Recorded from the implementation at main `d54ca4b`
(`src/bios/int1a.c`); project assignments, not genuine
measurements.

- **Open rate default.** Any AL other than 02h — including 00h and
  03h-FFh — selects the 1200 bit/s latch value (`int1a.c:51`). The
  Project assignment above defines only AL=01h (CAS1:) and AL=02h
  (CAS2:); the behaviour for other AL values was not stated.
- **Receive error path discards the latched byte.** On a PE/OE/FE
  status, if RxRDY is set the data byte is read and thrown away
  before the error-reset command and the AH=01h return
  (`int1a.c:70-77`). The assignment above requires only that the
  error flags are reset before returning.

## Divergence note (reverse audit, 2026-12-06)

The Project assignment above states for AH=02h transmit: "AH=00h
once it has been taken, 01h on an error seen while waiting." The
implementation never reports a transmit error: `cmt_xmit` waits on
TxRDY alone and always returns AH=00h, and the code comment states
this is deliberate ("The error flags are receive-side state;
transmit waits on TxRDY alone", `src/bios/int1a.c:86-95`). The
SPEC's project assignment and the code's project choice contradict
each other; recorded as a divergence for an owner decision,
neither side changed.
