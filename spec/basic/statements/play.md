# PLAY

## Contract

- **Form:** `PLAY [#<mode>,][<string1>][, <string2>]…[, <string6>]`.
- **Channels:** strings 1–3 drive the FM channels 1–3, strings 4–6 the SSG
  channels 4–6, giving at most six simultaneous parts.
- **Mode:** `#0` musical, `#1` sound effect, `#2` composite sine wave (CSM);
  it applies to FM channel 3.
- **MML:** each string holds music-macro commands:
  - note letters set the pitch, a following number sets the length in the same
    units as `L` (4 = quarter note); without a number the current `L` length
    applies;
  - `L` sets the default length;
  - `M` sets the SSG envelope period (1–65535, initial 255);
  - `S` sets the SSG envelope shape (1–15, initial 1);
  - `V` sets the volume (0 minimum to 15 maximum; SSG initial 7).
- **Buffer:** `PLAY ALLOC` reserves sound buffers.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `PLAY` entry, printed
  pp. 177–184; `PLAY ALLOC` p. 185.
- **ROM applicability:** manual contract; ROM measurement pending; sound
  hardware availability is UNVERIFIED.

## Tests

- A single note string produces the corresponding tone on the stated channel.
- `L` changes the length of notes written without a number.
- `V0` silences and `V15` gives the maximum volume.
- UNVERIFIED: exact pitch and timing on the target hardware.
