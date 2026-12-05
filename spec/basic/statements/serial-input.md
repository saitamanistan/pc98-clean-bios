# Serial input — `INPUT #1` and `INPUT$`

## Project contract

- `OPEN "COM1:" AS #1` enables the BASIC serial channel.
- `INPUT #1,<variable>` reads one record from COM1. A record
  ends at CR; an immediately following LF is consumed as part of that record.
  The first implementation slice accepts one string scalar and stores the
  record bytes without the terminator. Numeric scalars use the same
  comma-separated signed decimal field rules as keyboard `INPUT`.
- `INPUT$(n,#1)` reads up to `n` bytes from the COM1 receive stream and returns
  them as a BASIC string. A zero or negative count returns an empty string.
- `INPUT$(n)` reads up to `n` keyboard bytes. Unlike the line-oriented `INPUT`
  statement, it does not echo bytes and retains CR as data.
- Keyboard `INPUT` can also assign one response line to a string scalar. The
  line is echoed once; surrounding double quotes are removed when both are
  present.
- In the Unicorn harness, the receive stream is supplied before execution and
  exhaustion ends the read early. This makes redirected or piped host input
  usable as deterministic serial input.
- On the QEMU/BIOS path, the MDL reads one byte through INT 19h AH=04h. The
  receive register contract for genuine firmware remains UNVERIFIED; the
  project implementation returns the byte in AL and AH=0, or AH=1 if the
  channel is closed.
- `CLOSE #1` ends the assignment. This slice supports only channel 1.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `INPUT#` and `INPUT$`
  entries; RS-232C example programs use both `INPUT #1,DAT$` and
  `INPUT$(1,#1)`. Exact genuine-ROM edge behavior remains pending measurement.
- Serial `INPUT #1` has no prompt or re-entry loop. An invalid numeric record
  ends the statement with a syntax error. Empty-stream behavior is UNVERIFIED
  for real firmware; the harness treats an exhausted stream as end of input.
- String scalar values are stored up to 79 bytes in this slice. Longer input
  is truncated to 79 bytes.

## Host runner

- Standard input is routed to the program's input channel when only one is
  used: keyboard `INPUT` or COM1 `INPUT #` / `INPUT$(n,#1)`.
- Programs that read from both channels must use `--serial-input FILE` to
  provide separate streams, or `--serial-input -` to route standard input to
  COM1 only.
- `--serial-input FILE` supplies bytes to the COM1 receive stream. `-` reads
  standard input instead; in that mode keyboard input is empty.
- Bytes are passed unchanged to COM1. Keyboard input accepts ASCII lines.

## Scope

This is a project-level slice for the in-tree BASIC and harness. It does not
claim full N88-BASIC device-file compatibility. Genuine INT 19h AH=04h receive
registers, empty-input behavior, and error conventions remain UNVERIFIED.

## Tests

- `INPUT #1,D$` reads a CR-terminated serial record into a string scalar.
- `INPUT #1,A` reads a decimal numeric field into a numeric scalar.
- `INPUT "Name";D$` reads and stores a keyboard response line.
- `INPUT$(n,#1)` returns the requested bytes from COM1.
- `INPUT$(n)` returns keyboard bytes without echoing them.
