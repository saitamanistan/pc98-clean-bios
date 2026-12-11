# BIOS resident library private ABI

## Scope

This is a private interface between the BASIC and BIOS images built by this
project. It is not a PC-98 or NEC BIOS compatibility contract. Mixed images
must validate the table before calling it.

The table is at physical `F000:2D00` in BIOS bank 6. Bytes 0–3 are the ASCII
signature `PBIO`; bytes 4–5 are the little-endian ABI version; bytes 6–7 are
the little-endian table length. Version 2 has far-jump instructions at
`F000:2D08` (PAINT fill), `F000:2D0D` (FILL RECT), `F000:2D12` (FILL AREA)
and `F000:2D17` (CLEAR RECT). BASIC cold start accepts only the signature,
version 2, and a table length of at least 28 bytes; if validation fails, no
entry may be called.

Entries are stable by position. New entries may only be appended, and any
table layout or calling-convention change requires a version increase. An
existing entry must never be renumbered or repurposed.

All services use the gcc-ia16 far-call ABI, preserve the caller's DS and SS,
and return 0 in AX. Availability is a caller-side precondition established
by the cold-start validation above: a service is never invoked when the
table did not validate. A BASIC statement whose service is unavailable
prints `?DE` and stops that statement without attempting a call; `?DE` here
is a project safety error, not a measured BASIC error contract.

## PAINT service, entry 0

BASIC makes a far call to `F000:2D08` and passes one far pointer to a
28-byte request. The service returns its status in AX: 0 for completion, 1
for the existing out-of-window condition. The request contains signed
16-bit seed X/Y, fill and border palette values, signed 16-bit inclusive
clip bounds (left, right, top, bottom), a far pointer to the 4,096-byte
workspace, and far function pointers for pixel read and write callbacks.
Callback signatures are `int(int,int)` and `void(int,int,int)` using the
same far-call ABI.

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

## FILL RECT service, entry 1

BASIC makes a far call to `F000:2D0D` and passes one far pointer to a
22-byte request: `00h` corner X1, `02h` corner Y1, `04h` corner X2,
`06h` corner Y2, `08h` fill palette, `0Ah` clip left, `0Ch` clip right,
`0Eh` clip top, `10h` clip bottom, `12h` write callback far pointer.
Integer fields are signed little-endian 16-bit values; the far pointer is
offset followed by segment. The write callback has the signature
`void(int,int,int)` (X, Y, palette) using the same far-call ABI.

The service normalises the corner order, insets the rectangle by one pixel
on every side, clips the result to the inclusive clip bounds, and writes
every remaining pixel row by row, left to right, through the callback. An
empty result writes nothing. This is exactly the behaviour the BASIC-side
`mdl_gfx_fill_rect` loop had before relocation; the loop body moved, its
semantics did not.

## FILL AREA service, entry 2

BASIC makes a far call to `F000:2D12` and passes the same 22-byte request
layout as entry 1; the clip fields are ignored. The service normalises the
corner order and writes every pixel of the full rectangle, row by row,
left to right, through the write callback. This is exactly the behaviour
the BASIC-side `mdl_gfx_fill_area` loop had before relocation.

## CLEAR RECT service, entry 3

BASIC makes a far call to `F000:2D17` and passes one far pointer to a
10-byte request: `00h` corner X1, `02h` corner Y1, `04h` corner X2,
`06h` corner Y2, `08h` inset flag (nonzero requests the one-pixel inset).
Integer fields are signed little-endian 16-bit values.

The service applies the optional inset, clamps the rectangle to the
640x400 graphics area, and clears the region in all three graphics
planes, masking the partial bytes at the left and right edges. It takes
no callbacks: the plane writes are identical in every environment the
set runs in. An empty result writes nothing. This is exactly the
behaviour the BASIC-side `mdl_gfx_clear_rect` loop had before relocation.
