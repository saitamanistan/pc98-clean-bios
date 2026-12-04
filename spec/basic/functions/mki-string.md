# MKI$ / MKS$ / MKD$

## Contract

- **Forms:** `MKI$(<integer value>)`, `MKS$(<single-precision value>)`,
  `MKD$(<double-precision value>)`.
- **Result:** the value packed into 2, 4 or 8 characters respectively.
- **Encoding:** the internal representation of the number is used unchanged; the
  bytes are the character codes of that representation (for integers, the low
  byte first).
- **Use:** inverse of `CVI`, `CVS` and `CVD`; the packed strings are stored in
  random-file fields with `LSET`/`RSET` and `PUT`.
- **Difference from STR$:** this is a binary packing, not a decimal rendering.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `MKI$/MKS$/MKD$` entry,
  printed p. 147.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.
  formats belong to the file layer.

## Tests

- The returned string has 2, 4 or 8 bytes.
- `CVI`, `CVS` and `CVD` recover the original value.
- An integer whose representation is `&H4241` packs as the two characters with
  codes `&H41` and `&H42`, in that order.
