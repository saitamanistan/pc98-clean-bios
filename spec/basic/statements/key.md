# KEY

## Contract

- **Form:** `KEY <key number>, <string>`.
- **Effect:** defines the string produced by a function key when pressed.
- **Key number:** 1–10, matching the function keys in order.
- **Length:** at most 15 bytes of text or control characters per key.
- **Persistence:** a definition stays until redefined or reset.
- **Limitation:** two-byte Japanese characters cannot be defined.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `KEY` entry, printed
  p. 127.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- After definition, pressing that function key enters the defined text.
- A definition of 15 bytes is accepted; longer input is UNVERIFIED.
- UNVERIFIED: a definition containing a two-byte character.
