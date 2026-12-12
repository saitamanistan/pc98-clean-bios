# SEARCH

## Contract

- **Signature/result:** `SEARCH(integer-array, integer-value[, start-index[, step]])` searches a one-dimensional integer array and returns the subscript of the first match, or -1 when no match exists (Reference Manual, printed p.143).
- **Array/input:** The array must be an integer array declared with `DIM` before the call. The search value must be an integer; a real value is converted to integer first.
- **Traversal:** Omitted start index begins at the first array element. Omitted step defaults to 1.
- **Mode:** Explicitly marked DISK mode; ROM support is not specified by this entry.
- **Errors:** Invalid array, index, or step behavior beyond the listed requirements is not stated.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.143.

## Tests

Test hit/miss and optional traversal parameters in DISK mode; ROM availability remains unverified.
