# Kanji strings: representation, the K-functions, byte operations

Written 2026-12-05 at the owner instruction. This sheet is
the consolidated contract for kanji at the language level:
what a kanji string is, the dedicated K-functions, and how
the ordinary string operations treat double-byte text. The
per-function contracts live in functions/ (each sheet is
the authority for its function); display is
[kanji-display.md](kanji-display.md).

## Representation

- A string value is a byte sequence. In Japanese character
  mode, a run of double-byte characters inside a string is
  bracketed by the KI code (ESC K, 1Bh 4Bh) before the run
  and the KO code (ESC H, 1Bh 48h) after it. The bytes
  between KI and KO are JIS X 0208 codes: two 7-bit bytes
  per character, each in 21h–7Eh (the first byte is the
  JIS row, ku; the second the JIS cell, ten). The
  bracketing is part of the string value: it is stored in
  string literals and DATA items, and counted by the
  byte-level operations below.
- Correction (2026-12-05): an earlier draft of this sheet
  named the bracketed form Shift_JIS. The genuine-vs-in-
  tree comparison (~/qemu-pc98-notes/kanji-compare/
  COMPARISON.md) settles it as JIS: on the genuine ROM,
  ESC K + JIS renders kanji while ESC K + Shift_JIS
  prints blanks, and a genuine tokenized specimen's ESC K
  spans contain only 21h–7Eh bytes and decode as JIS.
  The kanji case fixtures (basic/tests/cases/kanji.toml)
  were converted to the JIS form; their expectations are
  unchanged (the forms are both two bytes per character,
  and the text-RAM code words derive from the JIS code).
- Evidence: the K-function contracts presuppose the
  bracketing throughout (functions/klen.md counts KI/KO
  codes as a character class; functions/knj-string.md
  requires the result to be surrounded by KI/KO codes for
  use as Japanese text; functions/jis-string.md returns
  the KI code for a Japanese character). In-tree, the
  bench tokenizer treats an ESC K … ESC H span as raw
  string content — a quote byte inside the span is
  content, not the string end (basic/tools/tokenize.py),
  which matches the genuine tokenized form established
  from program specimens.
- A double-byte character is two bytes and is never
  meaningful split; the byte operations below can split
  one anyway (that is precisely why the K-functions
  exist).

## The K-functions

All contracts are MANUAL (NEC Reference Manual) with ROM
measurement pending, per their sheets. Several entries are
marked DISK mode in the manual; whether the ROM provides
them is UNVERIFIED per function and is part of each
case's deferred reason.

| Function | Token | Sheet | Manual mode | Contract in one line |
|---|---|---|---|---|
| KLEN | 48h | functions/klen.md | DISK | character counts by class (total / 1-byte / 2-byte / fullwidth / halfwidth / KI-KO) |
| KMID$ | 49h | functions/kmid-string.md | Japanese mode | substring by character position; a kanji counts as one |
| KTYPE | 47h | functions/ktype.md | Japanese mode | class (0/1/2) of the character at a byte position |
| KINSTR | 4Bh | functions/kinstr.md | Japanese mode | character position of a substring, or 0 |
| KEXT$ | (see note) | functions/kext-string.md | — | extract only the characters of one class |
| KNJ$ | 46h | functions/knj-string.md | DISK | four hex digits -> one double-byte character |
| JIS$ | 45h | functions/jis-string.md | DISK | first two bytes -> four-digit hex code string |
| AKCNV$ | 4Ch | functions/akcnv-string.md | Japanese mode | 1-byte characters -> their fullwidth forms |
| KACNV$ | 4Dh | functions/kacnv-string.md | DISK | fullwidth characters -> their 1-byte forms |

Note on KEXT$: the token table carries the spelling
KNEXT$ (token 4Ah, basic/tools/tokens.py), while the
manual documents KEXT$; functions/knext-string.md records
that the two spellings are not established as aliases.
KEXT$ behaviour is specified from the manual under its
own sheet; which spelling the ROM accepts is UNVERIFIED.
In-tree decision (2026-12-05): the bench tokenizer
accepts KEXT$ as an alias of token 4Ah.

In-tree status: KLEN, KMID$, KTYPE, KEXT$ and KINSTR are
implemented (2026-12-05: thin wrappers in
basic/src/core.c, the character scanner in the extension
bank at F000:7700, basic/src/gfx_ext.c) under the
character model the K-function block there documents.
Relocated 2026-12-11: the scanner now lives in the
bank-2 extension module (basic/src/kanji_ext.c), paged
in through the bank pager by the same F000:7700 gate,
which stays resident in basic/src/gfx_ext.c;
their cases are active. KNJ$, JIS$ and KACNV$ are not
implemented — the manual marks them DISK mode, and the
decision is recorded in their sheets rather than guessed.
AKCNV$ is Japanese-mode but unimplemented: no case pins
it and its mapping table is not guessed (recorded in
functions/akcnv-string.md). Calls to the unimplemented
four still fall through to the generic ?SN error.

## Ordinary operations on kanji strings

- LEN: the byte length, counting spaces and control
  codes — KI and KO count as two bytes each, a kanji
  character as two bytes (MANUAL, functions/len.md).
  KLEN is the character-count counterpart.
- LEFT$ / MID$ / RIGHT$: byte-oriented. Their sheets
  speak of "characters", but the MID$ entry warns
  explicitly that with mixed one-byte/two-byte strings
  the caller must account for KI/KO codes and character
  boundaries, and that crossing a boundary gives
  unexpected results (MANUAL, functions/mid-string.md).
  Specified behaviour: these functions cut at byte
  positions; they may split a double-byte character or
  a KI/KO bracket, and the result is then a malformed
  Japanese string by construction. KMID$ is the
  character-safe form.
- INSTR: the byte-form counterpart of KINSTR. Its
  behaviour on double-byte text (byte positions, and
  whether a match can start on the second byte of a
  character) is UNVERIFIED; KINSTR is the specified
  character form.
- Comparison (=, <, > …): strings compare character by
  character from the start, using the character codes;
  a shorter string that ends during the comparison is
  smaller (MANUAL, expressions.md §10.5). For kanji
  strings the codes are the byte values, so the KI byte
  (1Bh) sorts before every printable character; whether
  the genuine comparison treats a double-byte character
  as one code unit is UNVERIFIED (the manual text does
  not distinguish the two readings).
- Concatenation (+): joins the byte sequences as they
  are; joining two separately bracketed runs produces a
  value with an interior KO…KI pair. Whether the
  genuine interpreter normalises that pair away is
  UNVERIFIED. (In-tree, string concatenation itself is
  not yet implemented — expressions.md.)

## Kanji in DATA / READ and INPUT

- DATA/READ: a string DATA item is stored as written
  (the tokenizer keeps DATA tails raw), so a kanji item
  carries its KI/KO bracketing into the stored program
  and READ assigns the byte sequence unchanged. The
  assignment side is the ordinary string assignment; no
  kanji-specific conversion is specified. In-tree:
  string READ from DATA was not functional (found
  2026-12-05 during the examples work — string items
  read back empty); the general string-DATA gap was
  closed 2026-12-05 (statements/data.md, read.md), and
  kanji_data_read_bytes is active.
- INPUT: the genuine string INPUT grammar (quotes,
  comma handling, ?Redo from start) is measured on the
  genuine ROM (2026-12-05 and 2026-12-08): unquoted string
  INPUT strips leading and trailing ASCII spaces, quoted
  string INPUT preserves commas and interior spaces, and
  empty input returns `""`. On the bare ROM set, line input
  has no kana-kanji conversion (`XFER` does nothing and no
  `XFER` handler exists in the BASIC bank); Japanese input
  from the keyboard enters as raw 1-byte JIS X 0201
  halfwidth katakana bytes without `ESC K` / `ESC H`
  bracketing (for example `ﾆｯﾎﾟﾝ` stores 5 bytes:
  `C6 AF CE DF DD`, `LEN` = 5). Bracketed JIS X 0208
  kanji strings (`1Bh 4Bh ... 1Bh 48h`) enter string
  variables only via program text (string literals) or
  `DATA` / `READ`. In-tree: single-scalar string `INPUT`
  with 8-bit raw byte storage is active, and
  `kanji_input_stores_raw_kana` pins it. The DISK-mode
  conversion input is specified in
  [japanese-input.md](japanese-input.md).

## UNVERIFIED

- ROM availability of each K-function (the manual marks
  KLEN, KNJ$, JIS$ and KACNV$ as DISK mode). Settles
  with: the differential rig — one small program per
  function run on the genuine ROM leg (its corpus route
  types listings and captures output; a ?SN-class error
  vs a value settles availability).
- KMID$ result bracketing: whether an extracted kanji
  substring carries its own KI/KO pair or is returned
  bare (decides LEN of the result: bracketed is 2 bytes
  more per bracket pair). Settles with the rig:
  PRINT LEN(KMID$(A$,2,1)) on a bracketed two-kanji
  string.
- Whether KINSTR counts the KI/KO codes as character
  positions when locating a substring. Settles with the
  rig: KINSTR of the second kanji in a bracketed
  two-kanji string (3 if KI occupies a position, 2 if
  not).
- KEXT$ result bracketing, as KMID$.
- The KNEXT$/KEXT$ spelling question
  (functions/knext-string.md).
- KTYPE of a position that holds a KI/KO byte, and of
  the second byte of a double-byte character.
- String comparison unit (above) and concatenation
  normalisation (above).

## Tests

Deferred BASIC cases in basic/tests/cases/kanji.toml,
one per contract that a manual clause pins today
(kanji_klen_counts, kanji_len_counts_bytes,
kanji_kmid_past_end, kanji_kext_single_byte_class,
kanji_kinstr_absent, kanji_left_byte_cut,
kanji_data_read_bytes) and one per blocked path
(kanji_input_stores_raw_kana, kanji_print_text_screen,
kanji_print_graphics_screen). Six cases are active and
pass today (`kanji_len_counts_bytes`, `kanji_left_byte_cut`,
`kanji_data_read_bytes`, `kanji_input_stores_raw_kana`,
`kanji_print_text_screen`, `kanji_print_graphics_screen`).
The remaining K-function cases are deferred until the
K-functions are implemented and measured. No case asserts
a genuine glyph bitmap.
