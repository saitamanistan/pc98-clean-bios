# PRINT statement: numeric expression output

## Initial scope

This sheet covers console `PRINT` of numeric expressions and the ordinary
statement separators needed to display calculated values. It does not yet
specify `PRINT USING`, file/printer output, `TAB`, or `SPC`.

## Contract from the reference manual

- `PRINT <expression-list>` evaluates and displays each value. An empty list
  performs a newline.
- Numeric output reserves a sign column: a positive value has a leading blank;
  a negative value has a minus sign. A blank follows each numeric value.
- A comma advances to the next 14-character output zone. A semicolon, or
  adjacent quoted strings, continues immediately after the previous output.
- A final comma or semicolon suppresses the newline and lets a later PRINT
  continue on the same line.
- Single-precision values use fixed notation when up to 6 digits can be shown
  without loss of precision; double-precision values use fixed notation when
  up to 16 digits can be shown without loss. Other values use exponent form.
- If the value cannot fit in the remaining line width, output starts on the
  next line.
- `?` may be used as a short form of `PRINT`; when such a line is later shown
  by `LIST` it appears as `PRINT`.
- In the genuine-ROM test rig, `PRINT "ABC` at the end of a line prints
  `ABC`; the closing quote may be omitted at that position.

The manual does not make exact exponent thresholds or all rounding cases
clear in its OCR text. The genuine ROM's numeric-overflow output uses an
uppercase `E` exponent marker (MEASURED; see
[`numeric-runtime.md`](../numeric-runtime.md)). Exponent spelling for
ordinary values is also MEASURED (genuine-diff rig capture, 2026-12-05):
the exponent carries at least two digits, zero-padded (`3.6288E+06`,
`3E+08`), and a magnitude below 1 prints no leading zero before the
decimal point (`.333333`). Exact switching thresholds, zone behavior,
screen width/mode interaction, and control-character handling remain
UNVERIFIED.

## Required runtime coverage when implementation begins

Coverage spans integer and real expression output, positive/negative sign
columns, trailing blank, comma zones, semicolon continuation, suppressed
newline, empty PRINT, fixed/exponent format selection, rounding, and line
wrap. Expected byte-for-byte output for
ROM-specific formatting requires a measurement against the target ROM first.

## Evidence

NEC *N88-BASIC(86) Reference Manual*, PRINT entry, printed pp. 124–125:
[manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).
