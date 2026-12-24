# SPEC: reusable FreeDOS application test harness (#336)

Provide a Python API for a single headless C-backed Unicorn PC-98 session. Given BIOS banks, a FreeDOS(98) minimal boot image and explicitly provided root files, build a private writable floppy without modifying the input. Boot once; offer screen reads, instruction-limited screen waits and ASCII keyboard input. Destroy the private directory on context exit. Reuse the existing boot fixture and BIOS harness; no ROM, DOS, or disk images are distributed.

Reject invalid geometry, duplicate or invalid 8.3 filenames, overfull images and invalid wait budgets before launching. Waits check the screen first, use a bounded final slice and include the final screen on timeout. A failure must not count as a successful test. The API currently supports ASCII keyboard input, not named special keys; each wait has its own instruction budget. C core and dependencies must be installed separately.

# TEST

Unit tests cover immediate/delayed screen match, alternatives, timeout and invalid budgets, duplicate/reserved/invalid root names and disk capacity. Integration boots FreeDOS, starts MC98, creates a directory, exits to DOS, verifies the source disk hash, and exercises context cleanup. Tests use temporary media, never a real disk. Actual hardware and non-FreeDOS remain separate.
