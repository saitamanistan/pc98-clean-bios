> **Carried over from branch `bios/int1a-1c`** by the 2026-12-06 reverse audit (branch `docs/spec-from-code-audit`), so that the audit additions below sit on the sheet they describe. The implementation this sheet specifies lives on that branch, not on main.

# Spec: the printer interface's IEEE STD 1284 block (ports 140h–14Eh)

The register block the INT 1Ah banked module's device
nibbles (7h–Dh, spec-1a-bank.md) serve: the
later-generation register block of the printer interface
whose legacy block sits at 40h–46h, fitted to the
IEEE-1284-equipped models (PC-9801BA2/BS2/BX2/NS/A,
PC-9821Ap2/As2/Bf/Bp/Bs/Be/Ts/Cs2/Ce2 and their
successors). This sheet is the device contract the test
harness's stub implements (tests/harness/bios_harness.py,
PP1284Stub) and that any future fork-side device work
builds against.

Evidence grades used below (rule 6 of AGENTS.md):

- **Measured** — measured on the genuine set by this
  project's handler probes (2026-12-05 the gate/return
  round, 2026-12-06 the present-state round with the
  harness stub attached), or on the project's own POST.
- **Ref-observed** — the register-level behaviour of a
  published reference (the NP2kai printif model, the
  FreeBSD/pc98 ppc driver, the Undocumented file), taken
  as what the interface does; not measured against the
  genuine set beyond what the probes exercised.
- **UNVERIFIED** — named as open.

## Register map

| Port | Access | Meaning | Grade |
|---|---|---|---|
| 140h | R/W | data: writes latch the byte driven to the data lines; reads return the last written byte, or — with the control port's direction bit set — bytes received from the printer | Ref-observed (printif model); the BIOS's own writes/reads in the adapter test are Measured |
| 141h | R | status (bit layout below) | bit semantics Ref-observed (printif); the BIOS's readout behaviour is Measured |
| 142h | R/W | control latch (bit layout below) | Ref-observed; the BIOS's write values are Measured |
| 143h–148h, 14Ah | — | no register in the printif model: reads FFh, writes dropped. On EPP-capable hardware this window carries the EPP address/data ports | Ref-observed (model); hardware EPP use UNVERIFIED here |
| 149h | R/W | mode register: bit 4 = 1 selects the bidirectional/extended mode, 0 the simple Centronics mode; the presence test flips bit 4 both ways (§ Presence test). Reset value 00h in the model | Measured (the BIOS's writes and the mode bookkeeping); the flip behaviour is the published test |
| 14Bh | R/W | a plain latch in the printif model (reset FFh) | Ref-observed (model only) |
| 14Ch | R | reads FFh in the printif model (the ECP FIFO data port on hardware that has it) | Ref-observed (model); hardware semantics UNVERIFIED |
| 14Dh | R/W | a plain latch in the printif model (reset 00h) | Ref-observed (model only) |
| 14Eh | R/W | ECR (extended control register): the model stores bits 7:2 and preserves bits 1:0 (reset 01h). The genuine BIOS writes exactly two values: 00h (the adapter test and nibble 7's set) and 20h (nibble B's set) | the BIOS's writes Measured; the register's mode semantics Ref-observed |

## Status port (141h) bits

The printif model's composition; the names are the
standard parallel port's.

| Bit | Name | Meaning in the model |
|---|---|---|
| 7 | nBUSY | 1 = the printer is not busy |
| 6 | nACK | 1 = the ACK line is idle; a strobe falling edge on the control port clears it (the byte was accepted) and a status read restores it to 1 after returning |
| 5 | PE | 1 = paper end |
| 4 | SELECT | follows the printer's select state while the control port's SELECTIN bit is set |
| 3 | nERROR | 1 = no error |
| 2 | — | reads 0 in the model |
| 1 | +5V | the printer's +5V line; the bit the BIOS's conversion-adapter test watches (§ The adapter test, spec-1a-bank.md) |
| 0 | — | reads 0 in the model |

The +5V bit is never set by the printif model; on
hardware it is the attached printer's power line. The
genuine BIOS's status transform (spec-1a-bank.md) is
defined over the whole byte, bits 0–2 included, and was
verified at all 256 values.

## Control port (142h) bits

| Bit | Name | Meaning in the model |
|---|---|---|
| 0 | STROBE | a rising edge hands the data byte to the printer and clears nACK |
| 1 | AUTOFD | — |
| 2 | nINIT | the BIOS writes 04h (INIT released) throughout the measured sequences; the INIT pulse in the mode sets is the 04h → 00h → 04h excursion |
| 3 | SELECTIN | gates the status port's SELECT bit in the model |
| 4 | ACKINT | ACK interrupt enable |
| 5 | DIRECTION | 1 = the data port is an input (bidirectional receive) |

## Presence test

The canonical probe for the block (FreeBSD/pc98 ppc.c,
"IEEE STD 1284 Function Check and Enable"): read the
mode register, write it with bit 4 set and read back
(bit 4 must read 1), write it with bit 4 clear and read
back (bit 4 must read 0), restore the original value.
An absent block is an open bus — reads return FFh and
writes are dropped — so the second half of the test
fails, which is what makes the test discriminate.

This project's POST performs exactly this test and, on
success, publishes [0458h] bit 1 and [05B3h] bit 7 (the
INT 1Ah gate flags; ../memory-map.md). That the genuine
POST probes this way is an **inference** from the
published test and the flags' published meanings: the
genuine POST's own run is not observable in the current
rig (the from-reset Unicorn route stalls in the ITF
protected-mode self-test), so the publication contract
is measured on this project's POST only, and the
genuine-side observation stays open (a 9821-class NP2kai
run with the two cells watched would settle it).

## Mode semantics

- **Simple Centronics mode** (149h bit 4 = 0): the block
  behaves as the plain output printer port. INT 1Ah
  nibble Ah selects it (149h ← 00h) and runs the legacy
  initialize.
- **Full Centronics mode** (149h bit 4 = 1): the
  extended mode. Nibble 7h selects it and pulses INIT;
  nibble 8h acquires the status in this mode (switching
  temporarily when the current mode is simple). The
  BIOS records the current mode in [0458h] bit 2 — set
  by nibbles 7h/Bh, cleared by nibble Ah, read by
  nibbles 8h/9h (all Measured, spec-1a-bank.md).
- **I/O (bidirectional) mode**: nibble Bh arms it — the
  mode register stays at bit 4 = 1, the ECR takes 20h,
  and [05B3h] bit 5 records the I/O state. The data
  port's direction is the control port's bit 5. On the
  measured ROM, however, the data-input function
  (nibble Dh) answers the AH = 06h mode error in every
  state, I/O mode armed included: this ROM provides no
  input handshake, and the nibble/byte input protocol
  stays **UNVERIFIED** (the published file itself
  records the input details as unknown).

## The harness stub

PP1284Stub (tests/harness/bios_harness.py) models the
block at register level, following the printif model:
the data latch and its bidirectional read path (an rx
queue the case fills), the composed status port with
the ACK restore-on-read behaviour, the control latch
with the strobe hand-off (printed bytes accumulate in
tx), the mode latch, the 14Bh/14Dh latches and the ECR
masking above. Two fixtures serve the BIOS measurements:
`raw_status` forces the status byte (bit sweeps), and
`status_script` queues per-read status values (the
adapter test's two-read signature). `present=False` is
the open bus: reads FFh, writes dropped, and the
presence test fails, as on hardware without the block.
The stub is a measurement fixture for the BIOS, not a
printer emulation: no timing, no interrupt delivery,
and the EPP/ECP transfer modes are not modelled.

## Sources

- Kodaka & Kono, "Undocumented 9801/9821 Vol.1
  (BIOS / Interrupts)", (C)1994–1997 — the INT 1Ah
  printer BIOS file (the nibble names and the flag
  meanings) and the I/O port maps (the 140h block).
- FreeBSD-5.3 sys/pc98/pc98/ppc.c (2004-06-07):
  PC98_IEEE_1284_PORT 0x140 ("the default IEEE-1284
  port of NEC PC-98x1") and the 149h bit-4 flip
  presence test.
- NP2kai io/printif.c (reference emulator source on
  this machine): the register model the stub follows
  (data/status/control at 140h/141h/142h, mode at 149h
  with the same bit-4 rule, 14Bh–14Eh).
- "Parallel port memo No.2" (2010-06-26, diarywind):
  PC-9821 bidirectional registers 140h–142h, 149h,
  14Bh–14Eh; 149h ← 10h = bidirectional, 00h = simple
  Centronics.
- Project measurements, 2026-12-05 / 2026-12-06:
  spec-1a-bank.md (the BIOS-side contracts over this
  block) and the POST publication case CORE-POST-1284.

## Code-derived records (reverse audit, 2026-12-06)

Recorded from the harness stub on branch `bios/int1a-1c`
(`tests/harness/bios_harness.py`); they describe the stub, which
mirrors the code under test.

- **Read counter.** The stub keeps a `status_reads` counter,
  incremented on every 141h read including scripted/raw reads
  (`bios_harness.py:492, 501-502`), and test cases assert on it
  (`bios_harness.py:3545, 3594`). The harness-stub section above
  names only the `raw_status` and `status_script` fixtures.
- **Data-port fallback.** With the control port's direction bit
  set but the receive queue empty, a data-port read returns the
  data latch (`bios_harness.py:497-500`). The register section
  above states reads return the last written byte, or — with the
  direction bit set — bytes received from the printer; the
  empty-queue case was undefined there. Whether this matches real
  1284 hardware is UNVERIFIED.
