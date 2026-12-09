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
