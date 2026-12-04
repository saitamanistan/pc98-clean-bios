# OPEN

## Contract

- **Form:** `OPEN <file descriptor> [FOR <mode>] [<share mode>] AS [#]<file number>`.
- **Effect:** opens the named file, allocates a buffer and associates it with
  the file number; later input/output uses that number.
- **File numbers:** 1–13, distinct per open file. The number of simultaneous
  opens is at most 13 and not more than the count declared at start-up
  (`/F` for the interpreter).
- **Modes:**
  - `INPUT` — read an existing file;
  - `OUTPUT` — create a new file for output;
  - `APPEND` — append to an existing file;
  - omitted — random mode for a disk file, or input/output for an RS-232C line.
- **Sequential v. random:** `FOR <mode>` selects sequential access; omitting it
  selects random access, which requires `FIELD` on the buffer. RS-232C lines are
  sequential but omit the mode.
- **Share modes** (`DENY READ`, `DENY WRITE`, `DENY ALL`, `DENY NONE`, or
  omitted) apply only where MS-NETWORKS is present. With the mode omitted, other
  processes cannot open the file while it is open, and the same process may
  open it again only without a share mode.
- **Descriptor:** `[<device>:]<file name>` (`spec/basic/statements` covers the
  syntax through the reference's file-descriptor section).
- **Evidence:** NEC *N88-BASIC(86) Reference Manual*, `OPEN` entry, printed
  pp. 165–168.
- **ROM applicability:** none - file and disk operations belong to the DISK-mode edition, not to the ROM BASIC language surface.
  printer and RS-232C targets are DISK-mode features.

## Tests

- An `OUTPUT` open creates a file; `APPEND` adds to it; `INPUT` reads it back.
- Reusing a file number that is still open fails; the message is UNVERIFIED.
- Random mode without `FIELD` fails on the first `GET`/`PUT`.
- UNVERIFIED: share-mode enforcement without a network.
