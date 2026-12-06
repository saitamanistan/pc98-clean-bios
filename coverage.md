# Repository Coverage

Updated: 2026-12-06

This summary separates specification, implementation, executable tests, and reference verification. Detailed inventories remain in component ledgers; unknown contracts are not counted as covered behavior.

## Summary by component

| Component | Current evidence | Remaining work |
|---|---|---|
| BIOS | Per-function specs and case audit are indexed in `spec/bios/INDEX.md`. IDE POST, class queries, and 512-byte PIO sector READ/WRITE build; eight IDE cases cover geometry, boundary traversal, and I/O failures. | Close expected-red/deferred cases, settle unverified contracts, and add generation deltas and graphics tests. |
| ROM BASIC | 145 reserved words, 125 linked contract sheets, 175 case records. Executable fixtures mention 71 of 131 behavior-bearing entries; 60 have no fixture. | Fixture presence is not behavioral completeness. Decompose broad feature and edge-case gaps; see `spec/basic/coverage.md`. |
| Character font | Image format and build/coverage rules are specified in `spec/font/font.md`; target image is 288,768 bytes. | Complete generation/build evidence and glyph validation. |
| ITF | Boot hand-off is partly covered by BIOS boot-sequence specs. | Establish component specification and implementation. |
| Disk firmware | Shared INT 1Bh router and floppy class exist. IDE POST, query, and 512-byte LBA/CHS PIO READ/WRITE pass eight Unicorn cases. qemu-pc98 TCG executed project POST and INT 1Bh READ against a temporary raw payload clone of the supplied HDI; LBA 0 matched and the image hash was unchanged. | Checked-in `MB-IDE-READ` is registered, but its GAS probe needs a rerun with gcc-ia16 available. DOS has not reached a verified prompt; FORMAT listing, fixed-disk IPL, and genuine fixed-disk semantics remain open. |
| Expansion ROMs | Boot-device registration is specified at system level. | Specify PCI and add-in storage ROM behavior separately from integrated firmware modules. |
| Sound BIOS | Component scope is identified. | Specify interface and verification before implementation. |

## BASIC fixture audit

| Inventory kind | Total | Fixture mentions | No fixture found |
|---|---:|---:|---:|
| Statements | 71 | 33 | 38 |
| Functions | 53 | 31 | 22 |
| Operators | 7 | 7 | 0 |
| **Behavior-bearing entries** | **131** | **71** | **60** |

These are lexical fixture counts, not pass rates. BASIC test totals in older runs need refreshing before being treated as current.

## Refresh procedure

1. Run `python3 basic/tools/coverage_audit.py` and reconcile with `spec/basic/coverage.md`.
2. Run `make test`; record pass, fail, and skip by layer.
3. Reconcile `tests/cases.json` and `spec/bios/INDEX.md`.
4. Update this summary from those ledgers, keeping coverage dimensions separate.
