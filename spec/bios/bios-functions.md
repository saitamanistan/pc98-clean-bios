# BIOS function list — what the genuine BIOS provides

The complete (INT, AH) inventory of the genuine PC-98 BIOS, organised
by vector, with the provision class of each entry. This is the
reference list the per-function spec sheets in this directory hang
off; where a sheet exists it is linked.

## Basis and classes

- Measured on the genuine BIOS ROM dump (physical E8000h–FFFFFh,
  96 KiB) of a PC-9821-class machine: the interrupt vectors were
  captured from RAM after POST and every dispatch structure was
  walked statically. Function naming follows the NP21W source map;
  where NP21W and the ROM disagree, the ROM governs.
- Provision classes:
  - **P** — provided: a substantive handler exists.
  - **E** — defined error/no-op return: the entry returns a defined
    code (or a guaranteed CF = 0 no-op) and performs no function.
  - **S** — stub: the table target or vector is a bare `RET`/`IRET`;
    no service exists.
- Per-generation differences are flagged inline where the sources
  establish them. The measured ROM is one generation; entries marked
  as stubs here can be real functions on another generation (two
  cases are noted below).

## INT 18h — keyboard, display, buzzer

The entry first tests work-area byte [0597h] bit 7 (see
../memory-map.md). With the bit set — the measured state of this
machine class — AH = 30h/31h are served by a banked extension
dispatcher, AH ≥ 40h routes to the graphics (LIO) module, and
AH ≤ 1Eh uses the main table below. With the bit clear, AH = 20h–3Fh
is entirely unserved.

Main table (AH < 20h):

| AH | Function | Class |
|---|---|---|
| 00h | Keyboard read (wait for key) | P |
| 01h | Key sense (non-destructive peek) | P |
| 02h | Shift-key sense | P |
| 03h | Keyboard initialize | P |
| 04h | Key-group state sense | P |
| 05h | Key dequeue (single key read) | P |
| 06h–09h | — (bare `RET` targets) | S |
| 0Ah | CRT mode set | P |
| 0Bh | CRT mode sense | P |
| 0Ch | Text display start | P |
| 0Dh | Text display stop | P |
| 0Eh | Text display area set (single partition) | P |
| 0Fh | Text display area set (multiple partitions) — [spec-18-0f.md](spec-18-0f.md) | P |
| 10h | Cursor type set | P |
| 11h | Cursor display start | P |
| 12h | Cursor display stop | P |
| 13h | Cursor position set | P |
| 14h | Font pattern read — [spec-18-14.md](spec-18-14.md) | P |
| 15h | Light-pen position read | P |
| 16h | Text VRAM initialize | P |
| 17h | Buzzer start — [spec-18-17.md](spec-18-17.md) | P |
| 18h | Buzzer stop — [spec-18-18.md](spec-18-18.md) | P |
| 19h | — (stub on this ROM; the reference map names a light-pen press-state init — a per-generation difference) | S |
| 1Ah | User-character (gaiji) definition — [spec-18-1a.md](spec-18-1a.md) | P |
| 1Bh | KCG access mode set — [spec-18-1b.md](spec-18-1b.md) | P |
| 1Ch–1Fh | — (bare `RET` targets) | S |

Extension regime (AH = 20h–3Fh):

| AH | Function | Class |
|---|---|---|
| 20h–2Fh | — (returns immediately) | S |
| 30h | CRT mode set (extension regime; 256-colour capability report on this machine class) | P |
| 31h | CRT status sense (extension regime) | P |
| 32h–3Fh | — (returns immediately) | S |

Graphics library interface (LIO), AH = 40h–4Fh — the drawing
library reached through a table in the graphics module (the
TDB BIOS 1992, ch. 4 "graphic BIOS, normal mode"). Provision
is measured (phase 3); per-function contracts are documented
by the TDB and cross-checked against the free implementation
where one exists, with the genuine ROM governing any
disagreement. Every function in the set returns with all
registers preserved (TDB); CF is not part of the documented
contract.

| AH | Function | Class |
|---|---|---|
| 40h | Graphics display start — [spec-18-40.md](spec-18-40.md) | P |
| 41h | Graphics display stop — [spec-18-41.md](spec-18-41.md) | P |
| 42h | Graphics display mode / area set — [spec-18-42.md](spec-18-42.md) | P |
| 43h | Palette register set — [spec-18-43.md](spec-18-43.md) | P |
| 44h | Border colour set — [spec-18-44.md](spec-18-44.md) | P |
| 45h | Dot write — [spec-18-45.md](spec-18-45.md) | P |
| 46h | Dot read — [spec-18-46.md](spec-18-46.md) | P |
| 47h | Line / rectangle draw — [spec-18-47.md](spec-18-47.md) | P (shares one parameterised routine with 48h) |
| 48h | Circle / arc draw — [spec-18-48.md](spec-18-48.md) | P |
| 49h | Graphic character draw — [spec-18-49.md](spec-18-49.md) | P |
| 4Ah | Drawing mode set (flash / flashless timing) — [spec-18-4a.md](spec-18-4a.md) | P |
| 4Bh | — (bare return) | S |
| 4Ch | — (bare return) | S |
| 4Dh | 256-colour (PEGC) mode control, 9821 generation — [spec-18-4d.md](spec-18-4d.md) | P |
| 4Eh | — (bare return) | S |
| 4Fh | — (bare return) | S |

AH = FFh indexes outside the table — out of contract, not a function.

Most of the set passes its parameters through a caller-owned
control block, the UCW (user control work area, ~80 bytes at
DS:BX; the BIOS's own work fields occupy its tail from offset
2Ah). Field layout (TDB ch. 4; per-function sheets cite the
fields they use):

| Offset | Field | Size | Offset | Field | Size |
|---|---|---|---|---|---|
| 00h | GBON_PTN | 1 | 16h | GBSX2 | 2 |
| 01h | GBBCC | 1 | 18h | GBSY2 | 2 |
| 02h | GBDOTM | 1 | 1Ah | GBMDOT | 2 |
| 03h | GBDSP | 1 | 1Ch | GBCIR | 2 |
| 04h | GBCPC | 4 | 1Eh | GBLNG2 | 2 |
| 08h | GBSX1 | 2 | 20h | GBLPTN / GBDOTI | 2 / 8 |
| 0Ah | GBSY1 | 2 | 28h | GBDTYP | 1 |
| 0Ch | GBLNG1 | 2 | 29h | GBFILL | 1 |
| 0Eh | GBWDPA | 2 | 2Ah– | BIOS work fields | — |
| 10h | GBRBUF1–3 | 6 | | | |

Not to be confused with this set: the graph LIO library of
TDB ch. 6 is a separate far-call interface — 17 drawing
commands (GINIT, GSCREEN, GVIEW, GCOLOR1/2, GCLS, GPSET,
GLINE, GCIRCLE, GPAINT1/2, GGET, GPUT1/2, GROLL, GPOINT2,
GCOPY) whose entry points sit in a table in ROM at F9900h
and are invoked through interrupt vectors A0h–AFh and CEh
once the caller has installed them. It is not covered by the
sheets above.

## INT 19h — RS-232C

Project subset: [int19-project.md](int19-project.md) specifies the current
BASIC COM1 transmit path. It remains distinct from the genuine contracts
below, which are UNVERIFIED.

Not a printer service (a caller-context guess in early census work,
corrected by the genuine dispatch). AH ≥ 07h returns at once with
AH = 0. AH = 02h–06h are gated on the channel-open state recorded
in the far pointer at [0556h]; a closed channel returns AH = 1.
AH = 00h/01h/06h share one AH-parameterised routine.

| AH | Function | Class |
|---|---|---|
| 00h | RS-232C function — [spec-19-00.md](spec-19-00.md) | P |
| 01h | RS-232C function — [spec-19-01.md](spec-19-01.md) | P |
| 02h | RS-232C function (channel-gated) — [spec-19-02.md](spec-19-02.md) | P |
| 03h | RS-232C function (channel-gated) — [spec-19-03.md](spec-19-03.md) | P |
| 04h | RS-232C receive data (channel-gated) — [spec-19-04.md](spec-19-04.md) | P |
| 05h | RS-232C function (channel-gated) — [spec-19-05.md](spec-19-05.md) | P |
| 06h | RS-232C function — [spec-19-06.md](spec-19-06.md) | P |
| 07h and above | — (immediate AH = 0 return) | E |

## INT 1Ah — cassette stubs, printer chain, low-nibble bank

Three groups at the entry:

1. **Cassette group, AH = 00h–05h** — defined error returns only
   (AH = 0 for AH ∈ {0, 1, 2, 3, 5}; AH = 2 for AH = 4). Class **E**
   for all six; no function exists behind them.
   Item sheet: the group is the subject of
   [spec-1a-cmt.md](spec-1a-cmt.md), which scopes an
   original-generation implementation (the class-E entries
   here describe the VX-era set, where the group has
   degenerated to defined errors) and the test-bench layering
   for the virtual cassette; the BASIC-side load path is
   [../basic/rom-vs-disk.md](../basic/rom-vs-disk.md).
2. **AH = 30h** — print string (outputs the CX bytes at ES:BX
   through the single-character path). Class **P**.
3. **Every other AH with bit 4 set** (10h–1Fh, B1h, F0h, 97h, …),
   except AH = B4h, chains into a banked module that dispatches on
   the **low nibble of AH only**, through a 16-entry table:

| Nibble | Class | Note |
|---|---|---|
| 0h | P | printer function |
| 1h | P | printer function |
| 2h | P | printer function |
| 3h | S | `xor AH,AH; ret` stub |
| 4h | S | stub (see the free-BIOS divergence note below) |
| 5h | P | printer function |
| 6h | P | printer function |
| 7h | P | device function, gated — [spec-1a-17.md](spec-1a-17.md), alias [spec-1a-97.md](spec-1a-97.md) |
| 8h | P | device function, gated |
| 9h | P | device function, gated — [spec-1a-19.md](spec-1a-19.md) |
| Ah | P | device function, gated — [spec-1a-1a.md](spec-1a-1a.md) |
| Bh | P | device function, gated |
| Ch | S | stub |
| Dh | P | device function, gated |
| Eh, Fh | **UNVERIFIED** | not covered by the measured dispatch walk |

The device functions at nibbles 7h–Dh are gated on device-present
flags in the work area ([0458h] bit 1, [05B3h] bit 7) and reduce to
an AH = 0 no-op return when the device is absent. Their exact
device semantics are **UNVERIFIED** (provision and gating are
measured; naming them would need a service manual for that device
set). Aliasing is by construction: AH = F0h is served by the
nibble-0 handler ([spec-1a-f0.md](spec-1a-f0.md)) and AH = F1h by
the nibble-1 handler ([spec-1a-f1.md](spec-1a-f1.md)), whatever the
caller intended.

- **AH = B4h** — delegated to a banked Plug-and-Play entry. Class **P**.
- **AH = B1h** — arrives at the bank's nibble-1 entry; whether that
  entry further distinguishes PCI-style calls is **UNVERIFIED**.
- AH values with bit 4 clear other than 00h–05h and 30h are not
  routed to any handler in the measured dispatch. Class **S**.

## INT 1Bh — fixed/floppy disk, via a class router

The genuine entry does not dispatch on AH. It takes the device
class from the **high nibble of AL**, translates it through the
registration table at 0000:04B0h (see ../memory-map.md), and far-jumps
to the registered class driver (segment from the table value,
entry offset 18h). An unregistered class takes a defined error
exit. The table is empty in the POST/BASIC state — registration
happens during boot-device setup — and under a running DOS the
vector itself is taken over by the DOS kernel, so the table's role
is a boot-window one.

For the floppy class, the command is the **low nibble of AH** (the
high bits of AH carry DMA/device flags):

| Nibble | Command | Class |
|---|---|---|
| 0h | SEEK | P |
| 1h | VERIFY — [spec-1b-01.md](spec-1b-01.md), [spec-1b-21.md](spec-1b-21.md), [spec-1b-31.md](spec-1b-31.md) | P |
| 2h | READ (diagnostic) — [spec-1b-52.md](spec-1b-52.md) | P |
| 3h | INITIALIZE | P |
| 4h | SENSE | P |
| 5h | WRITE | P |
| 6h | READ | P |
| 7h | RECALIBRATE | P |
| 8h | — | E (error return) |
| 9h | — | E |
| Ah | READ ID | P |
| Bh | — | E |
| Ch | — | E |
| Dh | FORMAT | P |
| Eh | MODE SET | P |
| Fh | — | E |

Command provision is per registered class driver; the table above
is the floppy class (NP21W map, whose two dispatch switches agree,
with no contradictory ROM evidence).

### Stack contract

The INT 1Bh router runs on the **caller's stack**, like the
reference firmware (whose handler works in a shallow
hand-written frame on the caller's stack; its internal stack
use beyond that is **UNVERIFIED**).  The FD/IDE/SASI class
entries switch `SS:SP` to the shared BIOS stack at
`0A1C0:0400h` (physical `A1C00h..A1FFFh`) when the caller is
not already on it, leaving only their entry frame on the
caller's stack; no BIOS stack lives in the IVT page.

Two measured caller geometries bind the design:

- the DOS IPL caller at SS:SP = 0000:028Ah, with its live
  parameter table at 0000:0200h-0208h
  ([spec-fd-ipl.md](spec-fd-ipl.md), "The IPL's stack"):
  the total footprint below the entry SP, CPU interrupt
  frame included, must stay above 0209h -- at most
  **129 bytes**;
- the POST hand-off geometry SS:SP = 0000:0400: the
  footprint must stay out of the D6h-DFh vector band
  (0358h-037Fh) -- at most **128 bytes**. FreeDOS's own
  service vector INT DCh lives in that band.

History (measured 2026-12-09): the first implementation of
this router switched its working frame to a BIOS-owned
stack at SS:SP = 0030:00FE -- physical 0300h-03FFh, inside
the IVT page -- and its FD chain descended to 0358h,
overwriting vectors D6h-DFh on every call. DOS 6 never
noticed; FreeDOS98 booted to a stable prompt on this ROM
with a dead keyboard, because the overwritten DCh is the
vector its keyboard path hooks. To prevent C handler frame
growth from overflowing shallow caller stacks (such as
`SS:SP = 0000:028Ah` during multi-sector IPL reads) while
keeping `0300h-03FFh` untouched, `fd_entry` switches
`SS:SP` to the shared BIOS stack at `0A1C0:0400h`
(`0xA1C00..0xA1FFF`, outside the IVT page; shared by FD,
IDE, SASI and INT 1Fh) when not already on it, leaving only
the 30-byte entry/far-call frame on the caller's stack.

This implementation's measured footprints (harness,
SS:SP = 0000:0400, bytes below the entry SP including the
6-byte CPU frame; re-measured 2026-12-10 on the re-landed
caller-stack tree -- the figures first recorded here were
measured on the archive-era tree and ran 2-18 bytes lower
on several paths):

| Path | Footprint |
|---|---|
| FD READ / WRITE / VERIFY | 122 |
| FD SEEK (seek-first form) | 122 |
| FD RECALIBRATE | 106 |
| FD FORMAT | 134 |
| FD INITIALIZE | 94 |
| IDE READ / WRITE (LBA) | 96 |
| IDE READ (CHS) | 102 |
| IDE INITIALIZE | 98 |
| FD SENSE | 142 |
| FD READ ID | 146 |

SENSE, READ ID and FORMAT exceed the 128-byte band figure;
that is recorded, not waived. None of these commands is
issued by the IPL or by POST -- the two shallow-stack
callers above -- they are DOS-level calls whose callers
keep ordinary stacks
away from the IVT page. Any future class path (banked
providers included) must hold the 129-byte IPL budget on
every path the IPL or POST can issue, and should hold it
everywhere. Case CORE-INT1B-CALLER-STACK pins the transfer
and IDE READ paths on both geometries: the IPL table and
the IVT outside the footprint band survive byte-identical,
and no write lands in 0300h-03FFh from a BIOS-owned stack.

## INT 1Ch — calendar and interval timer

| AH | Function | Class |
|---|---|---|
| 00h | Calendar read (6-byte BCD block stored at ES:BX) | P |
| 01h | Calendar write | P |
| 02h | Set interval timer, single-shot (callback ES:BX and count CX are stored to work-area cells — offsets 001Ch/001Eh and the timer-count cell, as recorded in the census — and the timer IRQ is unmasked) | P |
| 03h | Continue interval timer | P |
| 04h and above | — (immediate return) | S |

### Calendar mode contract (port 22h)

The calendar device has a mode register at port `22h`.
On the fork's system device it resets to `FFh`; bit 5
(`20h`) selects the uPD4993A extended format, in which
the latched serial stream is the 48-bit time block
shifted left four bits — a leading prefix nibble ahead
of the fields AH=00h documents. AH=00h reads the plain
48-bit (4990A) form, so POST clears bit 5 of the mode
register (preserving the rest of the reset value) as
its first act, before anything can read the clock; the
ITF phase never reads the clock.

The fork's bundled BIOS takes the opposite direction:
it writes `EFh` (bit 5 set), keeps the 4993 format —
which its source notes is the state the NEC PC-9821
POST leaves — and its INT 1Ch discards the four-bit
prefix. Both directions give callers the same six
bytes; which one this BIOS takes is kaz's choice
(2026-12-09): switch the device to the 4990A format
and keep the AH=00h read unprefixed.

Provenance: fork device source (`hw/misc/pc98-sys.c`:
`cal_mode` reset to `FFh`, `CAL_MODE_4993` = `20h`, the
latch-time shift) and the fork's bundled BIOS source
(`roms/pc98bios/bios.S`: the `EFh` write and its NEC
PC-9821 note); measured on the fork 2026-12-09 — with
the mode left at its reset value this BIOS's read
returned nibble-shifted fields (DOS `DATE` 2072-05-29,
`TIME` 73:23:20), correct under the bundled set. The
genuine NEC POST's own mode handling is recorded here
from the fork firmware's notes, not from a genuine-ROM
measurement of our own.

## INT 1Dh — no service

The vector is the bare-IRET stub. The genuine BIOS provides
nothing on INT 1Dh, for any AH. Class **S** throughout.

## INT 1Eh — not a service

The vector holds a data pointer, not code: in the measured ROM it
points at the floppy parameter table (E800:000Ah). There is no
callable function on this vector.

## INT 1Fh — extended memory and delegated functions

| AH | Function | Class |
|---|---|---|
| 90h | Extended-memory block move (descriptor table at ES:BX, offsets in SI/DI, word count in CX, result in CF) | P |
| 91h | Protected-mode preparation (tests a port bit; on the success path reloads descriptor-table registers and re-initialises the interrupt controllers) | P |
| 93h | Delegated to a banked module (semantics **UNVERIFIED**) | P |
| CEh | Delegated to a banked module (semantics **UNVERIFIED**) | P |
| all other values | Defined no-op: returns with CF forced to 0 (the "internal event hook" acknowledgement) — for AH = CDh see [spec-1f-cd.md](spec-1f-cd.md) | E |

NP21W differs in two details — it fails AH = CCh and plain-returns
AH = 91h; the ROM governs on both.

## Vectors with no service at all

INT 10h, 11h, 12h, 14h, 15h, 16h and 17h point at the stub
addresses (a bare `IRET` and an IRQ-dummy): the genuine BIOS
provides no service on them, for any AH. INT 13h's vector exists
but is an FDC result-phase drain with no AH dispatch — no callable
service.

## Relation to the free BIOS (fork)

Classification of every called (INT, AH) pair against this list
(197 confirmed pairs): 68 provided by both, **22 confirmed defects**
(genuine provides, callers exist, free BIOS lacks — led by
INT 18h AH = 1Bh, the INT 19h RS-232C set, the buzzer pair
AH = 17h/18h, AH = 0Fh, INT 1Bh VERIFY/diagnostic READ, and the
INT 1Ah bank rows above), 1 CF-contract-only divergence
(INT 1Fh AH = CDh), and 95 pairs neither BIOS provides
(caller-private use). Latent gaps — genuine provides, free BIOS
lacks, never called: INT 18h LIO AH = 44h, 45h, 46h, 47h, 48h, 49h;
INT 1Ah AH = 18h, 1Bh, 1Dh; INT 1Fh AH = 91h, 93h, CEh.

Free-BIOS-only functions (the fork provides what the genuine BIOS
does not — divergence risks, not defects): INT 18h AH = 06h
(keyboard buffer clear) and AH = 09h (make key data), whose genuine
targets are bare `RET`s; INT 1Ch AH = 05h (plus the uncalled
AH = 04h, 06h, 80h, 81h); INT 1Ah AH = 14h (genuine nibble 4 is a
stub); INT 1Fh AH = 9Ah — a full APM interface, deliberate in the
fork: on this ROM generation AH = 9Ah is a CF = 0 no-op, and the
APM service belongs to a later firmware generation.

The per-pair spec sheets and the pair index are in this directory
([INDEX.md](INDEX.md)).

## Sources

- BIOS-call census phase 3 (project note): the genuine inventory
  measured from the ROM dump, the dispatch walk, and the final
  classification of the 197 called pairs.
- NP21W source (`bios/bios18.c`, `bios19.c`, `bios1a.c`,
  `bios1b.c`, `bios1c.c`, `bios1f.c`, `lio/`): function naming and
  dispatch cross-check; the ROM governs on disagreement.
- NEC PC-9800 Technical Data Book HARDWARE 1993: no BIOS function
  tables (checked); used only for work-area naming via the census.

## Real-ROM runtime additions (2026-12-06)

- **`INT 1Ch AH=00h` (Calendar clock read)**: reads 48-bit BCD date/time from
  the uPD4990A RTC (command port `20h`, serial data bit 0 on port `33h`;
  `TIME READ 03h` → `REGISTER SHIFT 01h` → 48 bits LSB-first → `REGISTER HOLD
  00h`) and stores 6 bytes at `ES:BX` in `[year, (month<<4)|dow, day, hour,
  minute, second]` order.
- **`INT 18h AH=0Ah` (CRT mode set)**: uses 24 kHz 400-line character cell
  heights (16 rasters for 25-line mode, 20 rasters for 20-line mode via `AL`
  bit 1) so OS callers passing `AL=00h` retain full 400-line text layout.
- **`INT 09h` / `INT 18h` keyboard ring buffer**: non-ASCII make codes
  `36h–6Fh` (arrows `3Ah–3Dh`, function keys, ROLL/INS/DEL/HOME/HELP) are
  enqueued as `(AL=00h, AH=make)`.

## Divergence note (reverse audit, 2026-12-06)

The census summary above states that vectors with no service at all
(INT 10h, 11h, 12h, 14h, 15h, 16h, 17h) "point at the stub addresses
(a bare IRET)". In the implementation at main `d54ca4b`, POST
zero-clears the whole IVT and installs IRET stubs only for INT 1Ch,
1Dh and 1Fh, so the unserved vectors are left at 0000:0000 and a
call far-jumps to physical 0 instead of returning
(`src/bios/post.c:161-162, 179-181`). Recorded as a divergence
between this sheet and the code; neither side has been changed.
