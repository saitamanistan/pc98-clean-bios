> **Carried over from branch `bios/int1a-1c`** by the 2026-12-06 reverse audit (branch `docs/spec-from-code-audit`), so that the audit additions below sit on the sheet they describe. The implementation this sheet specifies lived on that branch at the time; it has since been implemented on main (2026-12-09, `src/bios/int08.S` and `src/bios/timer.c`), following the measured handler shape below rather than the branch form.

# Spec: INT 1Ch AH=02h — set interval timer (single-shot)

Census class P (substantive provision), INT 1Ch unit.
Measured on the genuine set 2026-12-05 (handler probe plus
direct invocation of the genuine IRQ0 handler); the
delivery contract below is part of this function's
provision.

## Identity

AH=02h arms a single-shot interval timer: after CX ticks of
10 ms, the BIOS invokes the caller's callback once, through
the INT 07h vector.

## Inputs

- AH = 02h.
- CX = the interval in 10 ms units. The value is stored
  verbatim; CX = 0 delivers after 65536 ticks (the handler
  decrements before testing, §Delivery).
- ES:BX = the callback address. The callback is entered
  with an interrupt frame on the stack and must return
  with IRET.

## Effects (measured, in order)

1. [058Ah] (CA_TIM_CNT, ../memory-map.md) ← CX.
2. The INT 07h vector (0000:001Ch/001Eh) ← ES:BX. (The
   census recorded the callback store as "offsets
   001Ch/001Eh" — those offsets are the vector-07h slot.)
3. PIT channel 0 programming: port 77h ← 36h (channel 0,
   LSB+MSB, mode 3); port 71h ← 00h; port 71h ← 60h —
   divisor 24576, i.e. 10 ms at the 2.4576 MHz PIT clock.
4. PIC1 unmask of IRQ0: read port 02h; write back with
   bit 0 clear; write the same value to port 5Fh (the
   PIC write precedes the 5Fh wait write on this path).

## Outputs / return convention

- Every register is preserved — AH is NOT cleared (the
  fork free BIOS's AH=00h return here is not genuine).
- There is no "timer active" work-area flag: [058Eh],
  which the free BIOS uses for that purpose, is never
  written by the genuine handler. State lives in the
  count cell and the PIC mask.

## Delivery — the IRQ0 handler contract (measured)

POST leaves IRQ0 masked; only this function unmasks it.
The genuine vector-08h handler then behaves as follows on
each tick (the handler preserves the interrupted context —
it pushes AX and DS and works with DS = 0):

- Decrement [058Ah].
- Non-final tick (count still non-zero): EOI (port 00h ←
  20h, port 5Fh ← 20h), then the continue sequence of
  spec-1c-03.md (divisor reload + IRQ0 unmask refresh).
- Final tick (count reaches 0), in this order:
  1. Mask IRQ0: read port 02h; write the bit-0-set value
     to port 5Fh first, then to port 02h (the reverse
     order of the unmask path).
  2. EOI (port 00h ← 20h, port 5Fh ← 20h).
  3. No divisor reload.
  4. Invoke the callback through the INT 07h vector with
     an interrupt frame; the callback's IRET returns into
     the handler, which restores the context and IRETs.
- The handler does not test the count before decrementing:
  a tick at count 0 wraps the cell to FFFFh and runs the
  continue sequence. By construction this cannot occur
  while the mask discipline above is followed.

## Evidence

- Genuine probes 2026-12-05: the AH=02h port/work-area
  trace; three vector-08h invocations at CX = 2 with an
  IRET callback stub (count 2→1 continue, 1→0 mask + EOI +
  callback marker written, and the post-expiry wrap).

## Pair tests

CORE-TIMER-SET (stored count/vector, PIT and PIC traces,
register preservation) and CORE-TIMER-IRQ (the delivery
sequence above, driven by direct vector-08h invocation in
the harness).

## UNVERIFIED

- The callback frame mechanics beyond "interrupt-style
  entry through vector 07h, IRET returns cleanly" (measured
  with an IRET stub callback).
- Chaining to a previous IRQ0 owner: no chain exists in
  the measured flow (POST owns the vector outright).

## Divergence note (reverse audit, 2026-12-06)

The implementation on branch `bios/int1a-1c` diverges from the
measured delivery this sheet records. The genuine handler "pushes
AX and DS and works with DS = 0"; the in-tree IRQ0 handler entry
executes `sti` and pushes nine registers (AX, BX, CX, DX, SI, DI,
BP, DS, ES) before setting DS = 0
(`src/bios/int1c.c:200-216`). Register outcomes are the same (all
preserved), but the stack state visible during the INT 07h
callback and the IF state during the handler are not the measured
ones. Whether the difference is caller-visible in practice is not
determined statically. Recorded as a divergence; neither side has
been changed.

As built on main (2026-12-09): the IRQ0 handler is hand-written
assembly (`src/bios/int08.S`) in the measured shape -- it pushes
AX and DS only, does not execute `sti`, and shares its continue
sequence with INT 1Ch AH=03h -- so the divergence above stands
recorded against the branch implementation only.
