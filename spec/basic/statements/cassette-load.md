# Cassette LOAD — the BASIC-side load path

Consumer half of the cassette item. The item scoping, the
two-layer split (ROM side vs test bench) and the interface /
tape-format facts live in
[../bios/spec-1a-cmt.md](../../bios/spec-1a-cmt.md); this sheet
states where a cassette-loaded program lands and how the load
behaves — for the genuine interpreter as reference, and for
this project's BASIC as the testable contract.

## The statements (language level)

From the N88-BASIC(86) reference manual:

- `LOAD "CAS1:name"` / `LOAD "CAS2:name"` [,R] — CAS1:
  selects 1200 baud, CAS2: 600 baud; both require the CMT
  interface board. LOAD closes all open files and discards
  variable values; with ,R the files stay open and the loaded
  program runs immediately.
- `LOAD? "CASx:name"` — cassette only: compares the tape
  program against the in-memory program without loading; a
  mismatch is reported ("Bad"); its purpose is verifying a
  SAVE. Against a non-cassette device, LOAD? behaves exactly
  like LOAD (and the in-memory program is lost, as with LOAD).
- `SAVE "CASx:name"` writes the in-memory program in the tape
  framing of spec-1a-cmt.md. `MOTOR` controls the recorder
  motor.

## Load destination

### Genuine (reference facts)

- The loaded program lands in the interpreter's program
  area — the same area typed lines are stored into. Oracle
  measurement on the genuine interpreter (project note
  basic-rom-spec §9.3): the program area sits in segment
  0060h at the recorded start offset 10024 (as written in the
  note), invariant across boots in that measurement.
- The area follows the cold start's allocations: the
  interpreter's work area and the file buffers reserved by
  the "How many files (0-15)?" answer come first. How the
  start moves with the files count is **UNVERIFIED** (the
  oracle figure was recorded at one configuration).
- The cold start also publishes program/system area cells
  carrying the paragraph values 1000h, or 1600h under the
  resident-program bit ([boot-sequence.md](../../bios/boot-sequence.md);
  basic/STATUS.md). How those paragraph values compose with
  the 0060h-segment oracle view above is **UNVERIFIED**; the
  two records are kept side by side, not merged.

### This project's BASIC (the contract)

- Destination: the program area whose segment the cold start
  publishes in the [1410] cell (1000h, or 1600h under the
  resident-program layout), with the span published in
  [1580]; the interpreter's store is `g_prog_seg`
  (basic/src/core.c; basic/STATUS.md).
- A cassette LOAD delivers the framed tokenized image
  (spec-1a-cmt.md) into that area, replacing the stored
  program wholesale, in the same record layout the REPL's
  line insertion maintains. After a successful load, LIST
  shows the loaded program and RUN executes it — identically
  to the same bytes arriving by any other ingress.
- Capacity: an image larger than the published span is an
  error, not a truncation (this project's contract; genuine
  behaviour UNVERIFIED).

### Loader mechanics (this project's contract)

- **Staging.** The received image is staged outside the
  program area, in the free RAM segment at 4000h (no
  component of the minimal set uses it; its 64 KiB cover
  the published span, whose clamp bound is 0E000h bytes).
  The stored program is replaced, wholesale and in stored
  record layout, only after the complete image — through
  its 0000h end link — has been received and measured
  against the published span. On any failure (end of
  stream mid-file, receive error, oversize) the stored
  program is byte-identical to before the load.
- **Error report.** A failed load prints `?IO` (project
  choice; the genuine (86) wording is UNVERIFIED, above).
- **Empty name.** `LOAD "CAS1:"` with no name matches the
  first file on the stream (project choice; genuine
  behaviour UNVERIFIED, above).
- **Variables.** A successful LOAD discards variable
  values (the manual's rule); `,R` then runs the loaded
  program.
- **LOAD?** receives the same way but stages nothing: the
  incoming image is compared against the stored program
  byte for byte, length included. A mismatch prints `Bad`
  (the manual's documented report); a match prints
  nothing (the match-side output is UNVERIFIED).

## Consumption and error behaviour

- **Name search.** The loader scans the stream file by file;
  a file whose name block does not match is skipped and the
  search continues; the matching file's payload is
  consumed. (Evidence split in spec-1a-cmt.md.)
- **Truncation / end of stream.** End of stream before a
  matching file completes — including a payload cut short —
  is a load error. This project's contract: the stored
  program is left untouched until a complete image has been
  received; a failed load installs nothing. The genuine
  interpreter's post-failure program state, and its exact
  error wording on the (86) interpreter, are **UNVERIFIED**
  (a tape-read error message is documented for N88-BASIC in
  the PC-8801 user's guide).
- **Checksum.** The specimen framing carries no checksum
  (spec-1a-cmt.md), so a damaged stream is detected by
  truncation — missing terminator, end of stream — not by a
  checksum mismatch. If genuine SAVE output proves to carry
  checksums (UNVERIFIED), this section is revised through
  the gap loop before implementation.
- **LOAD?** consumes the stream the same way but writes
  nothing: it compares the received image against the stored
  program and reports the result (manual, above).

## Testability

- Bench: feed the specimen framing (the layout recorded in
  basic-rom-spec §9.3) at the cassette port stub; issue
  LOAD "CAS2:test" (the rate is a bench-side selection — the
  framing is rate-independent at the byte level); assert
  LIST/RUN equivalence with the same program typed at the
  REPL, and the destination cells above.
- The kanji case: a payload whose strings carry 2-byte codes
  loads and runs unchanged. The bytes never pass through the
  keyboard path — the motivating use of the item.

## UNVERIFIED

- Genuine: start-offset movement with the files count;
  post-failure program state; exact error wording on the
  (86) interpreter.
- Whether LOAD accepts an unnamed cassette stream
  (`LOAD "CAS1:"` with no name): the manual's descriptor
  grammar makes the name omittable for some devices;
  cassette behaviour is UNVERIFIED.
- The composition of the 1000h/1600h paragraph cells with
  the 0060h-segment oracle view (above).
