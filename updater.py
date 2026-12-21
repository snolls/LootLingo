"""GitHub Releases auto-updater for LootLingo."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Tuple

import requests

APP_NAME = "LootLingo"
APP_VERSION = "1.2.2"
GITHUB_REPO = "snolls/LootLingo"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO}/releases"


@dataclass
class UpdateInfo:
    version: str
    tag: str
    notes: str
    html_url: str
    download_url: str
    asset_name: str


def parse_version(version_str: str) -> Tuple[int, ...]:
    """Parse semantic version strings like 'v1.2.3' into integer tuples."""
    cleaned = version_str.strip().lstrip("vV")
    nums = [int(p) for p in re.findall(r"\d+", cleaned)]
    return tuple(nums) if nums else (0,)


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    return parse_version(latest) > parse_version(current)


def check_for_updates(timeout: int = 8) -> Optional[UpdateInfo]:
    """Query GitHub latest release and return UpdateInfo if a newer version exists."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{APP_NAME}/{APP_VERSION}",
        "Cache-Control": "no-cache",
    }
    resp = requests.get(RELEASES_API_URL, headers=headers, timeout=timeout)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    data = resp.json()

    tag = str(data.get("tag_name", "")).strip()
    if not tag or not is_newer_version(tag, APP_VERSION):
        return None

    assets = data.get("assets") or []
    download_url = ""
    asset_name = ""

    # Prefer Windows installer (-Setup.exe) for clean in-place upgrade
    for asset in assets:
        name = str(asset.get("name", ""))
        if name.lower().endswith("setup.exe"):
            download_url = str(asset.get("browser_download_url", ""))
            asset_name = name
            break

    # Fallback to standalone exe
    if not download_url:
        for asset in assets:
            name = str(asset.get("name", ""))
            if name.lower().endswith(".exe"):
                download_url = str(asset.get("browser_download_url", ""))
                asset_name = name
                break

    if not download_url:
        return None

    return UpdateInfo(
        version=tag.lstrip("vV"),
        tag=tag,
        notes=str(data.get("body", "") or "").strip(),
        html_url=str(data.get("html_url", RELEASES_PAGE_URL)),
        download_url=download_url,
        asset_name=asset_name,
    )


def download_update(
    info: UpdateInfo,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    timeout: int = 60,
) -> Path:
    """Download the update asset to a temporary directory."""
    dest_dir = Path(tempfile.gettempdir()) / f"{APP_NAME}_update"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_file = dest_dir / info.asset_name

    headers = {"User-Agent": f"{APP_NAME}/{APP_VERSION}"}
    with requests.get(info.download_url, headers=headers, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("content-length", 0))
        downloaded = 0
        with dest_file.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                fh.write(chunk)
                downloaded += len(chunk)
                if progress_cb:
                    progress_cb(downloaded, total)

    return dest_file


def _clean_env_for_child() -> dict[str, str]:
    """Strip PyInstaller _MEI/_PYI env vars so the updated exe never loads a deleted _MEI DLL."""
    env = os.environ.copy()
    for key in list(env.keys()):
        if key.startswith(("_MEI", "_PYI", "PYINSTALLER")) or key in ("TCL_LIBRARY", "TK_LIBRARY"):
            env.pop(key, None)
    if "PATH" in env:
        parts = [p for p in env["PATH"].split(os.pathsep) if "_MEI" not in p]
        env["PATH"] = os.pathsep.join(parts)
    return env


def launch_installer_and_exit(installer_path: Path) -> None:
    """Launch downloaded installer (or swap portable exe) detached from current process."""
    creationflags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    clean_env = _clean_env_for_child()

    if installer_path.name.lower().endswith("setup.exe"):
        subprocess.Popen(
            [
                str(installer_path),
                "/SILENT",
                "/CLOSEAPPLICATIONS",
                "/RESTARTAPPLICATIONS",
            ],
            creationflags=creationflags,
            env=clean_env,
            close_fds=True,
        )
        return

    # Portable exe replacement helper
    if getattr(sys, "frozen", False):
        target_exe = Path(sys.executable).resolve()
        bat_path = installer_path.parent / "apply_update.bat"
        bat_content = (
            "@echo off\n"
            f"timeout /t 2 /nobreak >nul\n"
            f'move /y "{installer_path}" "{target_exe}" >nul\n'
            f'start "" "{target_exe}"\n'
            'del "%~f0"\n'
        )
        bat_path.write_text(bat_content, encoding="utf-8")
        subprocess.Popen(
            ["cmd.exe", "/c", str(bat_path)],
            creationflags=creationflags,
            env=clean_env,
            close_fds=True,
        )
    else:
        os.startfile(str(installer_path))
