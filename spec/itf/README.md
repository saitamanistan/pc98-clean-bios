# ITF — specification

Status: not yet specified as its own sheet set.

The ITF occupies the top ROM bank (F8000h–FFFFFh). On the
9821 generation it runs first at reset and hands over to the
main BIOS; the measured hand-off behaviour is currently
specified as Part II-B of `../bios/boot-sequence.md`. When
the ITF implementation starts, its sheets will live here.
