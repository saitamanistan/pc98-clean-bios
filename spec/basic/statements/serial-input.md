# Serial input — `INPUT #` / `LINE INPUT #` from `COM1:` (project record)

The receive half of the project COM1 bench path whose output
half `serial-output.md` records. This sheet is spec-first:
the receive side is **unimplemented at every layer**, and the
sheet exists so the implementation stage starts from the
recorded contract instead of from the code. Source classes
used below:

- **MANUAL** — the NEC *N88-BASIC(86) Reference Manual*
  entries the tree already cites for the keyboard forms
  (`INPUT`, printed pp. 119–120; `LINE INPUT`, printed
  p. 136; the `OPEN` entry for the device form).
- **MEASURED** — this project's genuine-side measurements.
- **UNVERIFIED** — neither established from the manual
  entries in hand nor measured. Per the repository rules,
  UNVERIFIED points are recorded, not filled in.

## In-tree status (at this sheet's writing)

- **BASIC layer:** `INPUT` / `LINE INPUT` accept the
  keyboard form only; the `#<file number>` form is not
  parsed, and `st_input` reads the keyboard line buffer.
  `OPEN "COM1:"` exists for the output path.
- **MDL layer:** `mdl_com_open` / `mdl_com_putc` /
  `mdl_com_close` only; there is no serial receive entry
  point in either MDL.
- **BIOS layer:** INT 19h AH=04h (receive data) has no
  project assignment; it falls in the silent-no-op range
  of deviation **D1** (`serial-output.md`).
- **Bench:** the bench UART is transmit-only (see
  *Bench prerequisite*).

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
- **UNVERIFIED:** how the receive side treats the LF
  half of a CRLF pair (part of the terminator, or the
  start of the next line); whether a lone LF terminates
  a line; whether one `INPUT #` may consume more than
  one line when its items span lines; what happens when
  received text fails the item grammar — the keyboard
  form's `?Redo from start` re-read has no established
  file-form counterpart and is **not** assumed; numeric
  range behaviour on received values (the keyboard
  form's is itself UNVERIFIED, `input.md`).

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
- **UNVERIFIED** (`spec-19-04.md`): the receive
  parameter registers, the delivered-data registers
  and counts, behaviour on empty input / timeout,
  open-channel work-area effects, and the carry
  convention.
- **Project assignment: none yet.** Which INT 19h call
  the BASIC receive path will use, and at what grain
  (per byte or per block), is an implementation-stage
  decision, to be recorded here and in
  `spec/bios/int19-project.md` when made. This sheet
  assigns nothing.

## Bench prerequisite (recorded, not built)

The deferred cases below cannot run until the bench
can supply received bytes:

- The Unicorn bench UART (`tools/unicorn-demo`) models
  transmit only: status-port (32h) reads return TxRDY
  alone, data-port (30h) reads return the bench
  default, and there is no receive queue. The
  packaged-ROM leg needs a bench serial-input stub: a
  receive queue fed by the case fixture, reporting
  receive-ready on the status port and popping bytes
  on data-port reads.
- The CPU-harness MDL (`basic/src/mdl_harness.c`) has
  no serial receive entry point or input queue; the
  harness leg needs the equivalent.
- The fixture field for supplied bytes is `serial_in`
  (recorded here as the fixture contract); neither
  runner consumes it yet.

## Tests

Deferred cases in `basic/tests/cases/serial.toml`
(each carries its reason in the file):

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

The closed-channel INT 19h AH=04h return is pinned by
CORE-RS232C-SET (above), not by a case here.

## UNVERIFIED (summary)

- Everything under *No data, partial lines, end of
  input*.
- The COM device-name parameter grammar and any
  direction modes.
- `INPUT #` failure behaviour on received text that
  fails the item grammar; multi-line item lists; LF
  handling in line termination.
- `LINE INPUT #` length bound and over-length
  behaviour on the file form.
- INT 19h AH=04h open-channel registers, counts,
  timeout/empty behaviour, and carry convention.
- The genuine ROM behaviour of the receive side as a
  whole: this project has no genuine-side measurement
  of serial input (the only genuine serial measurement
  on record is the `PRINT #` CRLF line end, D2).
