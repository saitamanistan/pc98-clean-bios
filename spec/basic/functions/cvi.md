# CVI / CVS / CVD

## Contract

- **Forms:** `CVI(<2-character string>)`, `CVS(<4-character string>)`,
  `CVD(<8-character string>)`.
- **Result:** the numeric value whose internal representation is the string
  bytes.
- **Use:** inverse of `MKI$`, `MKS$` and `MKD$`; the pairs convert numbers to and
  from the packed form used in random files.
- **Byte order:** the low byte comes first (the manual shows the two bytes of
  the integer representation in reversed order in the packed string).
- **Errors:** a string of the wrong length: UNVERIFIED.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CVI/CVS/CVD` entry,
  printed p. 90; packing description in `MKI$/MKS$/MKD$`, printed p. 147.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.
  formats belong to the file layer.

## Tests

- `CVI(MKI$(n))`, `CVS(MKS$(x))` and `CVD(MKD$(x))` return the original values.
- The byte order of `MKI$` output matches the low-byte-first packing.
- UNVERIFIED: wrong-length argument.
