# Genuine BASIC differential corpus

Run the exploratory comparison with `make -C basic genuine-diff`. Set
`GENUINE_ROM_DIR=...` to use another local image directory. This target is
separate from `make test`. It uses the same `.bas` listing with the in-tree
interpreter and the local reference firmware. Missing firmware is reported as
a successful skip. A boot or capture limitation is recorded as a finding and
also leaves the target non-gating.

The corpus contains labeled structural cases, deterministic math traces, and
generated operator/assignment listings. `corpus/generate_matrix.py` is the
source for the generated `matrix_*.bas` files. Keep programs deterministic;
do not use `RND`, `INKEY$`, `DATE$`, or `TIME$`. Every printed case should have
a label, and each program should retain the `@@BEGIN@@` / `@@END@@` capture
markers.

Each run writes both raw outputs and a byte-comparison summary under
`findings/run-<timestamp>/`. Differences are discoveries for SPEC review and
case development; they are not corrected by changing expected output to
match the in-tree interpreter. Reference startup blockers are written to
`findings/boot-probe.md`. Runtime errors and incomplete runs are captured as
their own comparison status when output is visible; they do not turn the
exploratory target into a pass/fail gate.

The reference output stream is captured from character-byte writes to text
RAM between the markers. This preserves spaces written by BASIC, including
the trailing spaces that cannot be recovered from a final screen snapshot.

Reference images belong only in `../genuine-rom/` and are excluded from Git.
Never stage or copy those files.
