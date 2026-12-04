# DATE$

## Contract

- **Read form:** `DATE$` returns the current date string in `yy/mm/dd` format.
- **Set form:** `DATE$="yy/mm/dd"` sets the date. The year field is 00–99, month 01–12, and day 01–31; fields are separated by `/`.
- **Side effect:** The manual says the date is maintained by battery backup. Validation of calendar combinations (such as month-specific day limits) is not described in this entry and remains UNVERIFIED.
- **Mode:** The entry is not marked DISK-only. Target ROM availability and battery/date behavior require direct confirmation.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, DATE$ entry, printed p. 59. [OCR](https://archive.org/stream/N88BASIC86Manual/N88-BASIC%2886%29_Manual_djvu.txt).

## Tests

No runtime test is claimed. Date setting is a hardware side effect and needs controlled reference-ROM testing; reads need a clock-controlled fixture.
