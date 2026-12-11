# AUTO

## Contract

- **Form:** `AUTO [<line>][, [<increment>]]`, at the command level only.
- **Effect:** generates line numbers for typing a program. The prompt is
  the line number followed by a space, or by `*` (and no space) when a
  line with that number already exists. Typing text and return stores
  (or replaces) the line and the number advances by the increment.
- **Defaults:** the line defaults to 10. The increment defaults to 10,
  and the forms without a comma (`AUTO`, `AUTO <line>`) reset it to 10;
  with a comma and no increment (`AUTO <line>,`), the increment of the
  previous `AUTO` is used. `AUTO ,<increment>` starts at line 10.
- **Empty entry:** return alone on an existing line deletes it and
  advances; return alone on a line that does not exist is an
  "Undefined line number" error and ends the session.
- **Ending:** CTRL+C returns to command level; the pending line is not
  stored, and no message or `Ok` is printed. When the next number
  would pass 65529, the session ends silently after the last store.
- **Ranges:** line numbers run to 65529: `AUTO 65529` is accepted,
  `AUTO 65535` is a syntax error. An increment of 0 is an illegal
  function call, reported before the first prompt.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `AUTO` entry,
  printed p. 32; genuine-ROM measurement 2026-12-10 (genuine_diff
  rig: typed AUTO sessions at the genuine editor, with the stored
  program read back from RAM to verify store/delete/replace).
- **ROM applicability:** measured on the genuine interpreter (above);
  compiler behaviour does not apply. Error texts in this
  implementation use the REPL's `?UL` / `?FC` / `?SN` forms for the
  genuine "Undefined line number" / "Illegal function call" /
  "Syntax error" messages.

## Unverified

- Typing text at the prompt that follows a delete within the same
  session: on the measurement rig the genuine editor stopped echoing
  keys after a delete step (repeatedly, with long settling), while
  replace-at-a-prompt measured cleanly in isolation. Recorded as a
  rig limitation; this implementation accepts text normally there.
- `AUTO 0` (the manual's line domain starts at 1; implemented as a
  syntax error) and an increment above 65529 (implemented with the
  same 65529 bound as line numbers).

## Tests

- `tests/cases/auto.toml` (cold REPL sessions): defaults and the
  `*` marker, explicit start/increment, the comma form reusing the
  previous increment, the bare form resetting it, the omitted start,
  delete-by-empty-entry and replace on existing lines, the
  missing-line empty entry (?UL, session ends), increment 0 (?FC),
  an out-of-range start (?SN), and the silent end past 65529.
