# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
#
# PyInstaller spec for a Windows pc98-gui executable (one-folder).
# Build the core DLL first (unicorn-harness/core/Makefile.mingw), then:
#
#   python -m PyInstaller unicorn-harness/gui/pc98-gui.spec
#   python unicorn-harness/gui/clear_cfg_flag.py dist-gui/pc98-gui/pc98-gui.exe
#
# The second step is required on Windows: PyInstaller's bootloader has
# Control Flow Guard enabled, which makes Unicorn's longjmp die with
# 0xC0000409 as soon as guest execution starts (e.g. BOOT).  See
# clear_cfg_flag.py for details (unicorn#2281, pyinstaller#9352).
#
# The bundle mirrors the layout the GUI resolves when frozen:
# dist/roms and unicorn-harness/core/libunicorn_pc98.dll sit at the
# bundle root, which back_console finds through sys._MEIPASS.

import os
import sys

GUI_DIR = os.path.dirname(os.path.abspath(SPEC))
ROOT = os.path.dirname(os.path.dirname(GUI_DIR))

IS_MAC = sys.platform == "darwin"
CORE_NAME = "libunicorn_pc98.so" if IS_MAC else "libunicorn_pc98.dll"
CORE_DLL = os.path.join(ROOT, "unicorn-harness", "core", CORE_NAME)
if not os.path.exists(CORE_DLL):
    raise SystemExit(
        f"{CORE_NAME} not found; build it first: "
        + ("make -C unicorn-harness/core libunicorn_pc98.so"
           if IS_MAC else "make -C unicorn-harness/core -f Makefile.mingw"))

# dist/ is a build product and is not in git, so a fresh CI
# checkout has no ROM tree to bundle.  Include it when a local
# build produced it; the GUI starts without ROMs otherwise.
DATAS = []
_ROMS_DIR = os.path.join(ROOT, "dist", "roms")
if os.path.isdir(_ROMS_DIR):
    DATAS.append((_ROMS_DIR, os.path.join("dist", "roms")))

_ASSETS_DIR = os.path.join(GUI_DIR, "assets")
if os.path.isdir(_ASSETS_DIR):
    DATAS.append((_ASSETS_DIR, "assets"))
_ICON_ICO = os.path.join(_ASSETS_DIR, "app_icon.ico")

_FONTS_DIR = os.path.join(GUI_DIR, "fonts")
if os.path.isdir(_FONTS_DIR):
    DATAS.append((_FONTS_DIR, "fonts"))

# The unicorn package loads unicorn.dll out of its own lib/
# directory at import time, and PyInstaller dependency analysis
# cannot resolve it from libunicorn_pc98.dll either, so bundle
# it explicitly at the location the package loader searches.
import importlib.util
_UC_LIB_NAME = "libunicorn.2.dylib" if IS_MAC else "unicorn.dll"
_UC_DLL = os.path.join(
    os.path.dirname(importlib.util.find_spec("unicorn").origin),
    "lib", _UC_LIB_NAME)
if not os.path.exists(_UC_DLL):
    raise SystemExit(f"{_UC_LIB_NAME} not found in the unicorn package")

a = Analysis(
    [os.path.join(GUI_DIR, "back_console.py")],
    pathex=[GUI_DIR],
    binaries=[(CORE_DLL, os.path.join("unicorn-harness", "core")),
              (_UC_DLL, os.path.join("unicorn", "lib"))],
    datas=DATAS,
    hiddenimports=["PySide6.QtMultimedia"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="pc98-gui",
    icon=_ICON_ICO if os.path.isfile(_ICON_ICO) else None,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="pc98-gui",
)
