# Spec: INT 1Ch AH=03h — continue interval timer

Census class P (substantive provision), INT 1Ch unit.
Measured on the genuine set 2026-12-05.

## Identity

AH=03h re-arms the interval timer's hardware cadence
without touching the count or the callback: it reloads the
PIT divisor and refreshes the IRQ0 unmask. It is the same
sequence the genuine IRQ0 handler runs on each non-final
tick (spec-1c-02.md, §Delivery).

Note: the fork free BIOS's INT 1Ch AH=03h is a different,
later-generation function (an event-timer cancel). The
genuine contract measured here — continue — governs.

## Inputs / outputs

- AH = 03h. No other inputs.
- Every register is preserved; no work-area cell changes.

## Effects (measured, in order)

1. Port 71h ← 00h; port 71h ← 60h (divisor 24576 reload).
   There is NO port-77h control write (unlike AH=02h).
2. PIC1 unmask refresh of IRQ0: read port 02h; write back
   with bit 0 clear; write the same value to port 5Fh.

The sequence is identical in the fresh state (no timer
armed) and while a timer is armed: the function does not
consult [058Ah].

## Pair test

CORE-TIMER-CONT (tests/cases.json): asserts the port
trace, the absence of work-area writes and register
preservation, in both the fresh and the armed state.
