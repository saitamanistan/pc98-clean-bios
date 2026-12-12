# TIME$

## Contract

- **Read form:** `TIME$` returns the current time formatted as `hh:mm:ss` in 24-hour time (Reference Manual, printed p.152).
- **Set form:** `TIME$="hh:mm:ss"`; hour must be `00..23`, minute and second `00..59`. The manual says the clock is battery-backed and maintained automatically.
- **Errors:** Invalid combinations or delimiters are not specified in this entry.
- **Mode:** No DISK-only marker appears in the entry; target-ROM availability and clock implementation remain UNVERIFIED.
- **Evidence:** [Reference Manual OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt), printed p.152.

## Tests

Measure read formatting, boundary setting, and clock persistence on the target ROM.
