# KNEXT$ (name unresolved)

## Contract

- The supplied token inventory contains `KNEXT$`, but the consulted N88-BASIC(86) Reference Manual index and function entry use the name `KEXT$` (printed p.86). The OCR does not establish that these spellings are aliases.
- Therefore no signature or runtime behavior is assigned to `KNEXT$` from this manual. The separate `KACNV$` entry is documented on printed p.85; it is not substituted here.
- **ROM/DISK:** The manual documents `KEXT$` as DISK mode, but that statement cannot safely be transferred to the differently named inventory token.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), index p.12 and function section printed p.86.

## Tests

Keep `KNEXT$` UNVERIFIED until the spelling is reconciled against the target ROM/manual. Do not create runtime tests from the similar name alone.
