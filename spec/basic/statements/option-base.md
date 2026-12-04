# OPTION BASE

## Contract

- **Form:** `OPTION BASE <0 or 1>`.
- **Effect:** sets the lower bound of array subscripts; 0 is the default.
- **Order:** the statement has an effect only before an array has been
  generated (declared or implicitly created by reference). It cannot be set
  or changed afterwards; doing so raises `Duplicate Definition`. Existing
  arrays keep the lower bound they had when generated.
- **Reset:** `RUN` or `CLEAR` restores the choice.
- **Subscript 0:** with `OPTION BASE 1`, using subscript 0 raises
  `Subscript out of range`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `OPTION BASE` entry,
  printed p. 168.
- **ROM applicability:** `OPTION BASE 1`, its effective bounds, and rejection
  after array generation were measured on the genuine ROM in NP2kai, VX model,
  640 KB conventional memory + 13,312 KB extended memory. Reset behavior is
  from the manual contract and remains unmeasured.

## Tests

- With `OPTION BASE 1`, `DIM A%(3)` accepts subscripts 1–3 and rejects 0;
  an implicit array accepts 1–10.
- Setting the base twice, or setting it after an array has been generated,
  reports `Duplicate Definition`.
- `RUN` or `CLEAR` allows a different base afterwards.

## In-tree implementation status

`OPTION BASE` is outside the current integer-array implementation slice, which
uses a fixed lower bound of zero. The measured contract above is recorded for a
later implementation stage. Rejection after array generation is covered by
the measured `Duplicate Definition` rule in the DIM sheet.
