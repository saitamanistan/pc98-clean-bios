# Serial input — `INPUT #` / `LINE INPUT #` / `INPUT$` from `COM1:` (project record)

The receive half of the project COM1 bench path whose output
half `serial-output.md` records. This sheet was written
spec-first, when the receive side was unimplemented at every
layer, so the implementation stage would start from the
recorded contract instead of from the code. The
implementation has since landed (commit f152206) and its
record is folded in below (*Implementation status*,
*Implementation record*, *Host runner*). Points the
implementation settled as project behaviour are recorded as
such; what the genuine side does stays UNVERIFIED where
marked. Source classes used below:

- **MANUAL** — the NEC *N88-BASIC(86) Reference Manual*
  entries the tree already cites for the keyboard forms
  (`INPUT`, printed pp. 119–120; `LINE INPUT`, printed
  p. 136; the `OPEN` entry for the device form).
- **MEASURED** — this project's genuine-side measurements.
- **UNVERIFIED** — neither established from the manual
  entries in hand nor measured. Per the repository rules,
  UNVERIFIED points are recorded, not filled in.

## Implementation status

- **BASIC layer:** the `#<file number>` form of `INPUT`
  is parsed for channel 1 (`st_input` serial path): one
  variable per statement — a string scalar takes the
  whole received record, a numeric scalar takes one
  field parsed with the keyboard `INPUT` field rules.
  `INPUT$` is implemented for both the channel and the
  keyboard (see *Implementation record*). `LINE INPUT #`
  is **not** part of the implemented slice; its deferred
  case below still pins the manual contract.
- **MDL layer:** `mdl_com_getc` exists in both MDLs —
  the harness MDL serves the supplied receive stream;
  the QEMU MDL issues INT 19h AH=04h per byte.
- **BIOS layer:** INT 19h AH=04h carries the project
  assignment the implementation made (see *INT 19h
  receive contract*); it no longer sits unassigned in
  the silent-no-op range of deviation **D1**
  (`serial-output.md`).
- **Bench:** the harness leg consumes supplied receive
  bytes (the `serial_in` fixture / the host runner
  streams, below). The packaged-ROM bench UART item
  under *Bench prerequisite* is as recorded there and
  was not re-audited for this merge.

## The channel

- **MANUAL:** `COM1:` is a file device name in the
  reference manual's language: `OPEN` names it as it
  names a file, and the file-number forms of `INPUT` /
  `LINE INPUT` read from the opened channel.
- The project's `OPEN "COM1:" AS #n` opens the one
  channel for both directions — the project INT 19h
  AH=00h assignment enables transmit and receive
  together (`spec/bios/int19-project.md`) — and takes
  no parameter string.
- **UNVERIFIED:** the communication-condition parameters
  the manual's `OPEN` entry provides for the
  communication device name; the project establishes
  none of that grammar, and the bare device name is all
  the tree accepts. Also UNVERIFIED: any direction-mode
  distinction for a COM channel — the disk-file modes
  are not assumed to transfer to a device.

## `INPUT #` (MANUAL)

- **Form:** `INPUT #<file number>, <variable>[,
  <variable>…]` — the file-number form of the `INPUT`
  statement (Reference Manual, `INPUT` entry).
- **Item grammar:** items are read from the channel
  with the same grammar `input.md` records for the
  statement: comma-separated items in the count and
  order of the variable list; numeric items are parsed
  as numbers; a string item containing a comma or
  significant leading/trailing spaces is quoted, and
  the quotes are not stored. The manual presents the
  file form as the same statement reading from the
  file instead of the keyboard.
- **No prompt, no echo:** the prompt forms and the
  `? ` of `input.md`'s contract belong to the keyboard
  form's syntax; the file form has no prompt form, and
  received text is not echoed.
- **Line end:** an item list is satisfied from received
  lines terminated by CR. The genuine `PRINT #`
  terminates its lines with **CRLF** (MEASURED —
  deviation D2's measurement in `serial-output.md`),
  so a genuine peer's line arrives CR-terminated with
  a following LF.
- **UNVERIFIED:** how the genuine receive side treats
  the LF half of a CRLF pair (part of the terminator,
  or the start of the next line); whether a lone LF
  terminates a line; whether one `INPUT #` may consume
  more than one line when its items span lines; what
  happens when received text fails the item grammar —
  the keyboard form's `?Redo from start` re-read has
  no established file-form counterpart and is **not**
  assumed; numeric range behaviour on received values
  (the keyboard form's is itself UNVERIFIED,
  `input.md`).

## Implementation record (f152206)

The implemented slice, as recorded with the
implementation. This is a project-level slice for the
in-tree BASIC and harness; it does not claim full
N88-BASIC device-file compatibility.

- `OPEN "COM1:" AS #1` enables the BASIC serial
  channel; `CLOSE #1` ends the assignment. This slice
  supports only channel 1.
- `INPUT #1,<variable>` reads one record from COM1.
  A record ends at CR; an immediately following LF is
  consumed as part of that record (project behaviour;
  the genuine receive-side LF treatment above remains
  UNVERIFIED). One variable per statement in this
  slice: a string scalar stores the record bytes
  without the terminator; a numeric scalar is parsed
  with the same comma-separated signed decimal field
  rules as keyboard `INPUT` (one field in this slice —
  the multi-variable manual form above is not covered,
  and the deferred multi-value case below still pins
  it).
- Serial `INPUT #1` has no prompt or re-entry loop.
  An invalid numeric record ends the statement with a
  syntax error (project behaviour; the genuine
  file-form failure behaviour above remains
  UNVERIFIED).
- In the Unicorn harness, the receive stream is
  supplied before execution and exhaustion ends the
  read early. This makes redirected or piped host
  input usable as deterministic serial input. Genuine
  empty-stream behaviour is UNVERIFIED (below); the
  harness treats an exhausted stream as end of input.
- String scalar values are stored up to 79 bytes in
  this slice. Longer input is truncated to 79 bytes.
- Keyboard `INPUT` can also assign one response line
  to a string scalar. The line is echoed once;
  surrounding double quotes are removed when both are
  present.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*,
  `INPUT#` and `INPUT$` entries; RS-232C example
  programs use both `INPUT #1,DAT$` and
  `INPUT$(1,#1)`. Exact genuine-ROM edge behavior
  remains pending measurement.

## `INPUT$` (implementation record)

- `INPUT$(n,#1)` reads up to `n` bytes from the COM1
  receive stream and returns them as a BASIC string.
  A zero or negative count returns an empty string.
- `INPUT$(n)` reads up to `n` keyboard bytes. Unlike
  the line-oriented `INPUT` statement, it does not
  echo bytes and retains CR as data.

## `LINE INPUT #` (MANUAL)

- **Form:** `LINE INPUT #<file number>, <string
  variable>` — the file-number form of `LINE INPUT`
  (Reference Manual, `LINE INPUT` entry).
- One whole received line, separators and commas
  included, is assigned to the string variable; the
  line ends at CR, with the same CRLF caveat as
  `INPUT #`.
- **UNVERIFIED:** whether the manual's 255-byte line
  length (`line-input.md`) bounds the file form
  unchanged; the treatment of an over-length line; the
  treatment of the trailing LF.
- Not part of the implemented slice above; the
  deferred case below pins this contract.

## No data, partial lines, end of input (UNVERIFIED)

None of this is measured on the genuine side, and the
manual entries in hand do not establish it:

- `INPUT #` / `LINE INPUT #` issued when no bytes have
  been received yet (block, or return/error at once).
- A partial line with no terminator when the peer goes
  quiet.
- Receive buffering: capacity, overrun behaviour, and
  whether bytes received before the statement are held.
- End of input on a COM channel. The manual's `EOF`
  function is classified DISK-BASIC in this tree's
  inventory and is out of ROM scope; no COM
  end-of-input contract is established.

(The harness behaviour for an exhausted stream —
end of input at once — is the project behaviour
recorded in *Implementation record*, not a genuine
contract.)

## INT 19h receive contract (census)

- AH=04h is **receive data** — the one gated function
  whose individual role census phase 3 settled
  (`spec/bios/spec-19-04.md`).
- **Gating (MEASURED on the genuine dispatch):**
  AH=02h–06h are gated on the channel-open far pointer
  at 0000:0556h; while the channel is closed each
  returns at once with **AH=01h** and has no other
  effect. The closed-channel AH=04h return is
  therefore already pinned by the core-layer case
  **CORE-RS232C-SET** (`tests/cases.json`, expected-red
  under deviation D1); this sheet does not duplicate
  it.
- **UNVERIFIED** (`spec-19-04.md`): the genuine receive
  parameter registers, the delivered-data registers
  and counts, behaviour on empty input / timeout,
  open-channel work-area effects, and the carry
  convention.
- **Project assignment (made by the implementation,
  f152206):** per-byte receive through AH=04h. The
  QEMU MDL issues INT 19h AH=04h for each byte; the
  byte is delivered in AL with AH=0, or AH=1 if the
  channel is closed (`mdl_com_getc` treats any nonzero
  AH as end/error). The genuine register contract
  remains UNVERIFIED, above.

## Bench prerequisite (recorded)

The deferred cases below were written against this
prerequisite:

- The Unicorn bench UART (`tools/unicorn-demo`) models
  transmit only: status-port (32h) reads return TxRDY
  alone, data-port (30h) reads return the bench
  default, and there is no receive queue. The
  packaged-ROM leg needs a bench serial-input stub: a
  receive queue fed by the case fixture, reporting
  receive-ready on the status port and popping bytes
  on data-port reads.
- The CPU-harness MDL (`basic/src/mdl_harness.c`) now
  has the receive entry point (`mdl_com_getc`) and
  serves the supplied stream; this item is met for
  the harness leg.
- The fixture field for supplied bytes is `serial_in`
  (recorded here as the fixture contract); the
  harness runner consumes it, the packaged-ROM leg
  does not yet.

## Host runner

- Standard input is routed to the program's input
  channel when only one is used: keyboard `INPUT` or
  COM1 `INPUT #` / `INPUT$(n,#1)`.
- Programs that read from both channels must use
  `--serial-input FILE` to provide separate streams,
  or `--serial-input -` to route standard input to
  COM1 only.
- `--serial-input FILE` supplies bytes to the COM1
  receive stream. `-` reads standard input instead;
  in that mode keyboard input is empty.
- Bytes are passed unchanged to COM1. Keyboard input
  accepts ASCII lines.

## Tests

Deferred cases in `basic/tests/cases/serial.toml`
(each carries its reason in the file; the reasons
were written before the implementation landed and
still describe the bench prerequisite above — the
cases stay deferred until they are re-run against
the implemented path):

- `serial_input_reads_numeric_value` — `INPUT #1`
  reads one bench-supplied line into a numeric
  variable.
- `serial_input_reads_multiple_values` — `INPUT #1`
  fills two variables from one comma-separated line.
- `serial_input_quoted_string_with_comma` — `INPUT #1`
  stores a quoted string item containing a comma,
  quotes not stored.
- `serial_line_input_preserves_commas_and_spaces` —
  `LINE INPUT #1` assigns the whole line unchanged.

Implementation tests recorded with f152206:

- `INPUT #1,D$` reads a CR-terminated serial record
  into a string scalar.
- `INPUT #1,A` reads a decimal numeric field into a
  numeric scalar.
- `INPUT "Name";D$` reads and stores a keyboard
  response line.
- `INPUT$(n,#1)` returns the requested bytes from
  COM1.
- `INPUT$(n)` returns keyboard bytes without echoing
  them.

The closed-channel INT 19h AH=04h return is pinned by
CORE-RS232C-SET (above), not by a case here.

## UNVERIFIED (summary)

- Everything under *No data, partial lines, end of
  input*.
- The COM device-name parameter grammar and any
  direction modes.
- `INPUT #` failure behaviour on received text that
  fails the item grammar; multi-line item lists; LF
  handling in line termination (genuine side).
- `LINE INPUT #` length bound and over-length
  behaviour on the file form.
- INT 19h AH=04h genuine open-channel registers,
  counts, timeout/empty behaviour, and carry
  convention.
- The genuine ROM behaviour of the receive side as a
  whole: this project has no genuine-side measurement
  of serial input (the only genuine serial measurement
  on record is the `PRINT #` CRLF line end, D2).
