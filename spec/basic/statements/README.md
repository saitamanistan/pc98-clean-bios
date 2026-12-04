# Statement specifications

Contracts for N88-BASIC(86) statements, written for test-driven work: each
sheet states the observable behaviour a test can assert, and labels anything
the manual leaves open as **UNVERIFIED** instead of guessing. Tests derive
from these sheets; when a test exposes a gap, the sheet is corrected first.

The reference manual used is the MS-DOS-edition *N88-BASIC(86) Reference
Manual*. It documents ROM-mode and DISK-mode behaviour together, so every
sheet carries a ROM-applicability note. No sheet quotes the manual's sample
programs; examples in the manual are illustrative only and are not part of
the contract.

## Sheets

- [`goto.md`](goto.md) — `GOTO` / `GO TO`
- [`gosub.md`](gosub.md) — `GOSUB`
- [`return.md`](return.md) — `RETURN`
- [`if.md`](if.md) — `IF … THEN … ELSE` / `IF … GOTO … ELSE`
- [`for-next.md`](for-next.md) — `FOR … TO … STEP` … `NEXT`
- [`while-wend.md`](while-wend.md) — `WHILE` … `WEND`
- [`end.md`](end.md) — `END`
- [`stop.md`](stop.md) — `STOP`
- [`run.md`](run.md) — `RUN`
- [`cont.md`](cont.md) — `CONT`
- [`rem.md`](rem.md) — `REM`

## Conventions

- "true" means a numeric value other than zero; "false" means zero.
- "next statement" means the following statement in the same line if one
  exists, otherwise the first statement of the next line.
- A condition, line-number lookup or variable type that the manual does not
  specify is UNVERIFIED, and a test must not assume a particular result
  until the ROM measurement exists.
