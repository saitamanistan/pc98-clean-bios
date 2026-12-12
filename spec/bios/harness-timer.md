# Unicorn harness: periodic interval-timer model

Status: test-system model (2026-12-12). This sheet specifies the
`Machine(timer_irq=True)` model in
`unicorn-harness/bios/bios_harness.py`; it is not a firmware contract.
The firmware side is specified by `spec-1c-02.md` and the timer
entries in `spec-1a-1c.md`.

## 1. Virtual clock

The harness has no wall clock.  Time is counted in emulated
instructions; one PIT tick is due every

```
instructions_per_tick = timer_cpu_hz * pit_divisor / 2457600
```

instructions, where the PIT input clock is 2.4576 MHz and
`timer_cpu_hz` defaults to 8,000,000.  The POST divisor 24576 therefore
gives 80,000 instructions per 10 ms tick (100 Hz).  The model is
deterministic and independent of host speed; instruction mix is the
only approximation.

## 2. PIT channel 0

- Control port `77h`: bits 5-4 select the access mode and bits 3-1 the
  mode; the BIOS POST writes `36h` (channel 0, LSB+MSB, mode 3).
- Data port `71h`: for LSB+MSB access, the first write is the low byte
  and the second the high byte; a zero divisor means 65536.
- The divisor is retained until reprogrammed.  POST leaves channel 0
  free-running at 24576.

## 3. PIC IRQ0 delivery

- Master PIC base is `08h`; IRQ0 is mask bit 0 of the master mask
  register (`02h`).  A `None` mask counts as masked.
- A due tick sets a pending request; it is delivered only when all of
  the following hold: the master mask has bit 0 clear, the CPU's IF
  flag is set, the vector at `0000:0020` is non-zero, and IRQ0 is not
  already in service.
- Delivery pushes FLAGS/CS/IP on the current stack, clears IF/TF and
  jumps through the IVT `08h` entry.  The handler's `iret` returns.
- The in-service state clears on OCW2 EOI (`00h` write `20h`, or a
  specific EOI for level 0, `60h`).  Until the handler EOIs, further
  ticks coalesce into the pending flag and are not delivered.
- Ticks are delivered between instruction-count chunks, never inside a
  guest instruction.  `Machine.invoke()` (keyboard delivery and
  function probes) suspends timer delivery so a handler invocation
  cannot nest IRQ0.

## 4. Opt-in and observability

- `timer_irq` defaults to false.  The function-contract cases keep
  invoking `INT 08h`/`INT 1Ch` directly, unchanged.
- `Machine.timer_ticks` counts delivered IRQ0s; `irq0_pending` and
  `irq0_in_service` expose the model state for tests.
- The FreeDOS boot runner enables the model with `--timer-irq`.  The
  boot/DIR path does not unmask IRQ0, so it may legitimately report
  zero ticks; the model itself is probed by
  `test_bios_harness.TimerIrqTests` with a synthetic handler.

## 5. Verification

- `TimerIrqTests`: ticks with EOI, masked-request pending, missing EOI
  blocking further ticks, and PIT divisor programming.
- `CORE-TIMER-SET`, `CORE-TIMER-CONT`, `CORE-TIMER-IRQ` and
  `CORE-TIMER-NOOP` continue to pin the firmware handlers by direct
  invocation.
