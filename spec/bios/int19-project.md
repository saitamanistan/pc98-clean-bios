# INT 19h project serial I/O subset

This sheet records the project-defined subset used by the in-tree BASIC
COM1 text I/O. It is not a claim that these register contracts have been
measured on a genuine BIOS. Genuine behavior for AH=00h–06h remains marked
UNVERIFIED in the individual `spec-19-*.md` sheets.

| AH | Project behavior | Inputs | Result |
|---|---|---|---|
| 00h | Initialize COM1 at 8N1, enable transmit and receive, mark channel open | none | AH=0; 0000:0556h = 0000:0001h |
| 01h | Disable transmit and receive; mark channel closed (project-only assignment, deviation D3 in spec/basic/statements/serial-output.md: the genuine AH=01h belongs to the shared 00h/01h/06h routine and its individual role is UNVERIFIED; this close is retained deliberately because the BASIC CLOSE # path depends on it) | none | AH=0; 0000:0556h = 0000:0000h |
| 02h | Wait for TxRDY, transmit one byte | AL = byte; channel must be open | AH=0 when open; AH=1 when closed |
| 03h, 05h, 06h | Channel-state gate (genuine closed-channel contract, spec-19-03/05/06); open-channel bodies UNVERIFIED and not implemented | channel state | AH=1 when closed; registers unchanged when open |
| 04h | Wait for RxRDY, receive one byte | channel must be open | AL = received byte, AH=0; AH=1 when closed |
| 07h–FFh | Defined compatibility return | none | AH=0 |

COM1 data is port 30h and status/command is port 32h. TxRDY is status bit
0; RxRDY is status bit 1. The channel-open marker is the far pointer at 0000:0556h. The implementation
uses the 8251 mode byte 4Eh (asynchronous, x16, 8-bit, no parity, one stop)
and run command 15h. These values are project assignments for the current
benchable BASIC path; they require genuine-ROM differential validation before
being treated as target-ROM facts.

## Code-derived record (reverse audit, 2026-12-06)

Recorded from the implementation at main `d54ca4b`; a project
assignment, not a genuine measurement. AH=01h close works by
writing a single 00h command byte to port 32h and zeroing both
[0556h] and [0558h] (`src/bios/int19.c:26-30`). The table above
specifies the result of close but not the command byte.
