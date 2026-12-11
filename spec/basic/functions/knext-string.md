# KNEXT$ (name unresolved)

## Contract

- The supplied token inventory contains `KNEXT$`, but the consulted N88-BASIC(86) Reference Manual index and function entry use the name `KEXT$` (printed p.86). The OCR does not establish that these spellings are aliases.
- Therefore no signature or runtime behavior is assigned to `KNEXT$` from this manual. The separate `KACNV$` entry is documented on printed p.85; it is not substituted here.
- **ROM/DISK:** The manual documents `KEXT$` as DISK mode, but that statement cannot safely be transferred to the differently named inventory token.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), index p.12 and function section printed p.86.

## Tests

Keep `KNEXT$` UNVERIFIED until the spelling is reconciled against the target ROM/manual. Do not create runtime tests from the similar name alone.

## In-tree decision (2026-12-05)

The bench tokenizer accepts the manual's spelling `KEXT$`
as an alias of token 4Ah (basic/tools/tokens.py); the
canonical table name stays `KNEXT$`, which is also what
LIST prints. The function is implemented in-tree under
that token with the kext-string.md contract. Which
spelling (or both) the genuine ROM accepts stays
UNVERIFIED; the alias is a bench/interpreter decision,
not a claim about the ROM.
