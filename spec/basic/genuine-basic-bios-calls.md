# The genuine N88-BASIC(86) as a BIOS consumer

What BIOS surface the genuine N88-BASIC(86) ROM requires, measured
by a static census of the genuine BASIC bank (32 KiB), 2026-12-03.
Method and full tables: the project census note
(`genuine-basic-bios-calls.md`). This sheet records spec-level
facts only — which functions a real consumer calls, with what
frequency; no reference code is reproduced.

Method in brief: recursive-descent disassembly (16-bit) merged
over a resynchronising linear sweep; selectors resolved by
backward register tracking; sites the sweep alone found are
marked sweep-only. Static limits: sites found are not calls
executed, and dynamic selectors stay dynamic (no dynamic trace
exists).

## 1. The interrupt surface

The genuine BASIC's entire BIOS-vector surface (INT 10h–1Fh) is
15 sites, all recursive-descent confirmed:

| Vector | Sites | Selectors | Provision on the genuine BIOS |
|---|---|---|---|
| 18h | **0** | — | — |
| 19h | 2 | AH dynamic | RS-232C set AH=00h–06h (P) |
| 1Ah | 9 | AH=01h, 02h, 04h, 30h; AH dynamic ×5 | below |
| 1Bh | **0** | — | — |
| 1Ch | 2 | AH=00h, 01h | calendar read / write (P) |
| 1Eh | 1 | AH dynamic | data vector, not a service (§3) |
| 1Fh | 1 | AH dynamic | P for AH ∈ {90h, 91h, 93h, CEh}; CF=0 no-op contract otherwise |

**INT 18h and INT 1Bh are absent, byte-proven**: the `int 18h`
and `int 1Bh` encodings occur nowhere in the bank, and the bank
contains no immediate far calls and no IVT-mediated far calls
that could bypass the INT form.

INT 1Ah detail: AH=01h/02h/04h are the cassette group
(AH=00h–05h), defined error returns only (class E in
`../bios/bios-functions.md`); a caller receives the defined
error. AH=30h is print-string (P). The five dynamic-AH sites
cannot be assigned to a group statically.

INT 19h detail: both sites set AH at runtime; which members of
{00h–06h} execute is **UNVERIFIED**. In the current free BIOS
this set is a confirmed defect (absent, bare IRET — census
class (a)); it is the one live defect on the genuine BASIC's
surface. INT 1Ah AH=30h and INT 1Ch AH=00h/01h are implemented
in the free BIOS (census ok).

## 2. The INT C6h protocol is its disk path

The genuine BASIC's file and disk services do not use INT 1Bh.
They use the INT C6h resident protocol (DI-selected; the
BIOS-side half is the E800:0002 hand-back continuation in
`../bios/boot-sequence.md`):

- 55 INT C6h sites, **52 distinct DI selectors: 0000h–0034h,
  with 0010h not observed**.
- 42 sites form a stub run with a six-byte stride whose DI
  values resolve sequentially (firm for the first ~40 entries);
  13 are direct sites, including the hand-back selectors
  DI=002Dh and DI=002Eh (×2) already measured from the BIOS
  side.
- The genuine BASIC is both parties to this protocol: its
  handler is the registered target of the BIOS's hand-back
  calls, and it issues INT C6h itself through the surface
  above.

A further 71 sites sit on interpreter-internal vectors
(80h–C7h, AH dynamic), including INT B0h (4 sites, AH ∈
{03h, 04h, 05h}) and INT C1h (5 sites, AH=00h at 3). These are
the interpreter's own module dispatch, not BIOS surface; who
installs their handlers is documented only for B0h/B4h/C6h/C7h
(the registration tables) and is **UNVERIFIED** for the rest.

## 3. Work-area cells and direct hardware access

Displacement-only references into 0000:0400–06FF were tiered by
segment evidence (the effective segment of a DS-relative
reference is a runtime property — **UNVERIFIED** statically):

- **Firm (explicit ES override)**: reads of [0500h] (BIOS_FLAG0)
  and [0501h] (BIOS_FLAG1); reads and one write of **[05C0h],
  the DIP-switch result byte**; one write of [05FEh],
  unnamed in `../memory-map.md`.
- **Candidates (DS-relative, at named cells)**: [0500h],
  [0501h], [054Ch] (PRXCRT, read), [055Bh] (RS_S_FLAG,
  read/write — consistent with the INT 19h use).
- **Negative evidence**: no references to [0522h]–[0528h]
  (key-buffer cells), [052Ah], [053Ah], [053Ch] (CRT_MODE),
  [0556h], or [0584h]. Dense DS-relative clusters elsewhere in
  the range (notably around 06EAh) have no named BIOS cell and
  are read as the interpreter's own data.
- One IVT write: the interpreter writes IVT[1Eh] itself,
  consistent with INT 1Eh holding a data pointer (the FD
  parameter table pointer its POST installs, E800:000A).

Direct port I/O (recursive-descent confirmed): text GDC —
0060h in ×2, 0062h in ×3 / out ×1; system ports — 0031h in ×1,
0035h out ×1; port 0080h in ×2 / out ×2 (the io-map assigns
0080h to the SASI board; the interpreter's purpose there is
**UNVERIFIED**); DX-indirect in ×3 / out ×3. There are no
fixed-port references to the keyboard controller (41h/43h),
and the interpreter's key-input path is not statically
visible — the INT C6h surface and the DX-indirect sites are
the candidates (**UNVERIFIED**).

The screen path is direct: text-RAM writes plus the text-GDC
ports above, under the display state POST leaves (the
handover surface of `../bios/minimal-boot.md` §1).

## 4. Gap analysis against the minimal configuration

Against `../bios/minimal-boot.md`:

1. The genuine BASIC exercises **none** of the minimal INT 18h
   display/keyboard subsets. (The in-tree BASIC's single call,
   INT 18h AH=00h, is conversely one the genuine BASIC never
   makes; the two surfaces are disjoint.)
2. Cells the genuine BASIC reads that minimal POST must
   publish: [0500h] (already listed in minimal-boot §3),
   **[0501h] and [05C0h] (not listed there — recorded here as
   requirements on POST publication)**.
3. Services the genuine BASIC calls that are outside the
   minimal set: INT 1Ch AH=00h/01h, INT 1Ah AH=30h and the
   cassette defined-error surface, INT 19h RS-232C, and the
   INT 1Fh CF=0 no-op contract.
4. **The INT 1Bh / disk verdict**: the genuine BASIC contains
   no INT 1Bh calls; its disk path is INT C6h (§2). For this
   consumer, an FDD-less configuration (the original-model
   configuration kaz fixed for M0) loses nothing on the
   BIOS-interface axis — INT 1Bh provision in the minimal set
   serves IPL/DOS-class consumers, not the ROM BASIC.
   Whether the BIOS-side C6h file services complete without
   an FDD present is a property of the hand-back
   continuation, not of this bank: **UNVERIFIED**.
