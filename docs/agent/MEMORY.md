# Agent Memory

Updated: 2026-12-06

- `spec/` is the behavioral source of truth. Change order: SPEC, tests, implementation, verification.
- Separate CPU-visible ROM placement, emulator ROM packaging, and physical board mapping.
- NP21W may load external `bios.rom` at E8000h while rewriting reset to FD80:0000 and INT 1Bh to FD80:A800. Inspect vectors and class table before claiming project-ROM runtime behavior.
- D8000h can contain an emulator HLE stub even with automatic IDE BIOS flags disabled; its signature does not prove the project handler ran.
- IDE POST, INITIALIZE/SENSE/extended SENSE, and 512-byte LBA/CHS PIO sector READ/WRITE are implemented and pass eight Unicorn cases over synthetic sectors. qemu-pc98 TCG executed project POST and INT 1Bh READ against a temporary raw payload clone of the supplied HDI; sector 0 matched and the clone hash stayed unchanged. QEMU geometry 203/16/63 is backend-specific, not the HDI header geometry. The checked-in runtime case is registered but could not be rebuilt in the latest Windows turn (no native IA16 compiler; WSL denied); an equivalent temporary probe passed earlier. DOS prompt/FORMAT enumeration, fixed-disk IPL, and genuine behavior remain open.
- Use cloned disk images for runtime checks; preserve source images and never execute FORMAT during enumeration verification.
