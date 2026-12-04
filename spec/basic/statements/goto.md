# GOTO

## Contract

- **Forms:** `GOTO <line>` and `GOTO <label>`; `GO TO <line>` with exactly one
  space between `GO` and `TO` is the same statement.
- **Behaviour:** execution continues at the named line (or at the line that
  carries the label) instead of the next statement. The rest of the current
  line is not executed.
- **Label v. number:** a label is a named target; the manual allows either
  spelling in the command reference.
- **Spacing:** `GO` followed by two or more spaces is *not* interpreted as
  `GOTO`.
- **Interaction with loops:** jumping into or out of a `WHILE … WEND` loop is
  documented as unsupported (see `while-wend.md`); a test may assert control
  transfer, not the loop state afterwards.
- **Errors:** the manual does not state the message for a missing line or
  label. UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `GOTO/GO TO` entry,
  printed p. 115.
- **ROM applicability:** manual contract; measurement against the ROM bank is
  pending.

## Tests

- A forward jump skips intervening statements; the skipped statements leave
  no observable effect.
- A backward jump re-executes a statement that increments a counter; the
  counter is observable after a terminating condition.
- `GO TO` with one space reaches the same target as `GOTO`; two spaces must
  be rejected or treated differently — exact outcome UNVERIFIED.
- Jumping to a defined label behaves like jumping to its line number.
- UNVERIFIED: undefined line number / undefined label error text and
  behaviour.
