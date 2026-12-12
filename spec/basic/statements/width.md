# WIDTH

## Contract

- **Form 1:** `WIDTH <columns>[, <rows>]` sets the text screen to 40 or 80
  columns and 20 or 25 rows; an omitted row count leaves the current one.
- **Form 2:** `WIDTH <file descriptor>, <size>` sets the line length of an
  RS-232C or printer device file. `<size>` is 0–255, and 0 means 256. Initial
  value 255.
- **Form 3:** `WIDTH #<file number>, <size>` sets the buffer line length of an
  open RS-232C or printer file; same range and 0-means-256 rule, initial 255.
  On an RS-232C file a carriage return is sent at each `<size>` position.
- **Counting:** a two-byte Japanese character counts as two characters.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `WIDTH` entry, printed
  p. 241.
- **ROM applicability:** `WIDTH 40, 20` is accepted on the PC-9821 reference
  ROM; `PRINT "ABC"; POS(0)` after `WIDTH 40, 20` prints `ABC 3`. Forms 2 and
  3 target device files, whose availability in ROM mode is UNVERIFIED.

## Tests

- `WIDTH 40` and `WIDTH 80` change the cursor column limit; `POS` follows.
- `WIDTH 80,20` changes the row limit; `CSRLIN` range follows.
- A size of 0 is treated as 256.
- UNVERIFIED: effect on an RS-232C device in the minimal configuration.
