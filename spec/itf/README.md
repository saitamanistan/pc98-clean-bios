# ITF — specification

Status: specified in `spec-itf.md` (2026-12-09); first
implementation in `src/itf/`.

The ITF occupies the top ROM bank (F8000h–FFFFFh). On the
9821 generation it runs first at reset and hands over to the
main BIOS. The measured hand-off behaviour was first recorded
as Part II-B of `../bios/boot-sequence.md`; the full ITF
contract — entry, memory check, publication, drive probing,
boot menu, checksum — now lives in `spec-itf.md`, with the
provenance of each statement (NEC genuine / fork firmware /
NP21W model / fork device model / project) kept distinct.
