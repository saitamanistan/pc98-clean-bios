# INPUT$

## Contract

- **Signature/result:** `INPUT$(byte-count[, [#]file-number])` returns a string of the requested byte length (Reference Manual, printed p.83).
- **Source:** If file number is omitted, input comes from the keyboard without echo. Otherwise the number identifies a file opened with `OPEN`.
- **Behavior:** Reads bytes already buffered, or waits until the requested number of characters are input. Unlike `INPUT`/`LINE INPUT`, it can receive characters such as carriage return. STOP and CTRL+C are excluded from the otherwise unfiltered keyboard characters.
- **Errors and limits:** The entry does not specify valid byte-count bounds, invalid file/mode behavior, or short-file behavior.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability remains UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.83.

## Tests

Keyboard and file-source boundary behavior requires direct ROM measurement.
