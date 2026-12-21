"""English -> Spanish translator with fallback chain and in-memory per-line caching."""

from __future__ import annotations

import threading
from typing import Dict, List

import requests
from deep_translator import GoogleTranslator, MyMemoryTranslator

_GTX_URL = "https://translate.googleapis.com/translate_a/single"


def _normalize_text(text: str) -> str:
    lines = [line.strip() for line in text.splitlines()]
    cleaned = [line for line in lines if line]
    return "\n".join(cleaned)


class TranslationService:
    """Translates English text to Spanish using Google GTX + deep-translator fallbacks."""

    def __init__(self) -> None:
        self._cache: Dict[str, str] = {}
        self._lock = threading.Lock()
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                )
            }
        )
        self._google_dt = GoogleTranslator(source="en", target="es")
        self._mymemory_dt = MyMemoryTranslator(source="en-US", target="es-ES")

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def cache_size(self) -> int:
        with self._lock:
            return len(self._cache)

    def _translate_google_gtx(self, text: str) -> str:
        resp = self._session.get(
            _GTX_URL,
            params={
                "client": "gtx",
                "sl": "en",
                "tl": "es",
                "dt": "t",
                "q": text,
            },
            timeout=6,
        )
        resp.raise_for_status()
        payload = resp.json()
        if not payload or not isinstance(payload, list) or not payload[0]:
            raise RuntimeError("Respuesta vacía de Google GTX")
        parts = [seg[0] for seg in payload[0] if isinstance(seg, list) and seg and seg[0]]
        result = "".join(parts).strip()
        if not result:
            raise RuntimeError("Traducción vacía de Google GTX")
        return result

    def _translate_with_fallbacks(self, text: str) -> str:
        errors = []
        # 1. Google Translate GTX API (avoids translate.google.com/m 429 HTML blocks)
        try:
            return self._translate_google_gtx(text)
        except Exception as exc:
            errors.append(f"GTX: {exc}")

        # 2. deep-translator GoogleTranslator
        try:
            res = self._google_dt.translate(text)
            if res:
                return res
        except Exception as exc:
            errors.append(f"GoogleDT: {exc}")

        # 3. deep-translator MyMemoryTranslator (free fallback if Google rate-limits)
        try:
            chunk = text[:490]
            res = self._mymemory_dt.translate(chunk)
            if res:
                return res
        except Exception as exc:
            errors.append(f"MyMemory: {exc}")

        raise RuntimeError(" | ".join(errors))

    def translate(self, text: str) -> str:
        normalized = _normalize_text(text)
        if not normalized:
            return ""

        with self._lock:
            cached = self._cache.get(normalized)
            if cached is not None:
                return cached

        result = self._translate_with_fallbacks(normalized)
        with self._lock:
            self._cache[normalized] = result
        return result

    def translate_lines(self, lines: List[str]) -> List[str]:
        """Translate a list of OCR lines using per-line cache and batched single request."""
        if not lines:
            return []

        results: List[str] = [""] * len(lines)
        pending_indices: List[int] = []
        pending_originals: List[str] = []

        for idx, raw in enumerate(lines):
            norm = _normalize_text(raw)
            if not norm:
                results[idx] = ""
                continue

            with self._lock:
                cached = self._cache.get(norm)
            if cached is not None:
                results[idx] = cached
                continue

            pending_indices.append(idx)
            pending_originals.append(norm)

        if not pending_indices:
            return results

        if len(pending_originals) == 1:
            translated = self._translate_with_fallbacks(pending_originals[0])
            results[pending_indices[0]] = translated
            with self._lock:
                self._cache[pending_originals[0]] = translated
            return results

        # Batch translate uncached lines separated by blank lines so UI labels don't merge context
        joined = "\n\n".join(pending_originals)
        batch_raw = self._translate_with_fallbacks(joined)
        split_lines = [ln.strip() for ln in batch_raw.splitlines() if ln.strip()]

        if len(split_lines) == len(pending_indices):
            for i, idx in enumerate(pending_indices):
                tr = split_lines[i]
                results[idx] = tr
                with self._lock:
                    self._cache[pending_originals[i]] = tr
        else:
            # Cap individual fallback calls to avoid rate-limit bursts
            for i, idx in enumerate(pending_indices):
                if i >= 8:
                    results[idx] = pending_originals[i]
                    continue
                tr = self._translate_with_fallbacks(pending_originals[i])
                results[idx] = tr
                with self._lock:
                    self._cache[pending_originals[i]] = tr

        return results
