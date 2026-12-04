# BASIC serial output (ROM subset)

This sheet specifies the first serial output path. `OPEN "COM1:" AS #1`
opens the project serial channel, `PRINT #1, item[, item...]` writes the
same item formatting used by `PRINT` to that channel, and `CLOSE #1` closes
it. The implemented subset accepts only COM1 and file number 1. `PRINT`
without a file number continues to write to the screen. A completed PRINT
without a trailing `;` or `,` writes CR/LF; a trailing separator suppresses
the line ending. Numeric formatting follows `print.md`.

The program may use the COM1 channel only after OPEN. Unsupported device
names, file numbers, OPEN modes, and file I/O statements are outside this
subset and report `?SN`.

## BIOS mapping

The BASIC machine layer maps open, transmit-one-byte, and close to INT 19h
AH=00h, AH=02h, and AH=01h respectively. Transmit passes the byte in AL.
The BIOS implementation initializes the 8251 in asynchronous 8-bit,
no-parity, one-stop-bit mode, records the open state at 0000:0556h, waits
for TxRDY at port 32h, and writes the byte to port 30h. Close disables
transmit/receive and clears the open marker. These are project assignments
for this ROM milestone; the register contract is recorded in
[`../bios/int19-project.md`](../../bios/int19-project.md), while genuine ROM
contracts remain UNVERIFIED in `../bios/spec-19-00.md` through `spec-19-06.md`.

## Evidence boundary

The language form and intended text-file behavior are documented in the
N88-BASIC(86) reference manual. This sheet claims only the subset and the
project BIOS mapping above. ROM-level tests capture bytes written to the
COM1 data port and compare them with expected text.
