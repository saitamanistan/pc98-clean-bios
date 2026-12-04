# PRINT USING

## Contract

- **Forms:** `PRINT USING <format>; <expression>[, <expression>…]` (the
  separator between expressions may be `,` or `;`; the result is the same).
- **Effect:** each expression is formatted by the format string and written to
  the screen.

### String fields

- `!` outputs only the first character of the value.
- `&` followed by n spaces outputs the first n+2 characters, left-justified and
  padded with spaces when shorter; extra characters are ignored.
- `@` outputs the whole string; with several `@` fields the expressions are
  consumed in order and surplus `@` fields are ignored.

### Numeric fields

- `#` marks one digit position; the number is right-justified in the field.
- `.` marks the decimal point; redundant fraction positions are filled with 0.
- `+` at the start or end of the format prints the sign before or after the
  number; a second `+` is treated as a literal character.
- `-` at the end prints `-` after a negative number; elsewhere it is literal.
- `**` at the start fills leading blanks with `*` and reserves two positions.
- `\` at the start prints a backslash immediately before the number and
  reserves two positions.
- `**\` combines both and reserves three positions.
- `,` inside the digit run separates thousands; after the digits it prints a
  trailing comma.
- `^^^^` after the digit run selects exponent (floating-point) form.

### Other characters

- `_` makes the following character literal.
- Any other character is printed literally before or after the number; Japanese
  characters cannot be used.

### Field overflow

- When the number is wider than its field, `%` is printed immediately before
  the number. If rounding makes the exponent exceed the field, `%` is printed
  as well.

### Multiple expressions

- The control-character pattern repeats for each successive expression.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `PRINT USING` entry,
  printed pp. 195–197.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- A `#` field right-justifies a short integer and leaves leading spaces.
- A decimal `.` field pads missing fraction digits with 0.
- `+` first prints the sign before the number; `+` last prints it after.
- `**` fills the leading blanks with `*`; `\` prints the backslash prefix.
- A comma inside the digit run inserts thousand separators.
- A number too wide for its field is printed with a leading `%`.
- Two expressions with a repeating pattern are formatted in order.
- `!`, `&` and `@` select one character, n+2 characters and the whole string.
- `_` renders the next control character literally.
- UNVERIFIED: exact rounding of a value that does not fit the fraction field,
  and behaviour with a single-precision value in exponent form.
