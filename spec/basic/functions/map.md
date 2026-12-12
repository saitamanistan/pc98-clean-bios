# MAP

## Contract

- **Form:** `MAP(<expression>, <function>)`.
- **Result:** converts a coordinate between world and screen systems:
  - 0 — world X to screen X;
  - 1 — world Y to screen Y;
  - 2 — screen X to world X;
  - 3 — screen Y to world Y.
- **Out of range:** a result outside either system is not an error.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `MAP` entry, printed
  p. 143.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- With the default window and viewport, a world coordinate maps to the
  expected screen coordinate and back.
- Function values 0–3 select the four directions.
- UNVERIFIED: conversion when the window is inverted or zero-sized.
