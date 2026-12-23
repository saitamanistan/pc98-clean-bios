# Japanese input (DISK mode): clause conversion, dictionary, keys

Written 2026-12-23 at the owner instruction. This sheet
records what is known about the genuine DISK-BASIC Japanese
input (Issue #307). Sources, in descending order of weight:

- the owner's live measurement on the genuine
  N88-Nihongo BASIC(86) version 6.1 (PC-98DO system disk)
  under Neko Project 21/W, 2026-12-23;
- a secondary column summarising the NEC manuals
  (radioc, "N88-BASIC(86) Japanese input",
  https://radioc.web.fc2.com/column/pc98bas/n8886fep.htm),
  cited below as "the column"; the primary references it
  names are the N88-Nihongo BASIC(86) Ver.6.2 user manual
  and Japanese-input guide;
- the in-tree measured ROM-mode behaviour in
  [kanji-strings.md](kanji-strings.md).

## The feature

- Japanese input by clause (bunsetsu) conversion is a
  DISK-mode-only feature (see [rom-vs-disk.md](rom-vs-disk.md)).
  It is part of the disk-loaded resident system, not of the
  ROM bank.
- Two input methods exist (the column):
  - JIS hex-code input: the user keys JIS codes directly.
    No dictionary file is needed, and this method is also
    available in ROM mode.
  - Kana-kanji conversion: requires a dictionary file on
    disk and is not available in ROM mode.
- Prerequisites (the column): a kanji ROM in the machine
  and a 400-line high-resolution display.

## Conversion styles by version (the column)

| Style | Versions |
|---|---|
| Display-selection conversion | 2.0, 3.0 |
| Single-clause conversion | 3.0 and later |
| Multi-clause (renbunsetsu) conversion | 4.0 and later |
| Sequential conversion | 5.0 and later |
| AI kana-kanji conversion | 6.0 |

## Dictionary placement (the column)

- The dictionary is a file on disk, not part of the
  resident code. In version 3.0, placing KANJI.DIC on the
  system disk alone enables display-selection conversion.
- Media layouts seen in the field: (1) system disk carries
  DISK-BASIC and the dictionary together; (2) a separate
  dictionary disk in the second drive; (3) the dictionary
  split across two floppies, which must first be combined
  into a dictionary file on a fixed disk.
- From version 4.0, the input method and the dictionary
  drive are settings ("system disk attributes") stored in
  a fixed area of the system disk and read when DISK-BASIC
  starts; they are changed with the setup.n88 utility on
  the system disk.

## Residence

- The resident frame itself is measured (handover
  protocol): the disk IPL loads the resident program into
  segments 1000h-1600h; the interpreter reaches it through
  the registration tables and the INT C6h (DI-indexed) /
  INT C7h services the resident installs.
- Which of those services carry the input/conversion path,
  and how the line editor calls them, is UNVERIFIED; no
  trace of the conversion path exists yet.

## Key bindings (the column)

Key assignments differ between the traditional layout
(version 6.1 and earlier) and the standard layout
(version 6.2 and later, the default; 6.2 can switch back
to the traditional layout, and arbitrary assignments in
the manner of the MS-DOS NECAIKEY command are possible).

| Action | Traditional (<= 6.1) | Standard (6.2+) |
|---|---|---|
| Japanese input mode on/off | CTRL+XFER | CTRL+XFER |
| Convert to kanji | XFER | XFER or SPACE |
| Commit all characters | SPACE | RETURN |
| Next homophone candidate | XFER | XFER |
| Previous homophone candidate | UP | SHIFT+XFER |
| Move clause right | RETURN | DOWN or NFER |
| Move clause left | - | UP |
| Extend clause | CTRL+RIGHT | CTRL+RIGHT |
| Shorten clause | CTRL+LEFT | CTRL+LEFT |
| Cursor right / left | RIGHT / LEFT | RIGHT / LEFT |
| Reverse conversion | ESC | ESC |
| Clear the heading (midashi) | ESC | ESC |
| Delete character before cursor | DEL | BS |
| Delete character at cursor | - | DEL |
| Romaji input on/off | KANA or F10 | F10 |
| Key shift: hiragana | F3 | SHIFT+F6 |
| Key shift: katakana | F3 | SHIFT+F7 |
| Key shift: alphanumeric | F2 | SHIFT+F8 |
| Full/half width toggle | F6 | SHIFT+F9 |
| Direct/indirect input toggle | F1 or F10 | F10 |
| Code input mode | F10 | F10 |

Measured (owner, 2026-12-23, genuine version 6.1): at the
Ok prompt, CTRL+XFER enters kana mode (the emulator status
line shows the kana indicator) and kana input is active in
direct mode, matching the traditional column above.

## ROM mode

- On the bare ROM set, line input has no kana-kanji
  conversion: XFER does nothing and no XFER handler exists
  in the BASIC bank; keyboard input enters as raw JIS X
  0201 halfwidth katakana bytes without KI/KO bracketing
  (measured; see kanji-strings.md, "Kanji in DATA / READ
  and INPUT").

## In-tree status

- Not implemented. Tracked as Issue #307. The owner has a
  separate part-built FEP core (repository fep-core, C99:
  romaji-to-hiragana, two-clause lookahead, okurigana
  lookup, SKK dictionary on disk, host harness) whose
  design - engine in the resident, dictionary as a disk
  file - matches the genuine arrangement recorded here.

## UNVERIFIED

- The internal call path: which INT C6h services (or
  INT C7h) the editor uses for input/conversion, and
  their calling contracts.
- The dictionary file format (KANJI.DIC) and the layout
  of the system-disk attribute area.
- Whether the INPUT statement and the direct-mode editor
  share the same conversion path.
- The details of sequential and AI conversion behaviour.
