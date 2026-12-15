#!/usr/bin/env python3
"""CLI entry point for `uv run create ...`."""

import argparse
import datetime
import importlib.util
import json
import os
import shutil
import subprocess
import struct
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

DEFAULT_FD98_SOURCE = "/mnt/hgfs/share/fd98_2hd144_20220123/fd98_2hd.img"
DEFAULT_FD98_RELEASES_API = "https://api.github.com/repos/lpproj/fdkernel/releases?per_page=5"
DEFAULT_OUTPUT = "build/freedos98-boot.img"
DEFAULT_HD_OUTPUT = "build/freedos98-hd.hdi"

HIMEM_CANDIDATES = ("HIMEMX.EXE", "HIMEM.EXE", "HIMEM.SYS")
EMM_CANDIDATES = ("JEMM386.EXE", "EMM386.EXE", "EMM386.SYS")

DEFAULT_CACHE_DIR = Path.home() / ".cache" / "pc98-clean-bios" / "packages"

FREE_SOFTWARE_SOURCES: list[dict[str, str]] = [
    {
        "name": "FreeDOS(98)",
        "category": "OS / Boot Image",
        "url": "https://github.com/lpproj/fdkernel/releases",
        "description": "FreeDOS(98) kernel & 2HD boot image (fd98_2hd.img), HIMEMX, JEMM386",
    },
    {
        "name": "FreeCOM DBCS (PC-98)",
        "category": "Command Shell",
        "url": "https://github.com/lpproj/freecom_dbcs2/releases",
        "description": "DBCS-enabled COMMAND.COM for FreeDOS(98)",
    },
    {
        "name": "VZ Editor (Open Source)",
        "category": "Text Editor",
        "url": "https://github.com/vcraftjp/VZEditor",
        "description": "VZ Editor 1.60 PC-98 source & binaries (BSD-3-Clause)",
    },
    {
        "name": "FreeDOS Archive (ibiblio)",
        "category": "DOS Utilities",
        "url": "https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/",
        "description": "Official FreeDOS packages (EDIT, FDAPM, SHSUCDX, UNZIP, etc.)",
    },
    {
        "name": "Vector (PC-98 / DOS)",
        "category": "DOS / PC-98 Archive",
        "url": "https://www.vector.co.jp/vpack/filearea/dos/",
        "description": "Vector DOS software library (FILMTN, FD, LHA, PC-98 utilities)",
    },
    {
        "name": "Mado no Mori (窓の杜)",
        "category": "DOS / PC-98 Archive",
        "url": "https://forest.watch.impress.co.jp/",
        "description": "Classic Japanese freeware/shareware archive",
    },
]

PACKAGE_CATALOG: dict[str, dict[str, str]] = {
    "vz": {
        "description": "VZ Editor - Resident text editor for PC-98 DOS (BSD-3-Clause)",
        "origin": "GitHub (vcraftjp/VZEditor)",
        "env_var": "VZ_PATH",
        "url": "https://github.com/vcraftjp/VZEditor/archive/refs/heads/master.zip",
    },
    "fd": {
        "description": "FD - Classic DOS file & directory utility",
        "origin": "Vector",
        "env_var": "FD_PATH",
        "url": "https://www.vector.co.jp/vpack/filearea/dos/util/file/file/fd_miel.html",
    },
    "filmtn": {
        "description": "FILMTN - Two-pane file manager for PC-98 DOS",
        "origin": "Vector",
        "env_var": "FILMTN_PATH",
        "url": "https://www.vector.co.jp/soft/dos/util/se003594.html",
    },
    "lha": {
        "description": "LHA - LZH archiver/extractor for DOS",
        "origin": "Vector",
        "env_var": "LHA_PATH",
        "url": "https://www.vector.co.jp/soft/dos/util/se002413.html",
    },
    "ng": {
        "description": "Ng (Nihongo MicroGnuEmacs) - Lightweight Japanese Emacs-like editor for PC-98",
        "origin": "Vector",
        "env_var": "NG_PATH",
        "url": "https://www.vector.co.jp/soft/dos/writing/se003263.html",
    },
    "jless": {
        "description": "JLESS - Japanese text pager (less) for PC-98 DOS",
        "origin": "Vector",
        "env_var": "JLESS_PATH",
        "url": "https://www.vector.co.jp/soft/dos/util/se002016.html",
    },
    "fdapm": {
        "description": "FDAPM - FreeDOS power/idle manager (reduces host CPU usage)",
        "origin": "FreeDOS 1.3 (ibiblio)",
        "env_var": "FDAPM_PATH",
        "url": "https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.3/base/fdapm.zip",
    },
    "shsucdx": {
        "description": "SHSUCDX - Lightweight CD-ROM redirector for DOS",
        "origin": "FreeDOS 1.3 (ibiblio)",
        "env_var": "SHSUCDX_PATH",
        "url": "https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.3/base/shsucdx.zip",
    },
    "edit": {
        "description": "EDIT - FreeDOS text editor",
        "origin": "FreeDOS 1.3 (ibiblio)",
        "env_var": "EDIT_PATH",
        "url": "https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.3/base/edit.zip",
    },
    "mem": {
        "description": "MEM - FreeDOS memory status utility",
        "origin": "FreeDOS 1.3 (ibiblio)",
        "env_var": "MEM_PATH",
        "url": "https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.3/base/mem.zip",
    },
    "debug": {
        "description": "DEBUG - FreeDOS 8086/286/386 debugger",
        "origin": "FreeDOS 1.3 (ibiblio)",
        "env_var": "DEBUG_PATH",
        "url": "https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.3/base/debug.zip",
    },
    "tree": {
        "description": "TREE - FreeDOS directory tree viewer",
        "origin": "FreeDOS 1.3 (ibiblio)",
        "env_var": "TREE_PATH",
        "url": "https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.3/base/tree.zip",
    },
    "xcopy": {
        "description": "XCOPY - FreeDOS recursive file copy utility",
        "origin": "FreeDOS 1.3 (ibiblio)",
        "env_var": "XCOPY_PATH",
        "url": "https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.3/base/xcopy.zip",
    },
    "unzip": {
        "description": "UNZIP - Info-ZIP archive extractor for DOS",
        "origin": "FreeDOS 1.3 (ibiblio)",
        "env_var": "UNZIP_PATH",
        "url": "https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.3/archiver/unzip.zip",
    },
    "less": {
        "description": "LESS - Text file pager for DOS",
        "origin": "FreeDOS 1.3 (ibiblio)",
        "env_var": "LESS_PATH",
        "url": "https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/repositories/1.3/unix/less.zip",
    },
}


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _load_make_image():
    make_image_path = _repo_root() / "tests" / "freedos-boot" / "make_image.py"
    spec = importlib.util.spec_from_file_location("freedos_make_image", make_image_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load {make_image_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _try_extract(make_image, src_bytes: bytes, candidates: tuple[str, ...]) -> tuple[str, bytes] | None:
    for name in candidates:
        try:
            return name, make_image.extract(src_bytes, name)
        except SystemExit:
            continue
    return None


def _build_fdconfig(
    *,
    files_count: int,
    buffers_count: int,
    himem_name: str | None,
    emm_name: str | None,
    emm_args: str,
    lastdrive: str | None,
    shell: str | None,
) -> bytes:
    lines = ["REM Generated by pc98-clean-bios create bootdisk freedos."]
    if himem_name:
        lines.append(f"DEVICE={himem_name}")
    if emm_name:
        emm_line = f"DEVICE={emm_name}"
        if emm_args:
            emm_line += f" {emm_args}"
        lines.append(emm_line)
        lines.append("DOS=HIGH,UMB")
    elif himem_name:
        lines.append("DOS=HIGH")
    lines.append(f"FILES={files_count}")
    lines.append(f"BUFFERS={buffers_count}")
    if lastdrive:
        lines.append(f"LASTDRIVE={lastdrive.upper()}")
    if shell:
        lines.append(f"SHELL={shell}")
    return ("\r\n".join(lines) + "\r\n\x1a").encode("ascii")


def _build_autoexec(*, prompt: str | None, path_env: str | None) -> bytes:
    lines = ["@ECHO OFF"]
    if prompt:
        lines.append(f"PROMPT {prompt}")
    if path_env:
        lines.append(f"SET PATH={path_env}")
    return ("\r\n".join(lines) + "\r\n\x1a").encode("ascii")


def _add_tool_path(files: list[tuple[str, bytes]], tool_name: str, path_str: str | None, env_var: str) -> None:
    resolved = path_str or os.environ.get(env_var)
    if not resolved:
        raise FileNotFoundError(
            f"{tool_name} path not specified. Pass --{tool_name.lower()} PATH or set {env_var}."
        )
    p = Path(resolved)
    if p.is_file():
        files.append((p.name.upper(), p.read_bytes()))
    elif p.is_dir():
        entries = sorted(e for e in p.iterdir() if e.is_file())
        if not entries:
            raise FileNotFoundError(f"{tool_name} directory is empty: {p}")
        for entry in entries:
            files.append((entry.name.upper(), entry.read_bytes()))
    else:
        raise FileNotFoundError(f"{tool_name} path not found: {p}")


def _extract_archive(archive_path: Path, dest_dir: Path) -> None:
    suffix = archive_path.suffix.lower()
    if suffix == ".zip":
        with zipfile.ZipFile(archive_path, "r") as zf:
            zf.extractall(dest_dir)
    elif suffix in (".gz", ".tgz", ".tar"):
        with tarfile.open(archive_path, "r:*") as tf:
            tf.extractall(dest_dir)
    elif suffix == ".lzh":
        lha_bin = shutil.which("lha")
        if not lha_bin:
            raise RuntimeError(
                f"Cannot extract {archive_path.name}: 'lha' command not found on host."
            )
        subprocess.run([lha_bin, "xw=" + str(dest_dir), str(archive_path)], check=True)
    else:
        shutil.copy2(archive_path, dest_dir / archive_path.name)


def _install_package_on_the_fly(
    files: list[tuple[str, bytes]],
    pkg_spec: str,
    cache_dir: Path,
) -> None:
    if "=" in pkg_spec:
        pkg_name, url_or_path = pkg_spec.split("=", 1)
        pkg_name = pkg_name.strip().lower()
    else:
        pkg_name = pkg_spec.strip().lower()
        meta = PACKAGE_CATALOG.get(pkg_name)
        if meta is None:
            raise ValueError(
                f"Unknown package '{pkg_name}'. Known packages: {', '.join(PACKAGE_CATALOG)}"
            )
        env_val = os.environ.get(meta["env_var"])
        if env_val:
            _add_tool_path(files, pkg_name.upper(), env_val, meta["env_var"])
            return
        url_or_path = meta["url"]

    if not url_or_path:
        raise FileNotFoundError(
            f"No URL or local path configured for '{pkg_name}'. "
            f"Pass --install {pkg_name}=<URL_OR_PATH> or set {PACKAGE_CATALOG.get(pkg_name, {}).get('env_var', pkg_name.upper() + '_PATH')}."
        )

    local_p = Path(url_or_path)
    if local_p.exists():
        if local_p.is_file() and local_p.suffix.lower() in (".zip", ".lzh", ".tar", ".gz", ".tgz"):
            with tempfile.TemporaryDirectory() as tmp:
                tmp_dir = Path(tmp)
                _extract_archive(local_p, tmp_dir)
                for entry in sorted(tmp_dir.rglob("*")):
                    if entry.is_file():
                        files.append((entry.name.upper(), entry.read_bytes()))
        else:
            _add_tool_path(files, pkg_name.upper(), str(local_p), pkg_name.upper() + "_PATH")
        return

    if urllib.request.urlparse(url_or_path).path.lower().endswith((".html", ".htm")):
        meta_env = PACKAGE_CATALOG.get(pkg_name, {}).get("env_var", pkg_name.upper() + "_PATH")
        raise RuntimeError(
            f"'{pkg_name}' uses an interactive download page ({url_or_path}). "
            f"Download the archive manually and pass --install {pkg_name}=<LOCAL_PATH> or set {meta_env}."
        )

    cache_dir.mkdir(parents=True, exist_ok=True)
    filename = Path(urllib.request.urlparse(url_or_path).path).name or f"{pkg_name}.bin"
    cached_file = cache_dir / f"{pkg_name}-{filename}"
    if not cached_file.is_file():
        req = urllib.request.Request(
            url_or_path,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            cached_file.write_bytes(resp.read())

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        _extract_archive(cached_file, tmp_dir)
        is_freedos_repo = "ibiblio.org" in url_or_path and (tmp_dir / "BIN").is_dir()
        allowed_exts = {".com", ".exe", ".sys", ".def"} if pkg_name == "vz" else (
            {".com", ".exe", ".sys", ".ovl", ".cfg", ".ini", ".hlp"} if is_freedos_repo else None
        )
        for entry in sorted(tmp_dir.rglob("*")):
            if entry.is_file():
                if allowed_exts is not None:
                    if entry.suffix.lower() not in allowed_exts:
                        continue
                    if pkg_name == "vz" and "VZ-PC98" not in entry.parts:
                        continue
                    if is_freedos_repo and "BIN" not in entry.parts:
                        continue
                files.append((entry.name.upper(), entry.read_bytes()))


def _find_img_in_dir(directory: Path) -> Path:
    preferred = directory / "fd98_2hd.img"
    if preferred.is_file():
        return preferred
    for entry in sorted(directory.rglob("*.img")):
        if entry.is_file():
            return entry
    raise FileNotFoundError(f"No .img file found in extracted archive: {directory}")


def _fetch_latest_fd98_url() -> str:
    req = urllib.request.Request(
        DEFAULT_FD98_RELEASES_API,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "pc98-clean-bios"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    releases = data if isinstance(data, list) else [data]
    for release in releases:
        assets = release.get("assets", [])
        for ext in (".zip", ".img", ".lzh", ".tar.gz", ".tgz"):
            for asset in assets:
                url = asset.get("browser_download_url", "")
                if url.lower().endswith(ext):
                    return url
    raise FileNotFoundError(
        f"No downloadable .zip/.img asset found in {DEFAULT_FD98_RELEASES_API}"
    )


def _resolve_source_image(source: str | None, cache_dir: Path) -> Path:
    raw = source or os.environ.get("FD98_SOURCE_IMAGE")
    if not raw:
        default_local = Path(DEFAULT_FD98_SOURCE)
        if default_local.is_file():
            return default_local
        cached_extract = cache_dir / "fd98_latest_extracted"
        if cached_extract.exists():
            try:
                return _find_img_in_dir(cached_extract)
            except FileNotFoundError:
                pass
        raw = _fetch_latest_fd98_url()
    if raw.startswith(("http://", "https://")):
        cache_dir.mkdir(parents=True, exist_ok=True)
        filename = Path(urllib.request.urlparse(raw).path).name or "fd98_source.bin"
        cached_file = cache_dir / filename
        if not cached_file.is_file():
            urllib.request.urlretrieve(raw, cached_file)
        if cached_file.suffix.lower() in (".zip", ".lzh", ".tar", ".gz", ".tgz"):
            extract_dir = cache_dir / f"{cached_file.stem}_extracted"
            if not extract_dir.exists():
                extract_dir.mkdir(parents=True, exist_ok=True)
                _extract_archive(cached_file, extract_dir)
            return _find_img_in_dir(extract_dir)
        return cached_file

    src_path = Path(raw)
    if src_path.is_file() and src_path.suffix.lower() in (".zip", ".lzh", ".tar", ".gz", ".tgz"):
        extract_dir = cache_dir / f"{src_path.stem}_extracted"
        if not extract_dir.exists():
            extract_dir.mkdir(parents=True, exist_ok=True)
            _extract_archive(src_path, extract_dir)
        return _find_img_in_dir(extract_dir)

    if not src_path.is_file():
        raise FileNotFoundError(
            f"FreeDOS(98) source image not found: {src_path}\n"
            "Obtain fd98_2hd.img from the FreeDOS(98) distribution "
            "(https://github.com/lpproj/fdkernel/releases) and pass "
            "--source PATH_OR_URL or set FD98_SOURCE_IMAGE."
        )
    return src_path


def create_freedos_bootdisk(
    source: str | None,
    output: str,
    *,
    himem: bool = False,
    emm: bool = False,
    emm_args: str = "RAM",
    files_count: int = 20,
    buffers_count: int = 6,
    lastdrive: str | None = None,
    shell: str | None = None,
    prompt: str | None = None,
    path_env: str | None = None,
    extra_files: list[str] | None = None,
    fdconfig_path: str | None = None,
    autoexec_path: str | None = None,
    vz: str | None = None,
    fd: str | None = None,
    lha: str | None = None,
    install_packages: list[str] | None = None,
    cache_dir: str | None = None,
) -> Path:
    resolved_cache = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR
    src_path = _resolve_source_image(source, resolved_cache)

    if emm:
        himem = True

    make_image = _load_make_image()
    src_bytes = src_path.read_bytes()
    boot_sector = src_bytes[: make_image.BPS]
    files = [(name, make_image.extract(src_bytes, name)) for name in make_image.WANTED]

    himem_name: str | None = None
    if himem:
        found = _try_extract(make_image, src_bytes, HIMEM_CANDIDATES)
        if found is None:
            raise FileNotFoundError(
                f"HIMEM driver not found in {src_path} (tried {', '.join(HIMEM_CANDIDATES)})"
            )
        himem_name, himem_data = found
        files.append((himem_name, himem_data))

    emm_name: str | None = None
    if emm:
        found = _try_extract(make_image, src_bytes, EMM_CANDIDATES)
        if found is None:
            raise FileNotFoundError(
                f"EMM driver not found in {src_path} (tried {', '.join(EMM_CANDIDATES)})"
            )
        emm_name, emm_data = found
        files.append((emm_name, emm_data))

    if fdconfig_path:
        fdconfig_bytes = Path(fdconfig_path).read_bytes()
    else:
        fdconfig_bytes = _build_fdconfig(
            files_count=files_count,
            buffers_count=buffers_count,
            himem_name=himem_name,
            emm_name=emm_name,
            emm_args=emm_args,
            lastdrive=lastdrive,
            shell=shell,
        )

    if autoexec_path:
        autoexec_bytes = Path(autoexec_path).read_bytes()
    else:
        autoexec_bytes = _build_autoexec(prompt=prompt, path_env=path_env)

    files.append(("FDCONFIG.SYS", fdconfig_bytes))
    files.append(("AUTOEXEC.BAT", autoexec_bytes))

    for extra in extra_files or []:
        p = Path(extra)
        if not p.is_file():
            raise FileNotFoundError(f"Extra file not found: {p}")
        files.append((p.name.upper(), p.read_bytes()))

    if vz is not None:
        _add_tool_path(files, "VZ", vz, "VZ_PATH")
    if fd is not None:
        _add_tool_path(files, "FD", fd, "FD_PATH")
    if lha is not None:
        _add_tool_path(files, "LHA", lha, "LHA_PATH")

    for pkg_spec in install_packages or []:
        _install_package_on_the_fly(files, pkg_spec, resolved_cache)

    img = make_image.build(boot_sector, files)

    out_path = Path(output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(img)
    return out_path


def _format_dos_83(name: str) -> bytes:
    """Format a filename into 11-byte FAT 8.3 uppercase name."""
    stem, _, ext = name.upper().partition(".")
    return (stem[:8].ljust(8) + ext[:3].ljust(3)).encode("ascii", errors="replace")


def _dos_datetime(dt: datetime.datetime | None = None) -> tuple[int, int]:
    """Encode a datetime into FAT (time, date) 16-bit integers."""
    now = dt or datetime.datetime.now()
    if now.year < 1980:
        now = datetime.datetime(1980, 1, 1, 0, 0, 0)
    dos_time = (now.hour << 11) | (now.minute << 5) | (now.second // 2)
    dos_date = ((now.year - 1980) << 9) | (now.month << 5) | now.day
    return dos_time, dos_date


def _pack_dir_entry(
    buf: bytearray,
    offset: int,
    dos_name: bytes,
    attr: int,
    start_cluster: int,
    size: int,
    dos_time: int,
    dos_date: int,
) -> None:
    """Write a 32-byte FAT directory entry with valid timestamps."""
    buf[offset : offset + 32] = b"\x00" * 32
    buf[offset : offset + 11] = dos_name
    buf[offset + 11] = attr
    struct.pack_into("<HHH", buf, offset + 14, dos_time, dos_date, dos_date)
    struct.pack_into("<HHI", buf, offset + 22, dos_time, dos_date, start_cluster)
    struct.pack_into("<I", buf, offset + 28, size)


def _build_hdi_image(
    boot_sector: bytes,
    files: list[tuple[str, bytes]],
    size_mb: int = 20,
) -> bytes:
    """Build an Anex86 .hdi image with a PC-98 partition table and FAT16 partition."""
    sector_size = 512
    spt = 32
    heads = 8
    cyl_bytes = sector_size * spt * heads
    cylinders = max(16, (size_mb * 1024 * 1024) // cyl_bytes)
    total_sectors = cylinders * heads * spt
    total_bytes = total_sectors * sector_size

    header = bytearray(4096)
    struct.pack_into("<IIIIIIII", header, 0, 0, 0, 4096, total_bytes, sector_size, spt, heads, cylinders)

    disk = bytearray(total_bytes)

    # LBA 0: PC-98 IPL1 bootloader + 0x55AA signature (both 0x0FE for PC-98 and 0x1FE for 512B sector)
    ipl1 = bytes.fromhex(
        "eb06909049504c31fa31c08ed0bc007cfb8ec0bd007cb406b080bb0002b9010031d2cd1b7205ea007c0000f4ebfd"
    )
    disk[: len(ipl1)] = ipl1
    disk[0x0FE] = 0x55
    disk[0x0FF] = 0xAA
    disk[0x1FE] = 0x55
    disk[0x1FF] = 0xAA

    # LBA 1: PC-98 partition table (first entry: bootable FAT16 starting at cyl 1)
    part_lba = spt * heads
    part_sectors = total_sectors - part_lba
    p_off = sector_size
    disk[p_off + 0] = 0xA1  # bootable + FAT16 (PC-98 mid)
    disk[p_off + 1] = 0x81  # active + DOS (PC-98 sid)
    disk[p_off + 4] = 0
    disk[p_off + 5] = 0
    struct.pack_into("<H", disk, p_off + 6, 1)  # start cyl 1
    disk[p_off + 8] = 0
    disk[p_off + 9] = 0
    struct.pack_into("<H", disk, p_off + 10, 1)
    disk[p_off + 12] = spt - 1
    disk[p_off + 13] = heads - 1
    struct.pack_into("<H", disk, p_off + 14, cylinders - 1)
    disk[p_off + 16 : p_off + 32] = b"FreeDOS98       "

    # FAT16 partition at part_lba
    spc = 4
    reserved = 1
    num_fats = 2
    root_entries = 512
    root_sectors = (root_entries * 32) // sector_size
    # Estimate sectors_per_fat
    data_clusters_est = (part_sectors - reserved - root_sectors) // spc
    fat_sectors = max(1, ((data_clusters_est + 2) * 2 + sector_size - 1) // sector_size)
    data_start_lba = part_lba + reserved + num_fats * fat_sectors + root_sectors

    # Partition boot sector (FAT16 PBR that relocates to 9000:7C00 and loads KERNEL.SYS to 0060:0000)
    # Source: unicorn-harness/gui/boot/pbr16.asm
    pbr16 = bytes.fromhex(
        "eb229046444f533938202000020401000200020000f80000200008000000000000000000"
        "fa31c08ed8be007cb800908ec089f7b90001fcf3a58ed0bc007cfbea447c00908ed8a11c"
        "7c8b161e7c03060e7c83d200a38f7d8916917d505230e4a0107cf726167c595b01d811ca"
        "a3937d8916957d8b0e117cc1e904890e977d01c883d200a3997d89169b7db800808ec031"
        "dba1937d8b16957de8a9008b0e117c31ff51be847db90b0057f3a65f59740883c720e2ed"
        "f4ebfd268b451ac7069f7dffffbb6000891e9d7d3df8ff7335502d020030ed8a0e0d7cf7"
        "e10306997d13169b7d8e069d7d31db30ed8a0e0d7ce8540030e4a00d7cc1e00501069d7d"
        "58e80900ebc6b380ea000060005351525606bb00808ec389c688e030e43b069f7d7416a3"
        "9f7d03068f7d8b16917d83d20031dbb90100e80f0081e6ff00d1e6268b04075e5a595bc3"
        "5053515255505251f736187c88d131d2f7361a7c88d688ca89c189ddb88006bb0002cd1b"
        "721789eb81c30002595a5805010083d200e2ce5d5a595b58c3f4ebfd4b45524e454c2020"
        "53595300000000000000000000000000000000ffff"
    )
    p_boot = bytearray(pbr16.ljust(sector_size, b"\x00"))
    struct.pack_into("<HBHBHHBHHHII", p_boot, 11, sector_size, spc, reserved, num_fats, root_entries, 0, 0xF8, fat_sectors, spt, heads, part_lba, part_sectors)
    p_boot[0x1FE] = 0x55
    p_boot[0x1FF] = 0xAA
    disk[part_lba * sector_size : (part_lba + 1) * sector_size] = p_boot

    fat = bytearray(fat_sectors * sector_size)
    struct.pack_into("<HH", fat, 0, 0xFFF8, 0xFFFF)

    root_dir = bytearray(root_sectors * sector_size)
    next_cluster = 2
    cluster_size = spc * sector_size
    dos_time, dos_date = _dos_datetime()

    def write_clusters(data: bytes) -> tuple[int, int]:
        nonlocal next_cluster
        n_clusters = max(1, (len(data) + cluster_size - 1) // cluster_size) if data else 0
        start_cluster = next_cluster if n_clusters else 0
        for k in range(n_clusters):
            c = start_cluster + k
            val = 0xFFFF if k == n_clusters - 1 else c + 1
            struct.pack_into("<H", fat, c * 2, val)
            chunk = data[k * cluster_size : (k + 1) * cluster_size]
            lba = data_start_lba + (c - 2) * spc
            off = lba * sector_size
            if off + len(chunk) > len(disk):
                raise ValueError("Files exceed HDI partition capacity")
            disk[off : off + len(chunk)] = chunk
        next_cluster += n_clusters
        return start_cluster, len(data)

    root_idx = 0
    subdirs: dict[str, list[tuple[str, bytes]]] = {}
    for raw_name, data in files:
        norm = raw_name.replace("\\", "/").strip("/")
        if "/" in norm:
            dir_name, base_name = norm.split("/", 1)
            subdirs.setdefault(dir_name.upper(), []).append((base_name, data))
        else:
            if root_idx >= root_entries:
                raise ValueError("Too many files for FAT16 root directory")
            start_cl, fsize = write_clusters(data)
            _pack_dir_entry(root_dir, root_idx * 32, _format_dos_83(norm), 0x20, start_cl, fsize, dos_time, dos_date)
            root_idx += 1

    for dir_name, dir_files in subdirs.items():
        if root_idx >= root_entries:
            raise ValueError("Too many entries for FAT16 root directory")
        # 2 entries for '.' and '..' + len(dir_files)
        total_ents = 2 + len(dir_files)
        dir_clusters = max(1, (total_ents * 32 + cluster_size - 1) // cluster_size)
        dir_buf = bytearray(dir_clusters * cluster_size)
        dir_start_cl = next_cluster
        _pack_dir_entry(dir_buf, 0, b".          ", 0x10, dir_start_cl, 0, dos_time, dos_date)
        _pack_dir_entry(dir_buf, 32, b"..         ", 0x10, 0, 0, dos_time, dos_date)
        # Reserve directory clusters first so file clusters follow sequentially
        for k in range(dir_clusters):
            c = dir_start_cl + k
            val = 0xFFFF if k == dir_clusters - 1 else c + 1
            struct.pack_into("<H", fat, c * 2, val)
        next_cluster += dir_clusters

        for f_idx, (base_name, data) in enumerate(dir_files):
            start_cl, fsize = write_clusters(data)
            _pack_dir_entry(dir_buf, (2 + f_idx) * 32, _format_dos_83(base_name), 0x20, start_cl, fsize, dos_time, dos_date)

        for k in range(dir_clusters):
            c = dir_start_cl + k
            lba = data_start_lba + (c - 2) * spc
            off = lba * sector_size
            if off + cluster_size > len(disk):
                raise ValueError("Directory exceeds HDI partition capacity")
            disk[off : off + cluster_size] = dir_buf[k * cluster_size : (k + 1) * cluster_size]

        _pack_dir_entry(root_dir, root_idx * 32, _format_dos_83(dir_name), 0x10, dir_start_cl, 0, dos_time, dos_date)
        root_idx += 1

    fat1_off = (part_lba + reserved) * sector_size
    fat2_off = fat1_off + fat_sectors * sector_size
    root_off = fat2_off + fat_sectors * sector_size
    disk[fat1_off : fat1_off + len(fat)] = fat
    disk[fat2_off : fat2_off + len(fat)] = fat
    disk[root_off : root_off + len(root_dir)] = root_dir

    return bytes(header) + bytes(disk)


def _resolve_hd_source_image(source: str | None, cache_dir: Path) -> Path:
    raw = source or os.environ.get("FD98_HD_IMAGE") or DEFAULT_FD98_HD_URL
    if raw.startswith(("http://", "https://")):
        cached_extract = cache_dir / "fd98_hd_extracted"
        if cached_extract.exists():
            for entry in sorted(cached_extract.rglob("*.hdi")):
                if entry.is_file():
                    return entry
        cache_dir.mkdir(parents=True, exist_ok=True)
        filename = Path(urllib.request.urlparse(raw).path).name or "fd98_hd.zip"
        cached_file = cache_dir / filename
        if not cached_file.is_file():
            req = urllib.request.Request(raw, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                cached_file.write_bytes(resp.read())
        if cached_file.suffix.lower() == ".hdi":
            return cached_file
        _extract_archive(cached_file, cached_extract)
        for entry in sorted(cached_extract.rglob("*.hdi")):
            if entry.is_file():
                return entry
        raise FileNotFoundError(f"No .hdi file found in extracted archive: {cached_extract}")
    p = Path(raw)
    if not p.is_file():
        raise FileNotFoundError(f"FreeDOS(98) HDI source image not found: {p}")
    return p


def _inject_files_into_hdi(hdi_bytes: bytes, files: list[tuple[str, bytes]]) -> bytes:
    """Inject files into the first FAT16 partition of an existing .hdi image."""
    buf = bytearray(hdi_bytes)
    hdr_size = struct.unpack_from("<I", buf, 8)[0] or 4096
    bps_hdr = struct.unpack_from("<I", buf, 16)[0] or 512

    # Find FAT16 partition boot sector
    part_off = None
    for off in range(hdr_size, min(len(buf), hdr_size + 2048 * bps_hdr), bps_hdr):
        if buf[off + 0x1FE : off + 0x200] == b"\x55\xaa" and b"FAT16" in buf[off + 0x36 : off + 0x3E]:
            part_off = off
            break
    if part_off is None:
        raise ValueError("No FAT16 partition found in HDI image")

    bps = struct.unpack_from("<H", buf, part_off + 11)[0]
    spc = buf[part_off + 13]
    res = struct.unpack_from("<H", buf, part_off + 14)[0]
    nfats = buf[part_off + 16]
    nroot = struct.unpack_from("<H", buf, part_off + 17)[0]
    spf = struct.unpack_from("<H", buf, part_off + 22)[0]

    fat1_off = part_off + res * bps
    fat_bytes_len = spf * bps
    root_off = fat1_off + nfats * fat_bytes_len
    data_off = root_off + nroot * 32
    cluster_size = spc * bps
    max_clusters = min((len(buf) - data_off) // cluster_size + 2, fat_bytes_len // 2)

    def get_fat(c: int) -> int:
        return struct.unpack_from("<H", buf, fat1_off + c * 2)[0]

    def set_fat(c: int, val: int) -> None:
        for f in range(nfats):
            struct.pack_into("<H", buf, fat1_off + f * fat_bytes_len + c * 2, val)

    def free_chain(start_c: int) -> None:
        c = start_c
        while 2 <= c < 0xFFF8:
            nxt = get_fat(c)
            set_fat(c, 0)
            c = nxt

    def alloc_cluster(start_from: int = 2) -> int:
        for c in range(start_from, max_clusters):
            if get_fat(c) == 0:
                return c
        raise ValueError("HDI FAT16 partition is full")

    # Skip base OS files already on the HDI
    skip_names = {"KERNEL.SYS", "COMMAND.COM"}
    for fname, data in files:
        if fname.upper() in skip_names:
            continue
        dos_name = _format_dos_83(fname)
        # Find existing or free root dir entry
        target_idx = None
        free_idx = None
        for i in range(nroot):
            ent_off = root_off + i * 32
            first = buf[ent_off]
            if first == 0x00 or first == 0xE5:
                if free_idx is None:
                    free_idx = i
                if first == 0x00:
                    break
            elif buf[ent_off : ent_off + 11] == dos_name:
                target_idx = i
                old_cl = struct.unpack_from("<H", buf, ent_off + 26)[0]
                if old_cl >= 2:
                    free_chain(old_cl)
                break
        idx = target_idx if target_idx is not None else free_idx
        if idx is None:
            raise ValueError("HDI root directory is full")

        n_cl = max(1, (len(data) + cluster_size - 1) // cluster_size) if data else 0
        start_cl = 0
        prev_cl = None
        search_from = 2
        for k in range(n_cl):
            c = alloc_cluster(search_from)
            search_from = c + 1
            if start_cl == 0:
                start_cl = c
            if prev_cl is not None:
                set_fat(prev_cl, c)
            set_fat(c, 0xFFFF)
            prev_cl = c
            chunk = data[k * cluster_size : (k + 1) * cluster_size]
            c_off = data_off + (c - 2) * cluster_size
            buf[c_off : c_off + len(chunk)] = chunk
            if len(chunk) < cluster_size:
                buf[c_off + len(chunk) : c_off + cluster_size] = b"\x00" * (cluster_size - len(chunk))

        dos_time, dos_date = _dos_datetime()
        ent_off = root_off + idx * 32
        _pack_dir_entry(buf, ent_off, dos_name, 0x20, start_cl, len(data), dos_time, dos_date)

    return bytes(buf)


def create_freedos_boothd(
    source: str | None = None,
    output: str | Path = DEFAULT_HD_OUTPUT,
    *,
    size_mb: int = 20,
    himem: bool = False,
    emm: bool = False,
    emm_args: str = "NOEMS",
    files_count: int = 40,
    buffers_count: int = 20,
    lastdrive: str = "Z",
    shell: str | None = None,
    prompt: str | None = None,
    path_env: str | None = None,
    extra_files: list[str] | None = None,
    fdconfig_path: str | None = None,
    autoexec_path: str | None = None,
    vz: str | None = None,
    fd: str | None = None,
    lha: str | None = None,
    install_packages: list[str] | None = None,
    cache_dir: str | Path | None = None,
) -> Path:
    """Create a bootable FreeDOS(98) .hdi hard disk image."""
    resolved_prompt = "$P$G" if prompt is None else prompt
    resolved_path = "A:\\;A:\\BIN;C:\\" if path_env is None else path_env
    resolved_cache = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR

    with tempfile.TemporaryDirectory() as tmp:
        tmp_img = Path(tmp) / "tmp_boot.img"
        create_freedos_bootdisk(
            source,
            tmp_img,
            himem=himem,
            emm=emm,
            emm_args=emm_args,
            files_count=files_count,
            buffers_count=buffers_count,
            lastdrive=lastdrive,
            shell=shell,
            prompt=resolved_prompt,
            path_env=resolved_path,
            fdconfig_path=fdconfig_path,
            autoexec_path=autoexec_path,
            cache_dir=resolved_cache,
        )
        raw_fd = tmp_img.read_bytes()
        boot_sector = raw_fd[:512]
        files: list[tuple[str, bytes]] = []
        bps = struct.unpack_from("<H", boot_sector, 11)[0] or 512
        spc = boot_sector[13] or 1
        res = struct.unpack_from("<H", boot_sector, 14)[0] or 1
        nfats = boot_sector[16] or 2
        nroot = struct.unpack_from("<H", boot_sector, 17)[0] or 192
        spf = struct.unpack_from("<H", boot_sector, 22)[0] or 1
        fat_off = res * bps
        root_off = (res + nfats * spf) * bps
        data_off = root_off + nroot * 32
        fat_bytes = raw_fd[fat_off : fat_off + spf * bps]
        for i in range(nroot):
            ent = raw_fd[root_off + i * 32 : root_off + (i + 1) * 32]
            if ent[0] in (0x00, 0xE5) or ent[11] & 0x08:
                continue
            name = ent[:8].decode("ascii", errors="replace").strip()
            ext = ent[8:11].decode("ascii", errors="replace").strip()
            fname = f"{name}.{ext}" if ext else name
            cl = struct.unpack_from("<H", ent, 26)[0]
            fsize = struct.unpack_from("<I", ent, 28)[0]
            buf = bytearray()
            while 2 <= cl < 0xFF8 and len(buf) < fsize:
                c_off = data_off + (cl - 2) * spc * bps
                buf.extend(raw_fd[c_off : c_off + spc * bps])
                idx = (cl * 3) // 2
                pair = struct.unpack_from("<H", fat_bytes, idx)[0]
                cl = (pair >> 4) if (cl & 1) else (pair & 0xFFF)
            files.append((fname, bytes(buf[:fsize])))

    tool_files: list[tuple[str, bytes]] = []
    for extra in extra_files or []:
        p = Path(extra)
        if not p.is_file():
            raise FileNotFoundError(f"Extra file not found: {p}")
        tool_files.append((p.name.upper(), p.read_bytes()))
    if vz is not None:
        _add_tool_path(tool_files, "VZ", vz, "VZ_PATH")
    if fd is not None:
        _add_tool_path(tool_files, "FD", fd, "FD_PATH")
    if lha is not None:
        _add_tool_path(tool_files, "LHA", lha, "LHA_PATH")
    for pkg_spec in install_packages or []:
        _install_package_on_the_fly(tool_files, pkg_spec, resolved_cache)

    for tname, tdata in tool_files:
        files.append((f"BIN/{tname}", tdata))

    hdi = _build_hdi_image(boot_sector, files, size_mb=size_mb)
    out_path = Path(output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(hdi)
    return out_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="create",
        description="Create disk images and fixtures for pc98-clean-bios.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    bootdisk = sub.add_parser("bootdisk", help="Create a bootable disk image.")
    bootdisk_sub = bootdisk.add_subparsers(dest="target", required=True)
    freedos_fd = bootdisk_sub.add_parser(
        "freedos", help="Create a minimal FreeDOS(98) 2HD boot floppy image."
    )
    _add_freedos_options(freedos_fd, DEFAULT_OUTPUT)

    boothd = sub.add_parser("boothd", help="Create a bootable hard disk (.hdi) image.")
    boothd_sub = boothd.add_subparsers(dest="target", required=True)
    freedos_hd = boothd_sub.add_parser(
        "freedos", help="Create a bootable FreeDOS(98) .hdi hard disk image."
    )
    _add_freedos_options(freedos_hd, DEFAULT_HD_OUTPUT)
    freedos_hd.add_argument(
        "--size-mb",
        type=int,
        default=20,
        help="Hard disk image size in MiB (default: 20).",
    )
    return parser

def _add_freedos_options(freedos: argparse.ArgumentParser, default_output: str) -> None:
    freedos.add_argument(
        "-s",
        "--source",
        default=None,
        help=f"Path or URL (http/https, .img or .zip/.lzh/.tar.gz) to fd98_2hd.img (default: $FD98_SOURCE_IMAGE or {DEFAULT_FD98_SOURCE})",
    )
    freedos.add_argument(
        "-o",
        "--output",
        default=default_output,
        help=f"Output image path (default: {default_output})",
    )
    freedos.add_argument(
        "--himem",
        action="store_true",
        help="Include HIMEMX.EXE/HIMEM.EXE/HIMEM.SYS from source and enable DOS=HIGH.",
    )
    freedos.add_argument(
        "--emm",
        action="store_true",
        help="Include JEMM386.EXE/EMM386.EXE/EMM386.SYS from source (implies --himem) and enable DOS=HIGH,UMB.",
    )
    freedos.add_argument(
        "--emm-args",
        default="RAM",
        help="Arguments passed to the EMM driver in FDCONFIG.SYS (default: RAM; use '' for none).",
    )
    freedos.add_argument(
        "--files",
        type=int,
        default=20,
        help="FILES= value in FDCONFIG.SYS (default: 20).",
    )
    freedos.add_argument(
        "--buffers",
        type=int,
        default=6,
        help="BUFFERS= value in FDCONFIG.SYS (default: 6).",
    )
    freedos.add_argument(
        "--lastdrive",
        default=None,
        help="LASTDRIVE= value in FDCONFIG.SYS (e.g. Z).",
    )
    freedos.add_argument(
        "--shell",
        default=None,
        help="SHELL= value in FDCONFIG.SYS (e.g. A:\\COMMAND.COM /P /E:512).",
    )
    freedos.add_argument(
        "--prompt",
        default=None,
        help="PROMPT value in AUTOEXEC.BAT (e.g. $P$G).",
    )
    freedos.add_argument(
        "--path",
        dest="path_env",
        default=None,
        help="SET PATH= value in AUTOEXEC.BAT (e.g. A:\\).",
    )
    freedos.add_argument(
        "--extra-file",
        action="append",
        default=[],
        metavar="PATH",
        help="Copy an extra host file into the bootdisk root directory (repeatable).",
    )
    freedos.add_argument(
        "--fdconfig",
        default=None,
        metavar="PATH",
        help="Use a custom FDCONFIG.SYS file instead of generating one.",
    )
    freedos.add_argument(
        "--autoexec",
        default=None,
        metavar="PATH",
        help="Use a custom AUTOEXEC.BAT file instead of generating one.",
    )
    freedos.add_argument(
        "--vz",
        default=None,
        metavar="PATH",
        help="Include VZ editor file or directory (or set VZ_PATH).",
    )
    freedos.add_argument(
        "--fd",
        default=None,
        metavar="PATH",
        help="Include FD filer file or directory (or set FD_PATH).",
    )
    freedos.add_argument(
        "--lha",
        default=None,
        metavar="PATH",
        help="Include LHA archiver file or directory (or set LHA_PATH).",
    )
    freedos.add_argument(
        "--install",
        action="append",
        default=[],
        metavar="PKG[=URL_OR_PATH]",
        help="Install a package on the fly by name (e.g. vz) or name=url/path (repeatable).",
    )
    freedos.add_argument(
        "--cache-dir",
        default=None,
        metavar="DIR",
        help=f"Cache directory for downloaded packages (default: {DEFAULT_CACHE_DIR}).",
    )
    freedos.add_argument(
        "--show-packages",
        action="store_true",
        help="Show available/supported packages and drivers, then exit.",
    )


def show_packages(source: str | None = None) -> None:
    src_path = Path(source or os.environ.get("FD98_SOURCE_IMAGE") or DEFAULT_FD98_SOURCE)
    print("FreeDOS(98) bootdisk packages:")
    print(f"  Source image: {src_path} ({'found' if src_path.is_file() else 'not found'})")

    himem_found: str | None = None
    emm_found: str | None = None
    if src_path.is_file():
        make_image = _load_make_image()
        src_bytes = src_path.read_bytes()
        h = _try_extract(make_image, src_bytes, HIMEM_CANDIDATES)
        if h is not None:
            himem_found = h[0]
        e = _try_extract(make_image, src_bytes, EMM_CANDIDATES)
        if e is not None:
            emm_found = e[0]

    print("  Memory managers (from source image):")
    print(f"    --himem  ({', '.join(HIMEM_CANDIDATES)}) -> {himem_found or 'not found'}")
    print(f"    --emm    ({', '.join(EMM_CANDIDATES)}) -> {emm_found or 'not found'}")
    print("  Curated DOS packages (--install PKG[=URL_OR_PATH]):")
    for name, meta in PACKAGE_CATALOG.items():
        env_var = meta["env_var"]
        val = os.environ.get(env_var)
        status = f"env={val}" if val else (meta["url"] if meta["url"] else "no url")
        print(f"    {name:<9} [{meta['origin']}] {meta['description']} ({env_var}: {status})")
    print("  Free-software sources:")
    for src in FREE_SOFTWARE_SOURCES:
        print(f"    {src['name']} [{src['category']}]")
        print(f"      {src['url']} - {src['description']}")
    print("  Extra files:")
    print("    --extra-file PATH (repeatable)")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command in ("bootdisk", "boothd") and args.target == "freedos":
        if args.show_packages:
            show_packages(args.source)
            return 0
        try:
            common_kwargs = dict(
                himem=args.himem,
                emm=args.emm,
                emm_args=args.emm_args,
                files_count=args.files,
                buffers_count=args.buffers,
                lastdrive=args.lastdrive,
                shell=args.shell,
                prompt=args.prompt,
                path_env=args.path_env,
                extra_files=args.extra_file,
                fdconfig_path=args.fdconfig,
                autoexec_path=args.autoexec,
                vz=args.vz,
                fd=args.fd,
                lha=args.lha,
                install_packages=args.install,
                cache_dir=args.cache_dir,
            )
            if args.command == "boothd":
                out_path = create_freedos_boothd(
                    args.source,
                    args.output,
                    size_mb=args.size_mb,
                    **common_kwargs,
                )
            else:
                out_path = create_freedos_bootdisk(
                    args.source,
                    args.output,
                    **common_kwargs,
                )
        except (FileNotFoundError, ValueError, RuntimeError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(f"Created {out_path} ({out_path.stat().st_size} bytes)")
        return 0

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
