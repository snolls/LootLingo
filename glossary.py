"""Editable Dungeon Defenders 2 glossary with longest-first whole-word protection."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Dict, Tuple

from config import get_app_dir


DEFAULT_GLOSSARY: Dict[str, str] = {
    "Ascension": "Ascensión",
    "Shard": "Fragmento",
    "Shards": "Fragmentos",
    "Mod": "Mod",
    "Mods": "Mods",
    "Defense Power": "Poder de Defensa",
    "Defense Health": "Salud de Defensa",
    "Defense Crit": "Crítico de Defensa",
    "Defense Rate": "Velocidad de Defensa",
    "Defense Range": "Alcance de Defensa",
    "Hero Health": "Salud del Héroe",
    "Hero Damage": "Daño del Héroe",
    "Ability Power": "Poder de Habilidad",
    "Chaos": "Caos",
    "Onslaught": "Asalto (Onslaught)",
    "Mastery": "Maestría",
    "Prime": "Prime",
    "Gilded": "Dorado (Gilded)",
    "Pet": "Mascota",
    "Medallion": "Medallón",
    "Totem": "Tótem",
    "Mark": "Marca",
    "Orb": "Orbe",
    "Tower": "Torre",
    "Aura": "Aura",
    "Trap": "Trampa",
    "Node": "Nodo",
    "Mana": "Maná",
    "Defender Medals": "Medallas de Defensor",
    "Gold": "Oro",
    "Shiny": "Brillante (Shiny)",
}

_PLACEHOLDER_RESTORE_RE = re.compile(
    r"_\s*_\s*TERM\s*_\s*(\d+)\s*_\s*_",
    re.IGNORECASE,
)


def get_glossary_path() -> Path:
    return get_app_dir() / "glossary.json"


class GlossaryManager:
    """Manages glossary.json and placeholder-based term protection."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or get_glossary_path()
        self._lock = threading.RLock()
        self._entries: Dict[str, str] = {}
        self._lookup_lower: Dict[str, str] = {}
        self._pattern: re.Pattern[str] | None = None
        self.load()

    def load(self) -> Dict[str, str]:
        with self._lock:
            if not self.path.exists():
                self._entries = dict(DEFAULT_GLOSSARY)
                self._save_unlocked()
            else:
                try:
                    raw = json.loads(self.path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        self._entries = {
                            str(k).strip(): str(v).strip()
                            for k, v in raw.items()
                            if str(k).strip()
                        }
                    else:
                        self._entries = dict(DEFAULT_GLOSSARY)
                except (OSError, json.JSONDecodeError):
                    self._entries = dict(DEFAULT_GLOSSARY)
            self._compile_unlocked()
            return dict(self._entries)

    def _save_unlocked(self) -> None:
        self.path.write_text(
            json.dumps(self._entries, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def save(self, entries: Dict[str, str]) -> None:
        with self._lock:
            self._entries = {
                str(k).strip(): str(v).strip()
                for k, v in entries.items()
                if str(k).strip()
            }
            self._save_unlocked()
            self._compile_unlocked()

    def reload(self) -> Dict[str, str]:
        return self.load()

    def get_entries(self) -> Dict[str, str]:
        with self._lock:
            return dict(self._entries)

    def _compile_unlocked(self) -> None:
        self._lookup_lower = {k.lower(): v for k, v in self._entries.items()}
        if not self._entries:
            self._pattern = None
            return
        # Prioritize longer phrases first so "Defense Power" matches before "Defense"
        sorted_terms = sorted(self._entries.keys(), key=len, reverse=True)
        escaped = [re.escape(term) for term in sorted_terms]
        # Whole-word boundaries using \w checks (works with multi-word phrases & accents)
        self._pattern = re.compile(
            r"(?<!\w)(?:" + "|".join(escaped) + r")(?!\w)",
            re.IGNORECASE,
        )

    def protect_terms(self, text: str) -> Tuple[str, Dict[str, str]]:
        """Replace glossary matches with neutral placeholders (__TERM_0__, ...)."""
        with self._lock:
            if not text or self._pattern is None:
                return text, {}

            mapping: Dict[str, str] = {}
            counter = 0

            def _replace(match: re.Match[str]) -> str:
                nonlocal counter
                matched_lower = match.group(0).lower()
                target_term = self._lookup_lower.get(matched_lower, match.group(0))
                token = f"__TERM_{counter}__"
                mapping[str(counter)] = target_term
                counter += 1
                return token

            protected = self._pattern.sub(_replace, text)
            return protected, mapping

    def restore_terms(self, translated_text: str, mapping: Dict[str, str]) -> str:
        """Restore placeholders in translated text to exact glossary Spanish terms."""
        if not translated_text or not mapping:
            return translated_text

        def _restore(match: re.Match[str]) -> str:
            idx = match.group(1)
            return mapping.get(idx, match.group(0))

        return _PLACEHOLDER_RESTORE_RE.sub(_restore, translated_text)
