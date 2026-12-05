# Serial output — `OPEN "COM1:"` / `PRINT #` (project record)

The spec record for the in-tree BASIC serial text output:
`OPEN "COM1:" AS #n`, `PRINT #n`, `CLOSE #n`. This is the
sheet the INT 19h implementation's header cites
(`src/bios/int19.c`). It keeps two things separate that are
easy to conflate:

1. the **project assignments** — the INT 19h service mapping
   this tree defines for the benchable BASIC path (also
   recorded in `spec/bios/int19-project.md`), and
2. the **genuine INT 19h contract**, as far as the call
   census settled it (`spec/bios/spec-19-00.md` …
   `spec-19-06.md`).

The project assignments are this tree's definitions. They
are **not** measured genuine contracts, and where the two
diverge the divergence is recorded below as a deviation,
not silently treated as conformance.

## Scope: the output half only

This sheet covers the transmit side. The receive side
(`INPUT #` / `LINE INPUT #` from the channel) has its own
sheet, `serial-input.md`, written spec-first: the receive
path is unimplemented at every layer, and the BIOS-layer
half of that gap is deviation D1 below (AH=04h sits in
the AH=03h–06h no-op range).

## The BASIC path (project definition)

| BASIC operation | INT 19h call |
|---|---|
| `OPEN "COM1:" AS #n` | AH=00h (initialise / open) |
| `PRINT #n, …` | AH=02h per byte (transmit) |
| `CLOSE #n` | AH=01h (close assignment) |

## Project assignments (INT 19h)

COM1 data is port 30h, status/command port 32h. The
implementation programs the 8251 with mode byte 4Eh
(asynchronous, x16, 8-bit, no parity, one stop) and run
command 15h, and keeps the channel-open marker as the far
pointer at 0000:0556h (segment word at 0558h).

| AH | Project behaviour | Result |
|---|---|---|
| 00h | Initialise COM1 at 8N1, enable transmit and receive, mark the channel open ([0556h] = 0001h, [0558h] = 0000h) | AH=0 |
| 01h | Disable transmit and receive; mark the channel closed ([0556h] = 0000h) | AH=0 |
| 02h | Wait for TxRDY (status bit 0), transmit the byte in AL | AH=0 when open; AH=1 when closed |
| 03h, 05h, 06h | **No project assignment** — the dispatch falls through and the call returns with registers unchanged (silent no-ops) | registers unchanged |
| 04h | Receive one byte from COM1; wait for RxRDY and return it in AL, AH=0 | AH=1 if closed; otherwise AL=received byte, AH=0 |
| 07h–FFh | Defined compatibility return | AH=0 |

The AH=01h "close" assignment is a project invention and
sits in tension with the genuine structure (next section):
on the genuine side AH=00h, 01h and 06h share one
AH-parameterised routine, so 01h is not a close there. The
assignment is kept because the BASIC path needs an explicit
close, and the tension is recorded here rather than papered
over.

## The genuine contract (census-settled part)

From `spec/bios/spec-19-00.md` … `spec-19-06.md` (census
phase 3 §2.2, measured against the genuine dispatch):

- AH=00h–06h are all provided with substantive code.
  AH=00h, AH=01h and AH=06h share one AH-parameterised
  routine; AH=00h and AH=01h are **not** gated on the
  channel state.
- AH=02h–06h are gated on the channel-open far pointer at
  00556h: while the channel is closed (pointer zero) each
  returns at once with **AH=01h** as an error report and has
  no other effect. (AH=06h's gating carries a dispatch-order
  note in `spec-19-06.md`; the pair test asserts the gated
  behaviour.)
- AH=04h is receive data — the one gated function whose
  individual role phase 3 settled.
- AH≥07h returns at once with AH=00h.

## Deviations (open)

Recorded at the serial implementation's review
(2026-12-04) and still open at this sheet's writing:

- **D1 — AH=03h, 05h, 06h are silent no-ops.** The genuine
  contract above returns AH=01h for each of them while the
  channel is closed; the project dispatch returns the
  caller's AH unchanged. Pinned by the core-layer case
  **CORE-RS232C-SET** (`tests/cases.json`, expected-red
  with this reason).
- **D2 — line ends are LF only.** `PRINT #` terminates
  output lines with a single LF, in the implementation and
  in the `basic/tests/cases/serial.toml` fixture. The
  genuine `PRINT #` writes **CRLF** (measured on the
  genuine side during the 2026-12-04 serial review).
  Pinned by the deferred case `serial_print_crlf_line_ends`
  in `basic/tests/cases/serial.toml`, which carries the
  CRLF expectation and this deviation as its reason.
- **D3 — the AH=01h close assignment** vs the genuine
  shared-init structure (§ Project assignments). A role
  tension, recorded; no behavioural pin until the genuine
  AH=01h role is measured.

Review observations with no spec contract either way:
the AH=02h TxRDY poll has no timeout, and `OPEN` does not
check for an already-open channel.

## UNVERIFIED

- The genuine individual roles, parameter registers and
  return values of AH=00h, 01h, 02h, 03h, 05h and 06h
  beyond the gating and shared-routine facts above (the
  per-function sheets' UNVERIFIED sections are the record).
- The genuine open-channel behaviour of the gated
  functions, and this vector's carry convention.
- Whether the genuine `PRINT #` line end is CRLF in every
  output form (the measurement covers the plain `PRINT #`
  text path this sheet is about).
