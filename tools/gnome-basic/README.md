# GNOME BASIC console

This GTK4 application provides an input box for the in-tree BASIC ROM. It
starts `tools/unicorn-demo/unicorn_demo.py` as a separate process. The SDL
window renders the emulated PC-98 text or graphics VRAM; submitted lines are
sent to the guest as keyboard input followed by Enter, so BASIC output appears
in that SDL window.

## Requirements

- GTK 4 and PyGObject for the GTK launcher
- A Python environment with Unicorn, Pygame, and NumPy for the emulator
- A built bank set and a compatible PC-98 font image

Build the current BIOS and BASIC bank set from the repository root:

```sh
make -C src banks
```

Launch the input window and SDL display:

```sh
PC98_UNICORN_PYTHON=/path/to/python-with-unicorn-pygame-numpy \
PC98FONT=/path/to/pc98font.bin \
tools/gnome-basic/run.sh
```

The script accepts the same `--emulator-python`, `--font`, and `--banks`
options as the Python launcher. `PC98_GTK_PYTHON` selects the Python with GTK4
(default `python3`), `PC98_UNICORN_PYTHON` selects the emulator Python, and
`PC98FONT` supplies the font image. The bank set defaults to `build/banks`.
The GTK launcher and emulator can use different Python installations.

Type a printable ASCII BASIC line, such as `PRINT 7/2`, and select **Submit**
or press Enter. Keyboard input can still be entered directly in the SDL
window. The GTK window is a small input panel; rendered guest output stays in
the SDL VRAM display.
