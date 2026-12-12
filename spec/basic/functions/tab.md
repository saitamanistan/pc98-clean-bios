# TAB

## Contract

- **Syntax/context:** `TAB(n)` is an output control usable only inside `PRINT`, `LPRINT`, and similar output statements; it cannot be used as a string expression (Reference Manual, printed p.149).
- **Behavior:** Inserts spaces from the beginning of the output line to column `n`. `n` may be `-32768..32767`; negative values are treated as zero. Positive values at least the current `WIDTH` are reduced modulo that width.
- **Errors:** No additional error behavior is specified.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.149.

## Tests

`func_tab_column_negative_and_width_wrap` checks the output column from the
line start, negative input, and reduction modulo the in-tree 80-column width.
Reference-ROM behavior has not been measured.

## In-tree support

`TAB(n)` is implemented as a PRINT output control. The in-tree text width is
fixed at 80 columns; negative values act as zero and values of 80 or more are
reduced modulo 80. Fractional arguments are truncated. If the current output
column is already beyond the target column, no spaces are emitted. Fractional
argument handling, backward TAB behavior, other output devices, and the ROM's
current-width behavior remain UNVERIFIED.
