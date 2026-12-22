"""Archive extraction helpers for mounting FDD/HDD images from ZIP/RAR/LZH."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import zipfile
from typing import Iterable

ARCHIVE_EXTS = (".zip", ".rar", ".lzh")
FDD_IMAGE_EXTS = (".img", ".fdi", ".d88", ".nfd", ".hdm", ".xdf")
HDD_IMAGE_EXTS = (".hdi", ".nhd", ".hdd", ".img")


class ArchiveError(Exception):
    """Base error for archive extraction failures."""


class ArchiveToolError(ArchiveError):
    """Raised when no supported external extractor is available."""


def is_archive(path: str) -> bool:
    """Return True if *path* has a supported archive extension."""
    return os.path.splitext(path)[1].lower() in ARCHIVE_EXTS


def _safe_extract_zip(archive_path: str, dest_dir: str) -> None:
    dest_real = os.path.realpath(dest_dir)
    with zipfile.ZipFile(archive_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            target = os.path.realpath(os.path.join(dest_real, info.filename))
            if not (target == dest_real or target.startswith(dest_real + os.sep)):
                raise ArchiveError(f"Unsafe path in ZIP archive: {info.filename}")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(info, "r") as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)


def _find_tool(names: Iterable[str]) -> str | None:
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


def _run_extractor(cmd: list[str]) -> None:
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise ArchiveError(f"Archive extraction failed ({proc.returncode}): {detail}")


def _extract_with_external_tool(archive_path: str, dest_dir: str, ext: str) -> None:
    seven_zip = _find_tool(("7z", "7zz", "7za"))
    if seven_zip:
        _run_extractor([seven_zip, "x", "-y", f"-o{dest_dir}", archive_path])
        return

    unar = _find_tool(("unar",))
    if unar:
        _run_extractor([unar, "-f", "-o", dest_dir, archive_path])
        return

    if ext == ".rar":
        unrar = _find_tool(("unrar",))
        if unrar:
            _run_extractor([unrar, "x", "-o+", archive_path, dest_dir + os.sep])
            return
        raise ArchiveToolError(
            "No RAR extractor found. Install 7z (p7zip-full / 7zip), unar, or unrar."
        )

    if ext == ".lzh":
        lha = _find_tool(("lha", "lhasa"))
        if lha:
            _run_extractor([lha, f"xw={dest_dir}", archive_path])
            return
        raise ArchiveToolError(
            "No LZH extractor found. Install 7z (p7zip-full / 7zip), unar, or lha."
        )

    raise ArchiveToolError(f"No extractor available for {ext} archives.")


def extract_archive_candidates(
    archive_path: str,
    dest_dir: str,
    allowed_exts: tuple[str, ...],
) -> list[str]:
    """Extract *archive_path* into *dest_dir* and return matching image paths."""
    if not os.path.isfile(archive_path):
        raise ArchiveError(f"Archive not found: {archive_path}")

    ext = os.path.splitext(archive_path)[1].lower()
    if ext == ".zip":
        try:
            _safe_extract_zip(archive_path, dest_dir)
        except (NotImplementedError, RuntimeError, zipfile.BadZipFile) as exc:
            # Fallback to 7z/unar for Deflate64 or encrypted ZIPs if available.
            try:
                _extract_with_external_tool(archive_path, dest_dir, ext)
            except ArchiveToolError:
                raise ArchiveError(f"Failed to extract ZIP archive: {exc}") from exc
    elif ext in (".rar", ".lzh"):
        _extract_with_external_tool(archive_path, dest_dir, ext)
    else:
        raise ArchiveError(f"Unsupported archive format: {ext}")

    matches: list[str] = []
    allowed_lower = {e.lower() for e in allowed_exts}
    for root, _dirs, files in os.walk(dest_dir):
        for fname in files:
            if os.path.splitext(fname)[1].lower() in allowed_lower:
                matches.append(os.path.join(root, fname))
    matches.sort(key=lambda p: os.path.relpath(p, dest_dir).lower())
    return matches


class ArchiveSession:
    """Tracks temporary extraction directories per drive and cleans them up."""

    def __init__(self) -> None:
        self._drive_dirs: dict[int, str] = {}

    def make_drive_dir(self, drive_id: int) -> str:
        self.cleanup_drive(drive_id)
        tmp = tempfile.mkdtemp(prefix=f"pc98_drv{drive_id}_")
        self._drive_dirs[drive_id] = tmp
        return tmp

    def cleanup_drive(self, drive_id: int) -> None:
        tmp = self._drive_dirs.pop(drive_id, None)
        if tmp and os.path.isdir(tmp):
            shutil.rmtree(tmp, ignore_errors=True)

    def cleanup_all(self) -> None:
        for drive_id in list(self._drive_dirs.keys()):
            self.cleanup_drive(drive_id)
