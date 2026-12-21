"""Configuration management for LootLingo."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any


DEFAULT_CONFIG: dict[str, Any] = {
    "fixed_region": None,  # {"left": int, "top": int, "width": int, "height": int}
    "cursor_box_width": 420,
    "cursor_box_height": 260,
    "auto_interval_ms": 1000,
    "opacity": 0.88,
    "font_size": 13,
    "window_geometry": {
        "x": 80,
        "y": 40,
        "width": 540,
        "height": 235,
    },
    "change_threshold": 0.025,
    "preprocess_ocr": True,
    "in_place_overlay": True,
    "visible_in_screenshots": False,
    "compact_bar": False,
}


def get_app_dir() -> Path:
    """Return directory alongside the executable (PyInstaller) or script."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_resource_path(relative: str) -> Path:
    """Return path to bundled asset (PyInstaller _MEIPASS) or workspace asset."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    candidate = base / relative
    if candidate.exists():
        return candidate
    return get_app_dir() / relative


def get_config_path() -> Path:
    return get_app_dir() / "config.json"


class ConfigManager:
    """Loads, validates, and persists application settings in config.json."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or get_config_path()
        self.data: dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> dict[str, Any]:
        self.data = copy.deepcopy(DEFAULT_CONFIG)
        if not self.path.exists():
            self.save()
            return self.data

        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._merge_defaults(raw)
        except (OSError, json.JSONDecodeError):
            # Keep defaults if config file is unreadable or corrupted
            pass
        return self.data

    def _merge_defaults(self, loaded: dict[str, Any]) -> None:
        for key, default_val in DEFAULT_CONFIG.items():
            if key not in loaded:
                continue
            val = loaded[key]
            if isinstance(default_val, dict) and isinstance(val, dict):
                merged = copy.deepcopy(default_val)
                merged.update(val)
                self.data[key] = merged
            else:
                self.data[key] = val

    def save(self) -> None:
        try:
            self.path.write_text(
                json.dumps(self.data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any, autosave: bool = False) -> None:
        self.data[key] = value
        if autosave:
            self.save()
