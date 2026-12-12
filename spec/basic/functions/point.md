# POINT

This name has two distinct functions in the Reference Manual.

## `POINT(kind)` — last referenced point

- Returns the last graphics point (LP), converting to world or screen coordinates according to `kind` (printed p.122).
- `kind` 0/1 returns world X/Y; 2/3 returns screen X/Y.
- The entry warns that the point may lie outside the window and therefore may not be visible; converted screen coordinates may lie outside the viewport.

## `POINT(x, y)` — pixel color

- Returns the palette index/color at screen coordinate `(x,y)` (printed p.123).
- Outside the viewport it returns -1. In monochrome mode, result is 0 for black/reset or 1 for white/set.

## Mode, errors, and evidence

- Neither function entry is marked DISK-only. Target-ROM graphics support remains UNVERIFIED.
- Invalid coordinate/kind behavior beyond the documented cases is unspecified.
- Evidence: [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed pp.122–123.

## Tests

Keep the overloads separate; test coordinate transforms and viewport boundaries against a measured graphics reference.
