# INPUT$

## Contract

- **Form:** `INPUT$(<count>[, [#]<file number>])`.
- **Effect:** reads exactly `<count>` bytes and returns them as a string.
- **Source:** with a file number it reads from that open file; without one it
  reads the keyboard.
- **Keyboard behaviour:** characters are not echoed; input waits until the
  requested number of bytes is available and takes buffered characters first.
- **Content:** all characters except BREAK and `CTRL+C` are accepted, including
  carriage return.
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `INPUT$` entry, printed
  p. 121.
- **ROM applicability:** manual contract; ROM measurement pending.

## Tests

- Reading n bytes returns a string of length n.
- A keyboard read of n bytes waits for n characters and echoes none of them.
- A carriage return is part of the returned string.
- `INPUT$(n)` reads keyboard bytes without echoing them.
- UNVERIFIED: behaviour when the file ends before n bytes.
