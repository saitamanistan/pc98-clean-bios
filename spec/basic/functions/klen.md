# KLEN

## Contract

- **Signature/result:** `KLEN(string[, kind])` returns the count of characters matching `kind` (Reference Manual, printed p.89). If omitted, `kind` defaults to 0.
- **Kinds:** 0 total characters (Japanese characters and each KI/KO code count as one); 1 one-byte alphanumeric/kana; 2 two-byte Japanese characters excluding KI/KO; 3 two-byte fullwidth; 4 two-byte halfwidth; 5 KI/KO codes.
- **Mode:** The entry is marked DISK mode. ROM support is not specified by this entry.
- **Errors:** Invalid `kind` behavior is not specified.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed pp.89–90.

## Tests

Test documented character classes and counts in DISK mode; ROM availability and invalid-kind behavior remain unverified.
