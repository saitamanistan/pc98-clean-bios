# BIOS resident library private ABI

## Scope

This is a private interface between the BASIC and BIOS images built by this
project. It is not a PC-98 or NEC BIOS compatibility contract. Mixed images
must validate the table before calling it.

The table is at physical `F000:2D00` in BIOS bank 6. Bytes 0–3 are the ASCII
signature `PBIO`; bytes 4–5 are the little-endian ABI version; bytes 6–7 are
the little-endian table length. Version 1 has a far-jump instruction at
`F000:2D08`, whose target is the PAINT fill service. BASIC cold start accepts
only the signature, version 1, and a table length of at least 13 bytes.

Entries are stable by position. New entries may only be appended, and any
table layout or calling-convention change requires a version increase. An
existing entry must never be renumbered or repurposed.

## PAINT service, entry 0

BASIC makes a far call to `F000:2D08` using the gcc-ia16 far-call ABI and
passes one far pointer to a 28-byte request. The service returns its status in
AX: 0 for completion, 1 for the existing out-of-window condition. It preserves
the caller's DS and SS. The request contains signed 16-bit seed X/Y, fill and
border palette values, signed 16-bit inclusive clip bounds (left, right, top,
bottom), a far pointer to the 4,096-byte workspace, and far function pointers
for pixel read and write callbacks. Callback signatures are `int(int,int)`
and `void(int,int,int)` using the same far-call ABI.

Request byte offsets are fixed: `00h` seed X, `02h` seed Y, `04h` fill,
`06h` border, `08h` clip left, `0Ah` clip right, `0Ch` clip top, `0Eh` clip
bottom, `10h` workspace pointer, `14h` read callback, and `18h` write
callback. Integer fields are little-endian 16-bit values; far pointers are
offset followed by segment. The request length is 1Ch bytes.

The workspace is owned by this BIOS service and supplied from reserved RAM
outside BASIC's BSS. Its first 2,048 bytes are 1,024 unsigned 16-bit X values;
the following 2,048 bytes are the corresponding Y values. This keeps the
existing 1,024-entry scanline stack limit and its overflow behavior unchanged.
The RAM is reserved by the BASIC image layout but is not BASIC BSS; this is a
shared-RAM workspace, not storage in the read-only BIOS bank.

The engine keeps the current implementation's clipping, palette comparison,
span traversal, callback order, and stack limit unchanged. The service is
unavailable if BASIC cold start does not validate this table. PAINT then
prints `?DE` and stops that statement without attempting a call.
