# PAINT

## Contract

- **Form:** `PAINT [(x, y)][, <fill palette>][, <border palette>]`, with
  `STEP` for relative coordinates.
- **Effect:** fills the region enclosed by `<border palette>` with
  `<fill palette>`, starting from (x, y).
- **Defaults:** the fill colour defaults to the current graphics foreground
  colour; the border colour defaults to the fill colour.
- **Boundaries:** the viewport border counts as a fill boundary. If the start
  point already has the border colour no drawing occurs.
- **Error:** a start point outside the window raises `Illegal function call`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `PAINT` entry, printed
  pp. 169–171.
- **ROM applicability:** manual contract; ROM measurement pending.
- **Mixed-image behavior:** this implementation calls the project-private
  BIOS resident-library ABI in `spec/bios/resident-library.md`. At cold start,
  a missing or unsupported table makes PAINT print `?DE` and stop safely.
  This is a project safety error, not a measured BASIC error contract.

## Tests

- A closed outline is filled up to its border.
- A start point on the border leaves the screen unchanged.
- A start point outside the window raises `Illegal function call`.
- UNVERIFIED: behaviour on an open outline and fill of a region touching the
  viewport edge.

## Verified subset for this implementation stage

- PAINT fills a closed solid outline using an explicit fill and border palette.
- A start point on the border is left unchanged.
- The current scanline work stack is bounded; behavior when a highly fragmented
  region exceeds that capacity is UNVERIFIED.
- Tile fills and interactions with non-rectangular `VIEW` borders remain
  unimplemented.
- The resident service's fixed table and shared 4,096-byte RAM workspace are
  project-private implementation details; they do not change PAINT semantics.
