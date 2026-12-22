# Free YM2608 ADPCM-A Rhythm ROM (`ym2608_adpcm_rom.bin`)

This repository provides a reproducible, freely distributable 8 KiB
YM2608 (OPNA) ADPCM-A rhythm ROM built from **CC0-1.0** drum samples,
with no proprietary Yamaha ROM data.

## Sources & License

### Default Kit: TR-808 (`tools/rhythm_rom/tr808/`)
- Source: `tidalcycles/sounds-tr808-fischer` (Michael Fischer TR-808 sample set)
- License: **CC0 1.0 Universal (Public Domain Dedication)** ([`LICENSE`](../tools/rhythm_rom/tr808/LICENSE))
- Selected 6 WAVs: `bd8/BD5025.WAV`, `sd8/SD5050.WAV`, `cy8/CY5025.WAV`, `ch8/CH.WAV`, `mt8/MT50.WAV`, `rs8/RS.WAV`

### Alternate Kit: Acoustic (`tools/rhythm_rom/acoustic/`)
- License: **CC0 1.0 Universal** ([`LICENSE`](../tools/rhythm_rom/acoustic/LICENSE), [`README.txt`](../tools/rhythm_rom/acoustic/README.txt))
- Sourced via `nf-s/acid-303` (`public/drums/fluff/`), originally recorded by **Virtuosity Drums (Versilian Studios & Karoryfer Samples)** + synthesized closed hi-hat

## ROM Layout (8,192 bytes)

Matches `ymfm`'s YM2608 ADPCM-A address map (`0x0000`–`0x1FFF`, 4-bit ADPCM-A, high nibble first):

| ch | Instrument | Start | End | Bytes | Samples | Approx. Rate (7.9872 MHz) |
|---:|---|---:|---:|---:|---:|---:|
| 0 | BD (Bass Drum) | `0x0000` | `0x01BF` | 448 | 896 | 13,867 Hz |
| 1 | SD (Snare Drum) | `0x01C0` | `0x043F` | 640 | 1,280 | 13,867 Hz |
| 2 | TOP (Top Cymbal) | `0x0440` | `0x1B7F` | 5,952 | 11,904 | 13,867 Hz |
| 3 | HH (Hi-Hat) | `0x1B80` | `0x1CFF` | 384 | 768 | 13,867 Hz |
| 4 | TOM (Tom Tom) | `0x1D00` | `0x1F7F` | 640 | 1,280 | 6,933 Hz |
| 5 | RIM (Rim Shot) | `0x1F80` | `0x1FFF` | 128 | 256 | 6,933 Hz |

## Build & Verify

```bash
# Default bass-boosted TR-808 CC0 kit -> dist/roms/ym2608_adpcm_rom.bin
python3 tools/build_rhythm_rom.py --verify

# Extra BD low-end boost / drive tuning
python3 tools/build_rhythm_rom.py --bd-boost-db 3 --bd-drive 1.0 --verify

# Optional acoustic CC0 kit
python3 tools/build_rhythm_rom.py --src tools/rhythm_rom/acoustic --verify

# Unit tests
python3 -m unittest -v tests/test_rhythm_rom.py
```

By default, the script writes `dist/roms/ym2608_adpcm_rom.bin`, which Back
Console picks up automatically via `pc98_load_opna_rhythm_rom`. You can also
substitute your own 6 WAV files by passing `--src <directory>`.
