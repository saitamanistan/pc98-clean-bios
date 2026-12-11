# GNOME BASIC console

This GTK4 application provides an input box for the in-tree BASIC ROM. It
starts `tools/pc98-basic/pc98_basic.py` as a separate process. The SDL
window renders the emulated PC-98 text or graphics VRAM; submitted lines are
sent to the guest as keyboard input followed by Enter, so BASIC output appears
in that SDL window.

## Requirements

- GTK 4 system libraries for the GTK launcher
- The PyGObject Python binding, installed by `uv sync`
- A Python environment with Unicorn, Pygame, and NumPy for the emulator
- A built bank set and a compatible PC-98 font image

On Ubuntu or Debian, install the GTK development dependencies once, then sync
the Python environment:

```sh
sudo apt install libgirepository-2.0-dev gcc libcairo2-dev pkg-config \
  python3-dev gir1.2-gtk-4.0
uv sync
```

PyGObject uses GTK and GObject Introspection native libraries; `uv sync`
installs its Python binding and Pycairo but cannot install those operating
system libraries. The package list above follows the
[PyGObject installation guide](https://pygobject.gnome.org/getting_started.html).

Build the current BIOS and BASIC bank set and font from the repository root:

```sh
make -C src banks
make -C font
```

Launch the input window and SDL display:

```sh
uv run tools/gnome-basic/gnome_basic.py
```

The emulator uses `.venv/bin/python` when present, so the GTK launcher can run
with the system Python while Unicorn, Pygame, and NumPy come from the uv
environment. Set `PC98_UNICORN_PYTHON` to use another emulator Python. The
launcher also accepts `--emulator-python`, `--font`, and `--banks`; `PC98FONT`
supplies the font image, and the defaults are `build/font/pc98font.bin` and
`build/banks`. `tools/gnome-basic/run.sh` uses `python3` for GTK by default;
`PC98_GTK_PYTHON` can select another GTK Python.

Type a printable ASCII BASIC line, such as `PRINT 7/2`, and select **Submit**
or press Enter. Keyboard input can still be entered directly in the SDL
window. The GTK window is a small input panel; rendered guest output stays in
the SDL VRAM display.
