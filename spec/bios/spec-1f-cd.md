# Spec: INT 1Fh AH=CDh — the CF=0 no-op contract

Census class (a)-CF: the one CF-contract item alongside the 22
defects (1 program, 1 site). No test pair yet.

## Identity

INT 1Fh is the internal-event-hook vector. The genuine BIOS
provides real functions at AH=90h, 91h, 93h and CEh; **every
other AH value is a defined no-op whose contract is that CF
is forced to 0** — callers use unlisted values (CDh among
them) as event notifications and rely on the carry coming
back clear.

## Genuine provision — evidence

- Phase-3 (§2.6): for AH outside {90h, 91h, 93h, CEh} the
  genuine INT 1Fh dispatch guarantees a CF=0 return. AH=CDh
  is one of the called values (census: 1 program, 1 site,
  executed in a boot window).

## Inputs

- AH = CDh. Other registers carry event data for the hook's
  consumers, not for the BIOS; the BIOS ignores them.

## Outputs / return convention

- CF = 0. No register outputs; no other effect. That single
  guarantee is the whole contract.

## Work-area side effects

- None.

## Caller expectations (census)

- 1 program, 1 confirmed call site. The caller issues the
  notification and branches on CF afterwards; with CF left
  undefined it can take the error path on a call that cannot
  fail.

## Free BIOS status at 1ef291a74a

Partially divergent: the free INT 1Fh provides the no-op, but
for AH=CDh the carry flag is left undefined instead of forced
to 0 (the free handler forces CF=0 only for the AH values it
lists explicitly).

## UNVERIFIED

- Nothing about the contract itself; the open work is only
  the implementation detail of where CF must be forced. A
  pair test for this item needs a probe that enters with CF
  set and checks it after the call — straightforward, but not
  in the first test batch.

## Divergence note (reverse audit, 2026-12-06)

The implementation at main `d54ca4b` diverges from this sheet: POST
installs a bare IRET stub for INT 1Fh (`src/bios/post.c:181`), so
every AH returns with the caller's flags untouched — the CF=0
return this sheet guarantees for AH outside {90h, 91h, 93h, CEh} is
not forced, and none of the four provided functions is served.
`spec/bios/INDEX.md` already records this as expected-red
(CORE-INT1F-NOOP). Recorded as a divergence; neither side has been
changed.
