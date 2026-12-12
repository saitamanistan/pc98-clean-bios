# Spec: DOS fixed entries in the FD80 page

NEC MS-DOS hard-codes two addresses in the BIOS's FD80
page and assumes something sane lives at both.  Neither
is a designed entry in any reference firmware available
to this project (see "Reference side" below): the
genuine and bundle images both have unrelated code
bytes there, and whatever DOS's exit does on those
firmwares, it does by landing mid-instruction and
wandering.  This sheet records the DOS-side evidence,
and the contract this BIOS deliberately provides
instead: a defined warm re-entry at the exit target,
and a safe return at the INT 1Eh seat.  Turning a
latent mid-code landing into a defined re-entry is the
whole point; nothing here claims the genuine firmware
"has" these entries.

## The two addresses

- **FD80:091Eh** (linear FE11Eh, window offset 611Eh
  in bank 7) -- the target of DOS's return-to-BIOS
  exit.
- **FD80:27ECh** (linear 0xFFFEC, window offset
  7FECh in bank 7) -- INT 1Eh's presumed BIOS home.

## DOS side (Measured (static), 2026-12-10)

Every NEC MS-DOS IO.SYS examined carries the identical
return-to-BIOS exit: restore the saved INT 1Eh vector,
then `ljmp FD80:091E`:

- DOS 3.3C IO.SYS: exit stub at file offset 7A47h, the
  ljmp at 7A5Eh.  Pre-jump state: DS = 0,
  [0000:0500] &= 3Fh, INT 1Eh restored from the saved
  pointer at cs:0046/0048.
- DOS 3.3D IO.SYS: the same layout, ljmp at 7A5Eh.
- DOS 5.00A IO.SYS: stub at ~A2D2h, ljmp at A2E9h
  (restores via ES = 0060h:0046/48).
- DOS 6.20 IO.SYS: stub at ~9D08h, ljmp at 9D1Fh.

Arming, read in the 3.3C IO.SYS (SYSINIT disk-init at
A105h): IO.SYS saves the BIOS's INT 1Eh vector, forces
INT 1Eh := FD80:27EC, issues its INT 1Bh media reads,
and -- only when [0501]&70h == 0 -- replaces INT 1Eh
with its own exit stub (CS:7A47) and sets [0500]|40h.
So the second fixed address, FD80:27ECh (linear
0xFFFEC = FD800h + 27ECh), is INT 1Eh's presumed
BIOS home: DOS installs it as the vector before it
ever arms the exit.  In the F8000h window the seat
is offset 7FECh.

Census: exactly one far transfer into the BIOS pages
per IO.SYS (the 091Eh ljmp) and no far calls; the only
other FD80 reference is the 27ECh vector write.  The
class of fixed entries a placement decision must cover
is therefore { window 611Eh, window 7FECh }.

State at the exit jump (the entry's inputs): DS = 0,
[0500h] already masked by DOS, INT 1Eh already
restored by DOS.  SS:SP and every other register are
UNTRUSTED: the exit is armed during SYSINIT but fires
from whatever context later issues INT 1Eh, and no
register survives as a contract.  An entry at 611Eh
must trust nothing.

## Reference side (Measured (static), 2026-12-10)

- Genuine PC-9801VX bios.rom: linear FE11Eh
  (FD80:091Eh) is the immediate byte of a `movb`
  inside the NMI parity-error print loop.  Not an
  entry.
- Bundle pc98bios.bin: FD80:091Eh is the second byte
  of a `je` in an AH-dispatch chain.  Not an entry.
- NP21W's simulated FD80 page is 948 bytes and does
  not reach 091Eh at all.
- At the INT 1Eh seat the genuine image DOES have a
  designed thunk: at window 7FECh a near `call` to an
  unidentified routine followed by `retf`.  The
  called routine manipulates VRAM / work-area state
  and returns; it is not fully identified.  The
  bundle has zeros at the seat; the bundle's POST
  instead defaults INT 1Eh to an `iret` stub at
  FD80:06C7, which DOS then overwrites with
  FD80:27EC anyway.

## Contract (this BIOS, deliberate)

1. **Window 611Eh -- warm re-entry.**  The bytes at
   FD80:091Eh are a short prologue: `cli`; DS and ES
   zeroed; SS:SP loaded with the POST stack
   (0030:FFFE, the same stack bios_entry
   establishes); then a far jump to bios_entry
   (F800:0000), which re-runs the boot process from
   its defined head.  The entry trusts no incoming
   register, segment or stack, and writes no memory
   before the jump.  Placement: an island pinned by
   linker ASSERTs inside the BASIC cold image (bank
   7 offsets 4000h..76FFh) -- the one component the
   layout rules allow to be displaced.  No bank
   moves, no map rearrangement; the cold link splits
   around the hole and ASSERTs both sides.
2. **Window 7FECh -- safe return.**  A lone `retf`
   (0CBh), pinned by a linker ASSERT in the bank-7
   tail gap (7FC2h..7FF0h).  It touches no register,
   flag or memory cell.  This is a deliberate
   divergence from the genuine thunk, whose called
   routine is unidentified: until a caller of the
   seat is identified, a defined no-op return is the
   contract, not a reconstruction of the genuine
   routine.

## Caveats (UNVERIFIED)

- The exit fires only if something issues INT 1Eh
  after arming.  No `int 1eh` exists in the 3.3C/3.3D
  IO.SYS or MSDOS.SYS; the invoker is unidentified
  (the remaining candidate class is the BIOS's own
  boot machinery).
- Whether the DOS 3.3C whole-boot cycle (POST -> IPL
  -> SYSINIT -> POST re-execution, no reset) actually
  passes through this exit is unobserved.  The
  provision converts the landing into a defined
  re-boot IF the exit is taken; if the cycle persists
  with the entries in place, the trigger hunt is the
  next step, not a bigger entry.

## Test side

- CORE-DOS-ENTRY-PACK -- the packaged bank 7 carries
  the prologue bytes at 611Eh and the lone retf at
  7FECh.
- CORE-DOS-ENTRY-ENTER -- entering at F800:611Eh from
  a DOS-like state (DS = 0, arbitrary SS:SP and
  registers) reaches bios_entry with the POST stack
  loaded and proceeds to the normal BASIC hand-over.
- CORE-DOS-ENTRY-THUNK -- a far call to F800:7FEC
  returns to the caller with registers, flags and
  stack balance preserved.
