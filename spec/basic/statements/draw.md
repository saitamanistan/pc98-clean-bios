# DRAW

> **Status: Temporarily shelved (build-time excluded) — 2026-12-04**
>
> - **Reason:** Free space in the 32 KiB BASIC ROM bank (`basic.bin`) while keeping all source code and test cases intact.
> - **Current runtime behavior:** `DRAW` is excluded at build time (`BASIC_ENABLE_DRAW ?= 0` in `basic/Makefile`). Executing `DRAW` falls through to the interpreter's unsupported-statement error (`?SN`). Tokenization and `LIST` remain intact.
> - **How to restore:** Build with `BASIC_ENABLE_DRAW=1` (or change `BASIC_ENABLE_DRAW ?= 0` to `BASIC_ENABLE_DRAW ?= 1` in `basic/Makefile`), and remove `deferred = true` from `basic/tests/cases/graphics/draw.toml` (and remove/defer the shelved `?SN` check).

## Contract

- **Form:** `DRAW <string expression>`.
- **Effect:** executes a sequence of graphic drawing subcommands in world
  coordinates.
- **Subcommand grammar:** `[<modifier>]<identifier>[<parameter1>][, <parameter2>…]`.
- **Modifiers:** `B` performs no drawing and only moves LP to the position the
  subcommand would reach; `N` moves LP to (0, 0) after the subcommand. `BN` or
  `NB` draws nothing and sets LP to (0, 0).
- **Identifiers:** one letter each. The manual defines `A`, `C`, `D`, `E`,
  `F`, `G`, `H`, `L`, `M`, `P`, `Q`, `R`, `S`, `T`, `U`, `W`, `X`, `Y` and
  `Z`. `D/E/F/G/H/L/R/U` move from LP along the documented axes and draw a
  line; `M` draws to an absolute world coordinate; `W` draws to a relative
  coordinate pair. `A` selects a DRAW rotation state 0–3: 0, 90, 180 or 270
  degrees clockwise. `C`
  selects DRAW's palette, `S` its relative-move scale, `Y` the line style,
  and `Z` the fill color or tile. `P` fills the region at LP and `Q/T` draw
  relative rectangles (T also fills). `X` executes a string variable's
  subcommand sequence. See the manual for syntax and state persistence.
- **Implemented subset:** D/E/F/G/H/L/R/U straight moves, absolute M and
  relative W moves, relative Q outline and T filled rectangles, integer C
  palette, S scale, Y line-style state, and P/Z palette fills, plus B/N
  modifiers, with literal-string arguments. A rotates D/E/F/G/H/L/R/U
  movement vectors. DRAW parameters accept decimal integers, hexadecimal
  constants followed by `;`, and numeric variables in `=<variable>;` form.
  P/Z currently support palette colors only. Other identifiers and general
  variable/string-expression arguments remain unimplemented.
- **Parameters:** a numeric constant (an optional `;` follows, and a `;` is
  required after hexadecimal constants) or `=<variable>;`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `DRAW` entry, printed
  pp. 96–99.
- **ROM applicability (measured 2026-12-07, genuine-diff rig):** the
  reference PC-9821 ROM reports `Feature not available in <line>` for
  `DRAW` in every tested context (direct mode, after `SCREEN 2`, with or
  without subcommand modifiers). The ROM never renders a DRAW sequence, so
  a genuine-ROM VRAM differential has nothing to compare: the only
  ROM-observable is the error text itself. `BASIC_ENABLE_DRAW=1` keeps the
  in-tree DRAW behind the same flag for a build that goes beyond the ROM
  surface, and that code path currently does not compile (a pre-existing
  `find_var` call arity error in the shelved block) — restoring it is
  separate from ROM compatibility work.

## Tests

- `D/E/F/G/H/L/R/U` move LP in the expected direction and draw the expected
  endpoints.
- `M` moves to an absolute world coordinate; `W` moves by a relative pair.
  `S` scales relative moves, `C` selects their drawing palette, and `Y` sets
  the line-style mask.
- `P` flood-fills the region at LP using its optional boundary palette and
  the current `Z` fill palette.
- `B` moves LP without drawing; `N` resets LP to (0, 0); combined `BN` does
  not draw and resets LP.
- Numeric variable parameters written as `=<variable>;` use the current
  numeric value of the named variable.
- `A0;` through `A3;` rotate subsequent D/E/F/G/H/L/R/U movement vectors by 0,
  90, 180, or 270 degrees clockwise. The rotation persists across DRAW
  statements until changed.
- UNVERIFIED: conversion of fractional numeric variables to DRAW integer
  parameters and exact handling of variable type suffixes.
- UNVERIFIED: whether rotation transforms absolute M coordinates, relative
  coordinate pairs, and Q/T rectangles; invalid A values.
- UNVERIFIED: exact DRAW raster and rotation results measured against a
  reference ROM.
