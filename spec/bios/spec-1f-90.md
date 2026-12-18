# Spec: INT 1Fh AH=90h — extended-memory block move

Companion to spec-1f-cd.md, which covers the dispatch contract
for every other AH value. INT 1Fh is the internal-event-hook
vector; AH=90h is its one data-moving function, and it is
load-bearing for DOS memory drivers: HIMEM.SYS and EMM386.EXE
build their protected-mode tables (page directory, page
tables, GDT, IDT) by asking the BIOS to copy them into
extended memory with this call, and switch CR3/paging on
immediately afterwards. A no-op or missing AH=90h leaves the
destination pages zeroed and the CPU triple-faults at the
paging switch (measured on the fork with this project's ROM
set, 2026-12-09: first #PF fetching the relocated EMM386 code
at physical 6453h with CR3=120000h over an all-zero
120000h-140000h block; the same block is populated under the
reference firmware, whose boot also shows a BIOS-side copy
into 120000h from ROM code during EMM386 initialisation).

## Inputs

- AH = 90h.
- ES:BX -> descriptor table. The source descriptor is at
  ES:BX+10h, the destination descriptor at ES:BX+18h
  (286-style descriptors: limit word at +0, base bits 0-15 at
  +2, base bits 16-23 at +4, access byte at +5).
- SI = source offset within the source descriptor.
- DI = destination offset within the destination descriptor.
- CX = byte count; CX = 0 means 65536.

## Behaviour

- Validation first: if SI exceeds the source limit, or DI
  exceeds the destination limit, the call fails before any
  byte moves and before A20 is touched (CF=1, see below).
- The copy honours both descriptors' limits: it proceeds in
  chunks bounded by the bytes remaining to each limit. A
  chunk end exactly on a 64 KiB descriptor (limit FFFFh)
  wraps the offset to 0 and the copy continues; if the full
  count cannot be completed within a smaller limit, the call
  stops after the in-limit prefix and reports failure.
- Offsets advance modulo 64 KiB (16-bit SI/DI semantics).
- A20: the gate is released (port F6h = 02h) for the copy
  and is MASKED again (port F6h = 03h) on every exit that
  released it, success or failure. "The move leaves A20
  masked" is part of the contract: callers do not re-enable
  A20 around this call.

## Outputs / return convention

- CF = 0 on success (the whole count moved).
- CF = 1 on failure (offset validation failed: nothing
  moved, A20 untouched; or a limit stopped the copy early:
  the in-limit prefix was moved, A20 masked).
- All registers preserved, including AX and the segment
  registers; only the stacked FLAGS carry bit changes.

## Work-area side effects

- None.

## Evidence / provenance

- The fork's bundled-BIOS source (roms/pc98bios/bios.S,
  int1f:) documents the NEC contract this sheet records,
  including the descriptor layout, the validation rule, the
  A20 in/out states, and the note that Windows 95 uses this
  service to prepare the page directory it loads into CR3.
- NP21W's simulated-BIOS model (bios/bios1f.c) implements
  the same contract: descriptors read at ES:BX+10h, the
  (limit+1) - offset chunking, 16-bit offset wrap, error
  when a chunk computes to zero before the count completes,
  A20 enabled for the copy and disabled on exit.
- This project's genuine census (spec-1f-cd.md) lists AH=90h
  among the four provided INT 1Fh functions (90h, 91h, 93h,
  CEh) and the CF contract for the rest.
- Caller measurement (2026-12-09, fork): HIMEM.SYS issues
  INT 1Fh at file offsets 1157h and 6867h; EMM386.EXE at
  862h/87Ch/895h and in its protected-mode preparation code;
  under the reference firmware a hardware watchpoint on the
  page-directory block fires with the CPU executing BIOS ROM
  code performing the copy.

## Interrupt-flag contract

Measured on the genuine NEC set (PC-9801VX bios.rom,
2026-12-10; disassembly preserved in the measurement
notes): the genuine handler's first instruction is CLI
(FD80:023Ch); it runs the whole service -- descriptor
setup, the protected-mode excursion and the copy -- with
IF=0, and exits STI immediately before IRET
(FD80:0342h-0343h).  The caller's IF is preserved exactly,
because IRET restores the stacked FLAGS and the handler
touches only that word's CF bit.  No hardware interrupt
is delivered inside the service: an IRQ raised during a
long copy waits at the PIC.

This implementation matches that observable contract: the
CPU clears IF at the INT 1Fh entry itself, no instruction
in the entry trampoline, the dispatch or the copy helper
enables interrupts (the copy helper additionally brackets
itself pushf/CLI ... popf), and the exit patches only the
CF bit of the caller's stacked FLAGS before IRET.

## Stack contract

A caller may invoke this service on a stack perched
directly above the interrupt vector table.  Measured
2026-12-09 on the fork: the FreeDOS(98) kernel's SYSINIT
calls AH=90h while still running on the inherited POST
stack SS:SP = 0000:0400, and a handler that runs its C
register-save frames on that stack overwrites the top IVT
slots -- in that instance the DCh/DDh vectors at
0370h-0377h, which FreeCom later calls, leaving the CPU
executing zeroed memory with interrupts off.  The pinned
observable contract is that a call on the POST hand-off
stack leaves the IVT intact and preserves every register.

The genuine NEC handler meets that contract on the
caller's own stack (measured 2026-12-10, same measurement
as the interrupt-flag contract): its real-mode footprint
is the interrupt frame plus about 28 bytes, and its only
work-area save is the caller's SS:SP, held in two words
at 0000:0404h/0406h across the mode switch.  The fork's
bundled compatible BIOS takes the same posture with a
bounded footprint of about 72 bytes below the interrupt
frame (its source, roms/pc98bios/bios.S), and NP21W's
model performs the copy host-side with no guest stack use
at all.

This implementation deliberately diverges in mechanism
while keeping the observable contract: the dispatch is C
and its frames do not fit a genuine-class caller-stack
budget, so the whole dispatch runs on the shared BIOS
stack in the TVRAM scratch tail (spec/memory-map.md).  The divergence
is internal only -- results, register preservation, the
interrupt-flag contract above and the IVT guarantee are
unchanged.

### Shared BIOS stack levels and per-invocation save

One shared BIOS stack occupies `0A1C0:0000`–`0A1C0:03FF`,
physical `A1C00h`–`A1FFFh`; the FD, IDE, SASI and INT 1Fh
services all use it.  FD/IDE/SASI switch to `SS:SP =
0A1C0:0400` when the caller is not already on it.  INT 1Fh
selects one of two levels through the nesting-depth cell
INT1F_DEPTH (05FCh, spec/memory-map.md):

- level 0 -- top `0A1C0:0400`, claim `A1F00h`-`A1FFFh`;
- level 1 -- top `0A1C0:0300`, claim `A1E00h`-`A1EFFh`;
- GDTR save slot (`INT1F_SAVEGDTR`) -- `0A1C0:0000` (`A1C00h`-`A1C05h`).

The IDE PRD table moved out of the shared stack to physical
`A1800h`–`A183Fh` (`0A180:0000`–`0A180:003F`).

> **Lesson learned (2026-12-14):** The private stack and
> GDTR save slot previously lived at `0000:0600`–`06FFh`
> (level 0 `0000:0700`, GDTR `067Ah`).  On PC-98 DOS,
> the resident DOS kernel (`IO.SYS`) is loaded starting
> at `0060:0000` (physical `0600h`).  When a 386+
> memory manager invoked `INT 1Fh AH=90h` during boot,
> the old stack clobbered `0060:007A`–`00FF`, corrupting
> `0060:00B6` (console/IME hook flag bit 7) from `00h`
> to `D8h` and causing console non-destructive reads to
> dequeue and drop keys.  Moving the INT 1Fh private
> stack out of `0600h`–`06FFh` into `A1C00h`–`A1FFFh`
> (verified by `CORE-INT1F-SHALLOW-STACK` and
> `CORE-INT1F-NESTED`, which now assert zero writes to
> `0600h`–`06FFh`) eliminates the collision without
> shrinking the 640 KiB conventional memory region
> (PC-98 `MEM_SIZE` at `0000:0501` only has 128 KiB
> granularity).

INT1F_DEPTH sits at 05FCh, outside both levels: a
level's frames travel its whole claim, so no live cell
may sit inside either span.  Measured floors on this
tree (2026-12-14, harness instrumentation for
CORE-INT1F-NESTED): level 0 reaches `A1FA0h` and level 1
reaches `A1EA0h` -- 96 bytes per level, independent of
the move size.

The entry trampoline (`src/bios/int1fcopy.asm`) claims a
level (incrementing INT1F_DEPTH) before switching,
switches stacks before any bulk register saving, and
rebuilds the register frame on the level's stack.  All
saved state is per-invocation and lives on the
invocation's own level: the caller's SS:SP is held in the
level frame, and the trampoline saves and restores the
copy helper's GDTR slot (`INT1F_SAVEGDTR`, `0A1C0:0000`) around
the dispatch, so the helper's one fixed slot composes
across nesting as well.  When the caller is already
running on the shared stack (`SS = 0A1C0h`, for example
from an FD/IDE/SASI service), the trampoline keeps the
live `SP` and builds the same frame below it instead of
resetting to a level top, so the caller's frames survive
(`CORE-INT1F-SHARED-STACK`).  The exit restores the GDTR slot,
restores the frame registers, releases the level
(decrementing INT1F_DEPTH) and returns the carry by
patching the FLAGS word in the caller's own interrupt
frame.  The caller's stack sees only the CPU interrupt
frame plus eight transient bytes (the trampoline's
stage-1/2 pushes; every value is restored before IRET, and
the words themselves are dead scratch below the restored
SP).  Pinned by CORE-INT1F-SHALLOW-STACK.

### Re-entrancy requirement

A nested AH=90h issued while an outer AH=90h is still in
progress must not destroy the outer call's saved state or
its live private-stack frames.  The reachable nesting
path is a synchronous re-entry -- for example a V86
monitor that faults inside the copy and calls the service
itself; IRQ-driven nesting cannot occur, because IF=0
throughout (see the interrupt-flag contract).  Depth 2 --
one nested call inside an outer call -- is supported by
the two stack levels.  A third concurrent entry
(INT1F_DEPTH already 2) fails cleanly: CF=1, nothing
moved, and no state touched beyond the CF bit of its own
caller's stacked FLAGS.  The genuine handler offers no
nesting support at all (its SS:SP save words are
single-slot), so the depth-2 support and the clean
third-entry failure are both divergences from the genuine
mechanism, in the caller's favour; the observable
contract of any single call is unchanged.  Pinned, as far
as the Unicorn harness can drive a synthetic nested call,
by CORE-INT1F-NESTED.

## UNVERIFIED

- AH=91h, 93h, CEh are listed as provided functions by the
  census, but their register-level semantics are unmeasured;
  this implementation treats them as CF=0 no-ops (the
  dispatch contract of spec-1f-cd.md) until a caller or a
  measurement says otherwise.
- Descriptor access-byte handling: both reference models
  ignore it (the copy uses the base and limit only); the
  genuine BIOS is assumed to do the same.
- The exact failure point of a limit-crossing copy (the
  in-limit prefix is copied) follows the NP21W model; no
  genuine-side measurement isolates it. No known caller
  depends on it: DOS drivers use FFFFh-limit descriptors
  with in-range offsets.
