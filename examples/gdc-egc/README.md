# PC-98 GDC and EGC demo

From the repository root, build the Unicorn core and run the demo with the
project's generated PC-98 font.

```sh
make -C unicorn-harness/core
.venv/bin/python examples/gdc-egc/demo.py /tmp/pc98-display-demo
```

Use `--font PATH` if the font is outside `dist/font/pc98font.bin`. The runner
assembles the 16-bit NASM guest, runs it in Unicorn and captures five PPM frames.

1. Four Graphic GDC PRAM partitions re-order the color bands. The slave GDC
   uses an 80-byte PITCH in 5 MHz mode. EGC foreground writes fill each band
   and a shifted CPU ROP adds the narrow white stripe. The title uses 40 columns.
2. The graphics stop command blanks the bands while the title stays visible.
3. Graphics START restores the bands and the title switches to 80 columns.
4. The text stop command hides the title while the bands remain visible.
5. The GDC draws the diamond using four FIGS/FIGD vectors. An EGC tile
   with foreground and background stripes is stored beyond the last
   scanline and copied to the visible area using a VRAM-source ROP.
   The PPM shows one frame of the animation.

The guest runs in a fresh in-memory machine and needs no disk image.

## Bootable PC-98 floppy

Build the raw 1.23 MiB 2HD floppy image with NASM.

```sh
nasm -DBOOT_FDD=1 -f bin examples/gdc-egc/demo.asm -o /tmp/pc98-gdc-egc-vsync.img
```

Mount the image in **FDD1** in Back Console and press **BOOT**. Press **Space**
to cycle through the display states and enter the animation. In the
animation, the demo draws into the back page, polls bit 5 of port 60h
for the next rising VSYNC edge, and switches the display page at A4h.
Press **Space** again to return to the first screen.

The IPL loads the demo from the next sectors. The raw image has no DOS
filesystem and targets PC-98 models with EGC.
