#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Unified build, environment setup, and test runner for pc98-clean-bios.

Uses the Python standard library only so it works on a fresh checkout
before `.venv` exists, across Linux, WSL, and Windows-via-WSL (`wsl make`).
"""

import argparse
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV_DIR = ROOT / ".venv"
VENV_PYTHON = VENV_DIR / "bin" / "python"
VENV_STAMP = VENV_DIR / ".sync-stamp"

APT_BASE_PACKAGES = [
    "build-essential",
    "make",
    "curl",
    "bzip2",
    "pkg-config",
    "python3-dev",
    "libcairo2-dev",
    "libgirepository-2.0-dev",
    "gir1.2-gtk-4.0",
]
APT_IA16_PACKAGES = [
    "gcc-ia16-elf",
    "binutils-ia16-elf",
]


def load_dotenv(env: dict[str, str]) -> None:
    """Load optional repo-root .env without overriding already-set env vars."""
    dotenv = ROOT / ".env"
    if not dotenv.is_file():
        return
    for raw in dotenv.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key and key not in env:
            env[key] = val


def is_wsl() -> bool:
    rel = platform.release().lower()
    return "microsoft" in rel or "wsl" in rel or "WSL_DISTRO_NAME" in os.environ


def is_windows_mount(path: Path) -> bool:
    try:
        resolved = str(path.resolve())
    except OSError:
        resolved = str(path)
    return resolved.startswith("/mnt/") and len(resolved) > 6 and resolved[6] == "/"


def build_env() -> dict[str, str]:
    """Prepare a consistent subprocess environment across Linux and WSL."""
    env = dict(os.environ)
    load_dotenv(env)

    # Project-local toolchain (.tools/): default IA16_BIN / IA16_LIB to the
    # in-repo gcc-ia16 extraction unless the environment already sets them,
    # so a plain `make` uses the dot-directory tools (see
    # tools/setup-dot-tools.sh).
    ia16_root = ROOT / ".tools" / "ia16" / "root"
    if ia16_root.is_dir():
        env.setdefault("IA16_BIN", str(ia16_root / "usr" / "bin"))
        ia16_lib = ia16_root / "usr" / "x86_64-linux-gnu" / "ia16-elf" / "lib"
        if ia16_lib.is_dir():
            env.setdefault("IA16_LIB", str(ia16_lib))

    # Non-login shells (e.g. `wsl make` from Windows) often omit ~/.local/bin.
    extra_bins: list[str] = []
    if env.get("IA16_BIN"):
        extra_bins.append(env["IA16_BIN"])
    home = Path.home()
    for candidate in (
        home / ".local" / "bin",
        home / ".cargo" / "bin",
        ROOT / ".tools" / "ia16" / "root" / "usr" / "bin",
    ):
        if candidate.is_dir():
            extra_bins.append(str(candidate))

    path_parts = env.get("PATH", "").split(os.pathsep) if env.get("PATH") else []
    for entry in reversed(extra_bins):
        if entry not in path_parts:
            path_parts.insert(0, entry)
    env["PATH"] = os.pathsep.join(path_parts)

    # Cross-filesystem hardlinks fail on WSL /mnt/<drive> mounts.
    if "UV_LINK_MODE" not in env and is_windows_mount(ROOT):
        env["UV_LINK_MODE"] = "copy"

    return env


def which(cmd: str, env: dict[str, str]) -> str | None:
    return shutil.which(cmd, path=env.get("PATH"))


def read_os_release() -> dict[str, str]:
    info: dict[str, str] = {}
    path = Path("/etc/os-release")
    if not path.is_file():
        return info
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" not in raw or raw.startswith("#"):
            continue
        k, v = raw.split("=", 1)
        info[k.strip()] = v.strip().strip('"')
    return info


def run_cmd(
    cmd: list[str],
    env: dict[str, str],
    cwd: Path | None = None,
    dry_run: bool = False,
) -> int:
    where = f" (in {cwd.relative_to(ROOT)})" if cwd and cwd != ROOT else ""
    print(f"==> {' '.join(cmd)}{where}", flush=True)
    if dry_run:
        return 0
    proc = subprocess.run(cmd, cwd=str(cwd or ROOT), env=env)
    return proc.returncode


def venv_is_fresh(env: dict[str, str]) -> bool:
    if not VENV_PYTHON.is_file():
        return False
    dep_files = [ROOT / "pyproject.toml", ROOT / "uv.lock", ROOT / ".python-version"]
    ref_mtime = VENV_STAMP.stat().st_mtime if VENV_STAMP.is_file() else VENV_PYTHON.stat().st_mtime
    for dep in dep_files:
        if dep.is_file() and dep.stat().st_mtime > ref_mtime:
            return False
    check = subprocess.run(
        [str(VENV_PYTHON), "-c", "import unicorn"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    return check.returncode == 0


def ensure_venv(env: dict[str, str], force: bool = False, dry_run: bool = False) -> int:
    if not force and venv_is_fresh(env):
        return 0
    uv = which("uv", env)
    if not uv:
        print(
            "error: 'uv' not found. Run 'make setup' (or install uv: "
            "https://docs.astral.sh/uv/getting-started/installation/).",
            file=sys.stderr,
        )
        return 1
    cmd = [uv, "sync"]
    if env.get("UV_LINK_MODE"):
        cmd.append(f"--link-mode={env['UV_LINK_MODE']}")
    rc = run_cmd(cmd, env=env, dry_run=dry_run)
    if rc != 0:
        return rc
    if not dry_run and VENV_DIR.is_dir():
        VENV_STAMP.touch()
    return 0


def check_build_prereqs(env: dict[str, str]) -> list[str]:
    missing: list[str] = []
    for tool in ("make", "ia16-elf-gcc", "ia16-elf-objcopy", "curl", "bzip2", "tar"):
        if not which(tool, env):
            missing.append(tool)
    return missing


def artifacts_ready() -> dict[str, bool]:
    font_ok = (ROOT / "dist" / "font" / "pc98font.bin").is_file()
    banks_ok = all(
        (ROOT / "dist" / "banks" / f"pc98bank{i}.bin").is_file() for i in range(8)
    )
    basic_ok = (
        (ROOT / "bios" / "basic" / "basic_harness.bin").is_file()
        and (ROOT / "bios" / "basic" / "basic_cold.bin").is_file()
        and (ROOT / "bios" / "basic" / "basic_num_ext.bin").is_file()
        and (ROOT / "bios" / "basic" / "basic_kanji_ext.bin").is_file()
    )
    return {"font": font_ok, "banks": banks_ok, "basic": basic_ok}


def cmd_doctor(env: dict[str, str]) -> int:
    os_info = read_os_release()
    distro = os_info.get("PRETTY_NAME") or platform.platform()
    print(f"Environment : {distro}" + (" [WSL]" if is_wsl() else ""))
    print(f"Repository  : {ROOT}" + (" [Windows mount -> UV_LINK_MODE=copy]" if is_windows_mount(ROOT) else ""))
    print("")
    print("Tools:")
    tools = [
        ("make", True),
        ("ia16-elf-gcc", True),
        ("ia16-elf-objcopy", True),
        ("uv", True),
        ("curl", True),
        ("bzip2", True),
        ("pkg-config", False),
    ]
    missing_req = 0
    for name, required in tools:
        found = which(name, env)
        status = "OK" if found else ("MISSING" if required else "optional")
        if required and not found:
            missing_req += 1
        print(f"  {name:<18} {status:<10} {found or ''}")

    print("")
    print("Python environment:")
    if VENV_PYTHON.is_file():
        ver = subprocess.run(
            [str(VENV_PYTHON), "--version"],
            capture_output=True,
            text=True,
            env=env,
        ).stdout.strip()
        fresh = "OK" if venv_is_fresh(env) else "STALE (run 'make build' or 'uv sync')"
        print(f"  .venv              {fresh} ({ver})")
    else:
        print("  .venv              MISSING (auto-created by 'make build' or 'make setup')")

    print("")
    print("Build artifacts:")
    arts = artifacts_ready()
    print(f"  font image         {'OK' if arts['font'] else 'not built'} (dist/font/pc98font.bin)")
    print(f"  BIOS/BASIC banks   {'OK' if arts['banks'] else 'not built'} (dist/banks/pc98bank0-7.bin)")
    print(f"  BASIC harness ROMs {'OK' if arts['basic'] else 'not built'} (bios/basic/basic_harness.bin, ...)")

    print("")
    print("Optional verification environments:")
    for var in ("PC98_QEMU", "PC98_FORK_BUNDLE", "PC98_GENUINE_DIR"):
        val = env.get(var)
        print(f"  {var:<18} {val if val else '(not set - layer skipped)'}")

    if missing_req:
        print("\nRun 'make setup' to install missing tools (Ubuntu/Debian/WSL).")
        return 1
    return 0


def dpkg_installed(pkg: str, env: dict[str, str]) -> bool:
    proc = subprocess.run(
        ["dpkg-query", "-W", "-f=${Status}", pkg],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        env=env,
    )
    return proc.returncode == 0 and "install ok installed" in proc.stdout


def cmd_setup(args: argparse.Namespace, env: dict[str, str]) -> int:
    os_info = read_os_release()
    distro_id = os_info.get("ID", "").lower()
    distro_like = os_info.get("ID_LIKE", "").lower().split()
    is_debian_like = distro_id in ("ubuntu", "debian") or "debian" in distro_like or "ubuntu" in distro_like
    is_ubuntu = distro_id == "ubuntu" or "ubuntu" in distro_like

    sudo = [] if os.geteuid() == 0 else (["sudo"] if which("sudo", env) else [])

    if is_debian_like and which("apt-get", env):
        missing_base = [p for p in APT_BASE_PACKAGES if not dpkg_installed(p, env)]
        missing_ia16 = []
        if not which("ia16-elf-gcc", env):
            missing_ia16 = [p for p in APT_IA16_PACKAGES if not dpkg_installed(p, env)]

        if missing_base or missing_ia16:
            rc = run_cmd(sudo + ["apt-get", "update"], env=env, dry_run=args.dry_run)
            if rc != 0:
                return rc
        if missing_base:
            rc = run_cmd(
                sudo + ["apt-get", "install", "-y"] + missing_base,
                env=env,
                dry_run=args.dry_run,
            )
            if rc != 0:
                return rc
        if missing_ia16:
            if is_ubuntu:
                if not which("add-apt-repository", env):
                    rc = run_cmd(
                        sudo + ["apt-get", "install", "-y", "software-properties-common"],
                        env=env,
                        dry_run=args.dry_run,
                    )
                    if rc != 0:
                        return rc
                rc = run_cmd(
                    sudo + ["add-apt-repository", "-y", "ppa:tkchia/build-ia16"],
                    env=env,
                    dry_run=args.dry_run,
                )
                if rc != 0:
                    return rc
                rc = run_cmd(sudo + ["apt-get", "update"], env=env, dry_run=args.dry_run)
                if rc != 0:
                    return rc
                rc = run_cmd(
                    sudo + ["apt-get", "install", "-y"] + missing_ia16,
                    env=env,
                    dry_run=args.dry_run,
                )
                if rc != 0:
                    return rc
            else:
                print(
                    "note: gcc-ia16-elf PPA is Ubuntu-specific; please install ia16-elf-gcc "
                    "per bios/basic/STATUS.md.",
                    file=sys.stderr,
                )
    else:
        missing = check_build_prereqs(env)
        if missing:
            print(
                f"note: automatic OS package install is implemented for Ubuntu/Debian. "
                f"Please install: {', '.join(missing)}",
                file=sys.stderr,
            )

    if not which("uv", env):
        if which("curl", env):
            rc = run_cmd(
                ["sh", "-c", "curl -LsSf https://astral.sh/uv/install.sh | sh"],
                env=env,
                dry_run=args.dry_run,
            )
            if rc != 0:
                return rc
            env = build_env()
        else:
            print("error: curl is required to install uv.", file=sys.stderr)
            return 1

    rc = ensure_venv(env, force=True, dry_run=args.dry_run)
    if rc != 0:
        return rc

    # Project-local tool area (.tools/): gcc-ia16 extraction and the
    # standalone venv-basic, kept inside the project (see
    # tools/setup-dot-tools.sh).
    rc = run_cmd(
        ["sh", str(ROOT / "tools" / "setup-dot-tools.sh")],
        env=env,
        dry_run=args.dry_run,
    )
    if rc != 0:
        return rc

    print("Setup complete. Run 'make' to build or 'make test' to build and test.")
    return 0


def cmd_build(args: argparse.Namespace, env: dict[str, str]) -> int:
    missing = check_build_prereqs(env)
    if missing:
        print(
            f"error: missing required build tool(s): {', '.join(missing)}\n"
            f"Run 'make setup' (Ubuntu/Debian/WSL) or install them first.",
            file=sys.stderr,
        )
        return 1

    targets = (
        [t.strip() for t in args.only.split(",") if t.strip()]
        if args.only
        else ["venv", "font", "banks"]
    )
    t0 = time.monotonic()

    if "venv" in targets and not args.no_venv:
        rc = ensure_venv(env, dry_run=args.dry_run)
        if rc != 0:
            return rc

    if "font" in targets:
        rc = run_cmd(["make", "-C", "bios/font"], env=env, dry_run=args.dry_run)
        if rc != 0:
            return rc

    if "banks" in targets:
        # `bios/src/Makefile` builds bios.bin, invokes `make -C ../basic`, and runs pack.py.
        rc = run_cmd(["make", "-C", "bios/src", "banks"], env=env, dry_run=args.dry_run)
        if rc != 0:
            return rc
    elif "basic" in targets:
        rc = run_cmd(
            ["make", "-C", "bios/basic", "basic_harness.bin", "basic_cold.bin", "basic_kanji_ext.bin", "basic_num_ext.bin"],
            env=env,
            dry_run=args.dry_run,
        )
        if rc != 0:
            return rc

    # Keep a single directory with every loader-ready ROM image. This also
    # runs after partial builds when both font and bank outputs are present.
    bank_dir = ROOT / "dist" / "banks"
    font_dir = ROOT / "dist" / "font"
    rom_dir = ROOT / "dist" / "roms"
    required_images = [
        *(f"pc98bank{i}.bin" for i in range(8)),
        "pc98bios.bin", "pc98itf.bin", "pc98basic.bin", "pc98ide.bin", "BIOS.ROM", "ITF.ROM",
    ]
    if (all((bank_dir / name).is_file() for name in required_images)
            and (font_dir / "pc98font.bin").is_file()
            and (font_dir / "font.rom").is_file()):
        images = [(bank_dir / name) for name in required_images]
        images += [font_dir / "pc98font.bin", font_dir / "font.rom"]
        rom_dir.mkdir(parents=True, exist_ok=True)
        for old in list(rom_dir.glob("*.bin")) + list(rom_dir.glob("*.ROM")) + list(rom_dir.glob("*.rom")):
            old.unlink()
        for image in images:
            shutil.copy2(image, rom_dir / image.name)
        print(f"ROM images collected in {rom_dir.relative_to(ROOT)}/")

    elapsed = time.monotonic() - t0
    print(f"Build complete in {elapsed:.1f}s.", flush=True)
    return 0


def cmd_test(args: argparse.Namespace, env: dict[str, str]) -> int:
    if not args.no_build:
        arts = artifacts_ready()
        need_build = args.rebuild or not all(arts.values()) or not venv_is_fresh(env)
        if need_build:
            build_args = argparse.Namespace(only=None, no_venv=False, dry_run=False)
            rc = cmd_build(build_args, env)
            if rc != 0:
                return rc
    else:
        rc = ensure_venv(env)
        if rc != 0:
            return rc

    python = str(VENV_PYTHON) if VENV_PYTHON.is_file() else sys.executable
    cmd = [python, str(ROOT / "tests" / "run_tests.py")]
    if args.jobs is not None:
        cmd += ["--jobs", str(args.jobs)]
    cmd += args.extra
    return run_cmd(cmd, env=env)


def cmd_clean(args: argparse.Namespace, env: dict[str, str]) -> int:
    for sub in ("bios/font", "bios/src", "bios/basic"):
        rc = run_cmd(["make", "-C", sub, "clean"], env=env)
        if rc != 0:
            return rc
    banks_dir = ROOT / "dist" / "banks"
    if banks_dir.exists():
        print(f"==> rm -rf {banks_dir.relative_to(ROOT)}", flush=True)
        shutil.rmtree(banks_dir)
    if args.all:
        for extra in (VENV_DIR, ROOT / "bios" / "font" / "vendor", ROOT / "build", ROOT / "dist"):
            if extra.exists():
                print(f"==> rm -rf {extra.relative_to(ROOT)}", flush=True)
                shutil.rmtree(extra)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="tools/dev.py",
        description="Unified build, setup, and test runner for pc98-clean-bios.",
    )
    sub = ap.add_subparsers(dest="command")

    sub.add_parser("doctor", help="Check toolchain, Python env, and build artifacts")

    p_setup = sub.add_parser("setup", help="Install missing tools (Ubuntu/Debian/WSL) and sync .venv")
    p_setup.add_argument("--dry-run", action="store_true", help="Print commands without executing")

    p_build = sub.add_parser("build", help="Sync .venv and build font, BIOS, BASIC, and bank images")
    p_build.add_argument("--only", default=None, help="Comma-separated subset: venv,font,banks,basic")
    p_build.add_argument("--no-venv", action="store_true", help="Skip automatic .venv sync")
    p_build.add_argument("--dry-run", action="store_true", help="Print commands without executing")

    p_test = sub.add_parser("test", help="Ensure artifacts are built and run the matrix test suite")
    p_test.add_argument("--no-build", action="store_true", help="Skip automatic build check before tests")
    p_test.add_argument("--rebuild", action="store_true", help="Always run build before tests")
    p_test.add_argument("-j", "--jobs", type=int, default=None, help="Parallel worker count for tests")
    p_test.add_argument("extra", nargs=argparse.REMAINDER, help="Arguments forwarded to tests/run_tests.py")

    p_clean = sub.add_parser("clean", help="Remove build outputs")
    p_clean.add_argument("--all", action="store_true", help="Also remove .venv and downloaded font vendor archive")

    args = ap.parse_args()
    env = build_env()

    cmd = args.command or "build"
    if cmd == "doctor":
        return cmd_doctor(env)
    if cmd == "setup":
        return cmd_setup(args, env)
    if cmd == "build":
        if args.command is None:
            args = argparse.Namespace(only=None, no_venv=False, dry_run=False)
        return cmd_build(args, env)
    if cmd == "test":
        # Strip leading '--' separator if passed via argparse REMAINDER.
        if args.extra and args.extra[0] == "--":
            args.extra = args.extra[1:]
        return cmd_test(args, env)
    if cmd == "clean":
        return cmd_clean(args, env)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
