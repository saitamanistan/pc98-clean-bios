# CALL

## Contract

- **Form:** `CALL <variable>[(<argument>[, <argument>…])]`.
- **Effect:** calls a machine-code subroutine already placed in memory (by
  `POKE` or `BLOAD`).
- **Address:** the variable holds the relative start address; it is added to
  the segment base last set by `DEF SEG`. An array variable cannot be used.
- **Arguments:** variables only — constants and expressions are not allowed —
  of any type. In measured integer-variable probes, AX was the argument
  count and DS:BX pointed to far pointers (offset then segment), ordered
  from the last argument to the first. A routine used the first pointer to
  change the corresponding BASIC integer variable. Other types and edge
  cases remain UNVERIFIED.
- **Return:** the subroutine returns with the machine instruction `IRET`.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `CALL` entry, printed
  pp. 34–35.
- **ROM measurement:** a no-argument `CALL A`, with `A=0` and
  `DEF SEG=&H3000`, ran a small POKE-installed routine at 3000:0000;
  that routine wrote 90 to 3000:0100 and returned with IRET.
  `PEEK(&H100)` then returned 90. The same probe with RETF did not reach
  the following PRINT or return to the prompt in the test harness.
  In one no-argument probe, AX was 0000h on entry; the remaining
  observed register values have not been established as a contract.
- **Additional observation:** an independently written no-argument routine
  saved DS and SS during a call from the genuine-ROM test rig. Both were
  `0060h` in that configuration. Other machine and resident configurations
  remain UNVERIFIED.

## Tests

- A small routine that increments a passed variable is observable after
  `CALL`.
- The call reaches the address formed from the variable and the segment base.
- A one- and two-integer-variable call writes through the measured pointer
  table, with the last argument first. Other argument types remain UNVERIFIED.
