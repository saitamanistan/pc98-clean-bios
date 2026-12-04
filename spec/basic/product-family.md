# N88-BASIC product family

This page records the genealogy of the BASIC products and explains how each
member relates to the ROM BASIC that this specification tree describes. The
chart is project reference material; the manual itself does not print it, and
product-line details that the manual does not state are marked UNVERIFIED.

## Chart

```
N-BASIC(86)
DISK-BASIC(86)
N88-BASIC(86)
├── N88DISK-BASIC(86)
└── N88-日本語BASIC(86)
日本語MS-DOS
├── N88-日本語BASIC(86)(MS-DOS版)
└── N88-日本語BASIC(86)コンパイラ
日本語MS-WINDOWS
└── N88-日本語BASIC(WN)
日本語MS OS/2
└── N88-日本語BASIC(86)(MS OS/2版)
```

## Reading the chart

| Product | Role | Relevance to this tree |
| --- | --- | --- |
| `N-BASIC(86)` | PC-98 port of the N-BASIC interpreter carried by the PC-8001; supplied for the original PC-9801 only, as the separately sold ROM `PC-9807`; unsupported on other models | Out of scope: no source material |
| `DISK-BASIC(86)` | Disk-based BASIC of that earlier line | Historical; no sheet |
| `N88-BASIC(86)` | Standard ROM BASIC of the PC-98: an upward-compatible interpreter of the N88-BASIC carried by the PC-8801, ported to the 8086-class CPU | **This tree specifies this member; the current work builds it** |
| `N88DISK-BASIC(86)` | Disk version of the N88 language, for the same machines | Reference only: file and disk behaviour |
| `N88-日本語BASIC(86)` | The Japanese ROM-resident basic of the N88 line | Same generation, Japanese variant; not the target of the current work |
| `N88-日本語BASIC(86)(MS-DOS版)` | The N88 Japanese BASIC running under Japanese MS-DOS | The reference manual in hand documents this member |
| `N88-日本語BASIC(86)コンパイラ` | Compiler for the MS-DOS edition | Reference only: compiler-only differences |
| `N88-日本語BASIC(WN)` | N88 Japanese BASIC for Japanese MS-Windows | Out of scope |
| `N88-日本語BASIC(86)(MS OS/2版)` | N88 Japanese BASIC for Japanese MS OS/2 | Out of scope |

## Product notes

### N-BASIC(86)

- PC-98 version of the N-BASIC interpreter carried by the PC-8001.
- Offered for the original PC-9801 only, as a separately sold ROM
  (`PC-9807`).
- Not supported on models other than the original PC-9801.
- No documentation for this product is available to the project, so it is out
  of scope and no sheets are written for it.

### N88-BASIC(86)

- Standard ROM BASIC of the PC-98 series.
- Upward-compatible interpreter of the N88-BASIC carried by the PC-8801.
  The PC-88 used a Z80-class CPU and the PC-98 an 8086-class CPU, so the
  interpreter was ported to the 8086 — hence the `(86)` in the name.
- Shipped in ROM on most models from the original PC-9801 through the 9821
  series, except for some late 9821 models where it was omitted.
- From the PC-9801F onward the version number stays 2.0, but minor changes
  were made repeatedly across models; per-model deltas therefore belong in
  this tree as generation deltas rather than as a new version number.

## How the reference is used

- The manual documents the **MS-DOS edition**. Its statements and functions
  are used as evidence for the ROM BASIC only where the two share language
  behaviour.
- Disk file input/output, program `LOAD`/`SAVE` and the directory commands are
  **DISK-mode features** of the family (see `rom-vs-disk.md`); their sheets are
  reference material.
- Compiler-only rules (types fixed at compile time, commands unavailable to
  compiled programs) do not apply to the interpreter.
- ROM-mode availability of every entry is recorded per sheet; nothing is
  assumed from the MS-DOS edition alone.

## Tests

- No test derives a ROM requirement from an MS-DOS-only, compiler-only or
  other-platform member of the family.
- A program that uses only language statements runs on the ROM BASIC without a
  system disk.

## Unverified

- Which exact ROM revision corresponds to `N88-BASIC(86)` versus
  `N88-日本語BASIC(86)`, and what each revision changed.
- Product-line details of `DISK-BASIC(86)`.
- `N-BASIC(86)` is excluded for lack of source material rather than left
  unverified.
