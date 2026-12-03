# tests/

The test half of the specification/test pairs (see `spec/`).

Each `test-*.c` is written in the qtest style of the qemu-pc98
fork's pc98-machine-test harness and boots a raw floppy whose
first sector is the matching hand-assembled probe from
`probes/`. The probe issues the unit's BIOS calls, records the
results at a fixed physical address, and the test asserts the
recorded values against the specification sheet.

Notes:

- Probes must run under TCG, not the qtest accelerator: under
  the virtual clock the BIOS boot's floppy timing waits do
  not complete.
- Assertions encode the spec only. Values a sheet marks
  UNVERIFIED are recorded by the probes but never asserted.
