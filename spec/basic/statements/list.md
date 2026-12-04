# LIST

## Contract

- **Forms:** `LIST [<start>][-<end>]`, `LIST <start>`, `LIST -<end>`.
- **Effect:** displays the resident program on the screen.
  - `<start>-<end>` lists that range;
  - `<start>` lists from that line upward;
  - `-<end>` lists from the first line through `<end>`;
  - no argument lists the whole program.
- **Current line:** `.` selects the interpreter's current line — the last line
  shown by `LIST` or last changed.
- **Interruption:** BREAK or `CTRL+C` ends the listing.
- **Result:** control returns to command level.
- **Compiler:** unavailable.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `LIST/LLIST` entry,
  printed pp. 138–139.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Each form lists the documented selection.
- Listing ends at BREAK and returns to command level.
- UNVERIFIED: exact spacing of the line number in the output.
