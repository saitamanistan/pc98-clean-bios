# Genuine ROM images — LOCAL ONLY, NEVER COMMIT

This directory holds the genuine NEC ROM images used by the
genuine-ROM differential rig (`basic/tests/genuine_diff/`).
The images are **not** part of the repository: this directory's
`.gitignore` excludes everything here except `README.md` and
`.gitignore` itself.  Before committing anything, check that
`git status` shows no file from this directory as staged.

Place these files here (exact names and sizes):

| file | size | what it is |
|---|---|---|
| `bios.rom` | 98,304 bytes (96 KiB) | the combined genuine BIOS + N88-BASIC(86) image (E8000h–FFFFFh) |
| `itf.rom` | 32,768 bytes (32 KiB) | the genuine ITF image |

On the project VM both files are the local NP2kai ROM set:

```
~/.config/sdlnp21kai/bios.rom
~/.config/sdlnp21kai/itf.rom
```

Copy them here for local rig runs; do not commit, push, or
redistribute them.  Without them the rig's genuine leg is
skipped (the differ says so and exits 0).
