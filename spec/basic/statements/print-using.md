# PRINT USING

## Contract

- **Forms:** `PRINT USING <format>; <expression>[, <expression>…]` (the
  separator between expressions may be `,` or `;`; the result is the same).
- **Effect:** each expression is formatted by the format string and written to
  the current output target (`PRINT #n, USING` included).
- `USING` is a reserved word; the format argument is any string expression.

### Manual reference (N88-BASIC(86) manual, PRINT USING pp. 195–197)

The manual documents the following field characters. They are the baseline
against which the ROM measurements below were taken.

- `!` outputs only the first character of the value.
- `&` outputs the whole string.
- `\ n spaces \` outputs the first n+2 characters, left-justified and padded
  with spaces when shorter; extra characters are ignored.
- `#` marks one digit position; the number is right-justified in the field.
- `.` marks the decimal point; redundant fraction positions are filled with 0.
- `+` at the start or end of the format prints the sign before or after the
  number; a second `+` is treated as a literal character.
- `-` at the end prints `-` after a negative number; elsewhere it is literal.
- `**` at the start fills leading blanks with `*` and reserves two positions.
- `\` at the start of a numeric field prints a backslash immediately before
  the number and reserves two positions; `**\` reserves three.
- `,` inside the digit run separates thousands; after the digits it prints a
  trailing comma.
- `^^^^` after the digit run selects exponent (floating-point) form.
- `_` makes the following character literal; other characters print literally.
- When the number is wider than its field, `%` is printed immediately before
  the number.
- The control-character pattern repeats for each successive expression.

### ROM-measured behaviour (PC-9821 reference ROM, Unicorn differential, 2026-12-07)

The reference ROM's `PRINT USING` differs from the manual in the string
fields. Measured facts:

- `!` prints the first character of the string value.
- `@` prints the whole string value.
- `&` **prints literally**; it is not a string field on the ROM
  (`PRINT USING "!&"; "ABC","DEF","GHI"` prints `A&D&G&`).
- `\   \` (single backslash, spaces, single backslash) **prints literally**:
  a single `\` not followed by `\` is a literal character
  (`PRINT USING "!|\   \|&"; "ABC","HELLO","XYZ"` prints
  `A|\   \|&H|\   \|&X|\   \|&`).
- `\\` is the numeric backslash field: it prints `\` immediately before the
  number and reserves two positions total (`\\` with `5` prints `\5`). A
  string value reaches a numeric field as a type error:
  `PRINT USING "\\"; "ABC"` reports `Type mismatch in <line>`.
- A format that contains no field reports `Illegal function call in <line>`
  regardless of the value type (`PRINT USING "&"` with a string or a number).
- `###.##` right-justifies; the fraction is zero-padded and the stored value
  is rounded half away from zero (`12.345` → `12.35`, `-0.005` → ` -0.01`);
  an integer part of zero prints `0` in the units position
  (`#.##` with `0.5` → `0.50`).
- `+` as the first field character prints the sign immediately before the
  first digit, not at the field edge (`+###` with `5`,`-5` → `  +5  -5`).
- `-` as the last field character prints `-` after a negative value and a
  space for a positive one (`###-` with `5`,`-5` → `  5   5-`).
- `$$` prints one literal `$` and a floating `$` immediately before the first
  digit (`$$##.##` with `12.34` → `$$12.34`).
- `**` fills unused leading digit positions with `*`
  (`**##.##` with `12.34` → `**12.34`).
- `,` groups thousands; commas survive an overflow
  (`#,###` with `12345` → `%12,345`).
- `^^^^` selects exponent form with a signed two-digit exponent
  (`##.##^^^^` with `12.345` → ` 1.23E+01`).
- Overflow prints `%` immediately before the number rendered with the field's
  fraction digits (`###.##` with `1234.5` → `%1234.50`,
  `##.##` with `123.45` → `%123.45`, `#.##` with `12.345` → `%12.35`).
- `_` escapes the next character (`_#.#` with `1.5` → `#%1.5`; the leading
  `.#` field has no integer position, so the integer part overflows).
- The pattern repeats for each expression; `,` and `;` separators print
  nothing themselves, so formatted fields abut.
- When a field would consume a value and the expression list is empty, the
  whole output stops (trailing literals are suppressed too)
  (`PRINT USING "!|\\   \\|&"; "ABC"` prints `A|`).

Unverified on the ROM (UNVERIFIED): the `\\` field with more than one digit
position, negative values in `^^^^` form, `+` as a trailing sign character,
the floating `$` and `**` fill when the integer part does not fill the field,
the number of fraction digits beyond seven, and value/type checks of a
numeric value in a string field.

## Tests

- `!` first character, `@` whole string; `&` and a single `\` print
  literally; `\\` renders `\5` and rejects a string with `Type mismatch`.
- A `#` field right-justifies a short integer and leaves leading spaces; a
  decimal `.` field pads missing fraction digits with 0 and rounds half away
  from zero.
- `+` first prints the sign before the number; `-` last prints it after a
  negative number and a space for a positive one.
- `**` fills the leading blanks with `*`; `$$` prints a literal `$` plus the
  floating `$`.
- A comma inside the digit run inserts thousand separators, also under
  overflow; `^^^^` selects exponent form.
- A number too wide for its field is printed with a leading `%`.
- The repeating pattern formats successive expressions in order and stops at
  the first field without a value.
- A format without any field reports `Illegal function call`.
- `_` renders the next control character literally.
