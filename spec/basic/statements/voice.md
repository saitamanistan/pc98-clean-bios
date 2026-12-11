# VOICE

## Contract

- **Form:** `VOICE <voice number>, <integer array>`.
- **Effect:** redefines one FM timbre in the voice bank; the array holds the
  timbre parameters.
- **Number:** 1–81 can be redefined; number 0 is the fixed default.
- **Array:** integer, pre-filled with the parameters; element [OP,0..5] hold
  attack, decay, sustain, release, sustain level and output level for
  operator OP (1–4), and row 0 holds feedback/algorithm, operator mask, LFO
  waveform, LFO sync delay, LFO speed and modulation depths.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `VOICE` entry, printed
  pp. 234–235.
- **ROM applicability:** manual contract; ROM measurement pending; sound
  hardware availability is UNVERIFIED.

## Tests

- A redefined voice is used by the next `PLAY` on that voice number.
- Voice 0 cannot be redefined; the error is UNVERIFIED.
