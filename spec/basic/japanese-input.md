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

- Implemented as work in progress on branch
  feat/issue-307-fep-integration (WIP commit 89ab4d4,
  2026-12-24), following the genuine arrangement recorded
  above: the conversion engine is the owner's fep-core
  (16-bit JIS port), vendored under disk-basic/fep/ and
  loaded by the DISK-BASIC resident at start-up; the
  dictionary is a disk file (FEPDIC.FEP, generated at
  build time from SKK-JISYO.M by the vendored tool:
  421 blocks, largest block 608 bytes; first-byte index
  resident in the engine block, block index on disk,
  one block cache).
- Placement: the resident loader streams the engine
  image (FEPENG.BIN, the full 24 KiB segment-1000h
  window image, engine packed into the holes left by
  the resident modules) to segment 1000h, and the engine
  block (FEPBLK.BIN, 5,368 bytes) to a reserved block
  at the top of RAM. In DISK mode the interpreter
  lowers its published top (0060:1402h) by 1C0h
  paragraphs (7,168 bytes; 9000h -> 8E40h on a 640 KB
  machine) and publishes the block segment at
  0060:1430h and a presence flag at 0060:1432h.
  DISK-mode Bytes free drops by exactly 7,168 against
  the pre-FEP DISK-BASIC (495,600 -> 488,432,
  measured); the reservation is published whether or
  not the FEP files are on the disk, and ROM mode is
  unchanged.
- Reservation sizing: the block reservation must cover
  the loader's stream length, not the block image
  size. The resident loader stages each 4 KiB cluster
  and copies the final cluster at sector granularity
  (sectors_used x 1024 bytes, from the FAT EOF
  marker), so a 5,368-byte block streams as 6,144
  bytes. The first growth attempt (5,632 bytes) was
  smaller than the stream: the copy wrote 512 bytes
  past 9000h into the ROM bank's RAM copy and the
  boot reset-looped. 7,168 bytes leaves one full
  sector of headroom over the 6,144-byte stream;
  fep_layout.py now computes the stream length and
  fails the build if it exceeds the reservation cap
  (disk-basic/Makefile FEP_BLK_CAP, cross-referenced
  with the lowering in kanji_ext.c service 9).
- Layout: with the dictionary adapter's DS/SS hazard
  fix (fep_dict_dos.c, committed in 89ab4d4) the
  engine pieces totalled 14,294 bytes against 14,351
  bytes of window holes and did not tile. The grammar
  auxiliary and kana word tables (262 bytes of pure
  lookup data) moved into the reserved block under
  the existing FEP_TABLES_FAR pattern (block header
  +20h..+26h, published to the engine at gate init
  like the romaji table), which drops the packed
  core to 14,213 bytes and packs feasibly (hole
  remainders 32/3/44/59 bytes). The engine itself
  was not shrunk and the window holes were not
  redesigned.
- Editor: the shared line-input path (edit_read_line)
  offers keys to the resident FEP gate; after a
  consumed key it polls the gate with key 0 to collect
  the staged committed bytes (the gate serves staged
  bytes before it looks at a key it is handed, so
  waiting for physical keys would lose them). The
  main BASIC image ends at ROM_END 65,527 of 65,536
  (9 bytes free) with the reservation publication,
  the C4 fix and this drain in place. The resident
  renders the preedit and the conversion state on
  the guide line.
  Implemented keys (traditional layout): CTRL+XFER
  toggles Japanese mode; romaji input produces the kana
  preedit; XFER converts and cycles to the next
  candidate; UP returns to the previous candidate;
  SPACE commits all, as KI/KO-bracketed JIS X 0208
  bytes in the line. The disk-basic harness test covers
  this sequence (boot/presence cells, preedit guide
  line, conversion guide line, candidate cycling,
  commit bytes via LEN/ASC probes, toggle-off restoring
  raw input) plus a no-FEP regression boot (files
  absent: reservation still published, presence flag
  clear, input raw).
- Not implemented: candidate paging and number
  selection, F6-F10 character-type conversion,
  clause-length keys (CTRL+RIGHT/LEFT), reverse
  conversion. The INPUT statement shares the hooked
  line-input path but is not separately verified.
- Defects found in the committed WIP state
  (89ab4d4) and fixed in this working tree
  (2026-12-24): (1) The tree did not rebuild from
  clean: the dictionary adapter's DS/SS hazard fix
  grew the engine past the layout tool's packing
  feasibility. Resolved by the reservation growth
  and grammar-table relocation above; a clean rebuild
  now regenerates FEPENG.BIN/FEPBLK.BIN and the
  harness conversion check passes. (2) test_c4.py
  test_token_extraction returned DX=40BBh instead of
  00BBh for the FF BBh token: the FF branch of
  c4_token preserved the caller's ambient DH (DX is
  modify-only scratch in the basic_disk_c6 contract,
  and the reserve call inserted on this branch
  changed the ambient value). The FF branch now
  writes the full DX, matching the DDh branch.
  (3) Three latent far-pointer / protocol defects on
  the commit path, unreachable until conversion
  worked: commit_conversion took its result pointer
  as a near pointer and truncated the gate's far
  stack pointer (the commit was silently lost);
  emit_units read the committed units through a near
  pointer while they live on the caller's stack in
  another segment (the staged bytes were zeros); the
  editor hook waited for a physical key after a
  commit while the gate serves staged bytes first
  (the physical key was dropped). All three are
  fixed. The bios/basic DISK cold cases' Bytes-free
  and published-top expectations, written before the
  reservation existed and failing by exactly the
  reservation size since 89ab4d4, were updated to
  the new geometry. Full verification after the
  fixes: top-level make test, the bios/basic suite
  (495 cases) and the disk-basic suite (including
  the full FEP sequence and the no-FEP regression)
  all pass from a clean rebuild.

## UNVERIFIED

- The internal call path: which INT C6h services (or
  INT C7h) the editor uses for input/conversion, and
  their calling contracts.
- The dictionary file format (KANJI.DIC) and the layout
  of the system-disk attribute area.
- Whether the INPUT statement and the direct-mode editor
  share the same conversion path.
- The details of sequential and AI conversion behaviour.
