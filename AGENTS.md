# AGENTS.md

## Agent handoff documents

Before changing the project, read `HANDOVER.md` for the current verified
state and `docs/STATUS.md` for current status, open issues, TODOs, and
technical notes. Inspect the relevant specification and tests before editing. Keep
handoff records current; distinguish verified results from estimates and
open questions.

Working rules for anyone — human or AI agent — contributing to this
repository. This project is developed with AI agents (implementation,
specification and review are split across agents and the owner);
that is a matter of record, not something to hide or to advertise.

## What this project is

A clean-room implementation of the PC-98 BIOS in C, developed
into a complete, licence-clean firmware set for distribution as
ROMs: the BIOS banks, the BASIC bank (developed in-tree under
`bios/basic/`), the character font, and the ITF/option ROMs as they
are implemented — everything needed, so no production ROM has
to be sourced. Both emulators load the same images as split
files (the fork: pc98*.bin via `-L`; NP21W: *.rom), so the
build produces one image set under both naming conventions.
In accordance with NP21W and genuine PC-98 ROM layout, both
BIOS and BASIC reside in the 96 KiB `E8000h–FFFFFh` region
(`BIOS.ROM` / `pc98bios.bin`, banks 5–7), with `ITF.ROM` /
`pc98itf.bin` in bank 4.

## The rules that matter

1. **The specification is the source of truth.** Behaviour is
   defined by the sheets under `spec/`, each paired with tests
   under `tests/`. The implementation's job is to pass the tests.
2. **Test-first.** Write the tests from the spec first and confirm
   they fail (red) before implementing. Turn them green stage by
   stage; never commit a stage whose cases are red without
   recording why.
3. **The gap loop.** When implementation, debugging, or testing
   reveals a spec omission or mismatch, do not patch around it in
   code alone. Every fix must be reflected in `spec/` every time,
   in this order: update the SPEC, update the tests, then implement,
   then test.
4. **Clean-room discipline.** Reference behaviour (a production
   BIOS, established emulators) may be consulted only to establish
   the specification: which functions exist, their register
   contracts, return conventions, and work-area side effects.
   Never transcribe or paraphrase a reference implementation into
   this tree, in code or in notes. Spec sheets record spec-level
   facts only.
5. **Language policy.** C (gcc-ia16) by default. Assembly is
   permitted where the ABI fixes the code shape (entry points,
   bank switching, interrupt prologues, IPL/BASIC hand-offs) and
   for measured hot-path performance optimisations.
6. **Unverified means unverified.** Anything not measured against
   reference behaviour is marked UNVERIFIED in the spec. Do not
   fill gaps from general knowledge or by guessing; a hole in the
   spec delays the implementation of that part, it does not get
   invented.
7. **Start from the original PC-9801.** Coverage grows generation
   by generation (E/F/M, VM/VF, VX/RX/RA, 9821), each as deltas on
   the previous generation, in the specs and in the code alike.
8. **ROM size is not a constraint.** The images run on this
   project's emulator targets, and every bank of the established
   layout may be used. Do not trade observable behaviour for
   bytes, do not squeeze code or data to fit a self-imposed size
   budget, and do not let a byte count block a merge. What still
   binds is layout correctness: the images must stay loadable
   under the established bank/window layout, and regions that
   must not overlap still must not overlap.

9. **Which DOS may be used in tests.** The test suite runs
   under Unicorn; the one emulator-level exception is the
   FreeDOS(98) boot test - FreeDOS is free software, and its
   fixture image is built locally from the distribution image
   and never committed. NEC MS-DOS is local, manual
   verification material only, never a test fixture: it is not
   distributable, and the versions carrying the EPSON check
   (3.1-3.3, 5.0/5.0A, unpatched) cannot boot on this BIOS at
   all - an unmodified copy loops at boot by design, so a boot
   failure with such a copy is not a BIOS defect and must not
   be recorded as one. MS-DOS 6.2 has no such check and boots;
   like every MS-DOS version it stays out of this repository.

## Repository hygiene

- Public repository: never put game titles, game-company names,
  or "this change is for program X" framing anywhere — not in
  commit messages, code comments, test names, or documents.
  Describe changes purely by their technical content.
- No credentials or tokens in any content, ever.
- Reference ROM dumps and real disk images are local verification
  material only; they never enter this repository.
- Nothing with unresolved copyright status is included, in the
  repository or in the shipped ROM images: every shipped byte is
  built from this repository's clean-room sources or from
  public-domain material (the font base).

## Working conventions

- **No environment-specific dependencies.** Nothing in this
  repository — code, build scripts, specs, or documents — may
  depend on a particular work environment: no absolute paths,
  hostnames, addresses, or setup quirks of any specific machine.
  State requirements abstractly (a gcc-ia16 toolchain, the
  qemu-pc98 fork for verification) so a clean checkout builds
  and tests anywhere; machine-specific notes live outside the
  repository.
- Build/test requirements: a `gcc-ia16` toolchain (`ia16-elf-gcc`) and **Python 3.11+ with `unicorn`** (when running on Windows where host `python` lacks `ia16-elf-gcc` or `unicorn`, run builds and Python tests inside WSL using the project `.venv`, e.g. `wsl -e bash -c ".venv/bin/python ..."` or `wsl -e bash -c "make -C bios/basic test"`). Emulator-side verification uses the qemu-pc98 fork; BIOS probes and tests run under TCG, not the qtest accelerator (under the virtual clock the BIOS boot's floppy timing waits do not complete).
- Where to find build/test guides and runners:
  - Repository root build & BIOS test targets: [`Makefile`](Makefile) and [`README.md`](README.md)
  - BASIC build, test suite (`make -C bios/basic test`), and harness docs: [`bios/basic/Makefile`](bios/basic/Makefile), [`bios/basic/README.md`](bios/basic/README.md), and [`bios/basic/tests/README.md`](bios/basic/tests/README.md)
  - Tools test suite (`make -C tools test`): [`tools/Makefile`](tools/Makefile) and [`tests/test_tools.py`](tests/test_tools.py)
  - Fast Unicorn genuine-ROM vs clean-room BASIC diff runner: [`unicorn-harness/diff/run_unicorn_diff.py`](unicorn-harness/diff/run_unicorn_diff.py) (uses `.venv/bin/python` with `unicorn` and `unicorn-harness/diff/libunicorn_pc98.so`)
- Commits go to `main` with technical messages only, by the
  identity the owner configures. A stage commits when its tests
  are green.
- Differential verification: the same test runs, where applicable,
  against the reference emulator with a production BIOS, the fork
  with a production BIOS, the fork with the current free BIOS,
  the fork with this BIOS, and a CPU-only harness — changing the
  environment versus changing the BIOS separates emulator
  differences from BIOS differences.

## Pre-commit checks

Before every commit, verify the staged changes:

1. **Secret scan** — no private keys, service tokens, or
   credential assignments in the diff; no credential or
   environment files staged.
2. **Content hygiene** — no unresolved-copyright material, no
   machine-specific paths (see the rules above), and no
   verification-only binaries (ROM dumps, disk images).
3. **Tests green** for the stage being committed, or the red
   state recorded with its reason.
4. **Diff review** — `git status` and the staged diff contain
   only what the commit is about.

The hook in `tools/hooks/pre-commit` enforces checks 1–2
mechanically; enable it once per clone with
`git config core.hooksPath tools/hooks`. A blocked commit is
fixed by correcting the content, never by bypassing the hook.
