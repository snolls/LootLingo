"""Fast screen capture (mss), image preprocessing, change detection, and Windows OCR."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import cv2
import mss
import numpy as np

_REPEATED_CHAR_RE = re.compile(r"([a-zA-Z])\1{3,}")
_NON_ASCII_RE = re.compile(r"[^\x20-\x7E]+")
_SHORT_VALID_WORDS = {
    "all", "pet", "mod", "orb", "bag", "map", "use", "yes", "buy",
    "new", "max", "min", "dps", "exp", "end", "run", "key", "off",
    "add", "set", "top", "low", "win", "hit", "atk", "def", "dmg",
}


@dataclass
class OCRLine:
    """Single recognized text line with physical screen bounding box."""

    text: str
    left: int
    top: int
    width: int
    height: int


def is_valid_english_ocr_line(line: OCRLine) -> bool:
    """Filter out HUD counters, 1-3 char 3D noise, and empty-grid hallucinations."""
    text = line.text.strip()
    if not text:
        return False

    # Reject absurdly tiny or vertical artifact boxes
    if line.height < 11 or line.width < 18:
        return False
    if line.height > line.width * 2.2:
        return False

    letters = [ch for ch in text if "A" <= ch <= "Z" or "a" <= ch <= "z"]
    if len(letters) < 3:
        return False

    non_space = [ch for ch in text if not ch.isspace()]
    if not non_space or (len(letters) / len(non_space)) < 0.52:
        return False

    # Reject repeated-character grid hallucinations like 'oooooooo', 'ooaaaaoo', 'aaaaaaoo'
    if _REPEATED_CHAR_RE.search(text):
        return False
    unique_letters = {ch.lower() for ch in letters}
    if len(letters) >= 5 and len(unique_letters) <= 2:
        return False

    # Require at least one 4+ letter word with a vowel, or a known short game word
    words = re.findall(r"[A-Za-z]+", text)
    has_real_word = any(
        (len(w) >= 4 and any(v in w.lower() for v in "aeiouy"))
        or w.lower() in _SHORT_VALID_WORDS
        for w in words
    )
    if not has_real_word:
        return False

    return True


def clean_english_ocr_text(text: str) -> str:
    """Strip non-ASCII OCR glitches and stray leading/trailing symbols."""
    cleaned = _NON_ASCII_RE.sub(" ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = cleaned.strip(".,;:|•·~_-")
    return cleaned.strip()

# Check Windows Native OCR availability
_WINRT_OCR_AVAILABLE = False
try:
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine as WinOcrEngine
    from winrt.windows.storage.streams import DataWriter

    _WINRT_OCR_AVAILABLE = True
except Exception:
    _WINRT_OCR_AVAILABLE = False


def compute_cursor_region(
    cursor_x: int,
    cursor_y: int,
    box_width: int,
    box_height: int,
    monitors: Optional[List[Dict[str, int]]] = None,
) -> Dict[str, int]:
    """Return a capture rectangle centered on (cursor_x, cursor_y), clamped to monitor bounds.

    `monitors` follows mss format: index 0 is the virtual bounding box, indices 1..N are
    individual physical monitors (or a list of monitor dicts directly).
    """
    box_w = max(40, int(box_width))
    box_h = max(40, int(box_height))

    if monitors is None:
        with mss.mss() as sct:
            monitors = list(sct.monitors)

    if not monitors:
        return {"left": max(0, cursor_x - box_w // 2), "top": max(0, cursor_y - box_h // 2), "width": box_w, "height": box_h}

    # Prefer physical monitors (indices 1..N in mss) when present
    candidates = monitors[1:] if len(monitors) > 1 else monitors

    target_mon: Optional[Dict[str, int]] = None
    for mon in candidates:
        m_left = mon["left"]
        m_top = mon["top"]
        m_right = m_left + mon["width"]
        m_bottom = m_top + mon["height"]
        if m_left <= cursor_x < m_right and m_top <= cursor_y < m_bottom:
            target_mon = mon
            break

    if target_mon is None:
        # Fall back to closest monitor center (handles edge/DPI rounding)
        def _dist_sq(mon: Dict[str, int]) -> int:
            cx = mon["left"] + mon["width"] // 2
            cy = mon["top"] + mon["height"] // 2
            return (cursor_x - cx) ** 2 + (cursor_y - cy) ** 2

        target_mon = min(candidates, key=_dist_sq)

    m_left = int(target_mon["left"])
    m_top = int(target_mon["top"])
    m_width = int(target_mon["width"])
    m_height = int(target_mon["height"])

    width = min(box_w, m_width)
    height = min(box_h, m_height)

    left = int(cursor_x) - width // 2
    top = int(cursor_y) - height // 2

    # Clamp strictly within monitor bounds
    min_left = m_left
    max_left = m_left + m_width - width
    min_top = m_top
    max_top = m_top + m_height - height

    left = max(min_left, min(left, max_left))
    top = max(min_top, min(top, max_top))

    return {"left": left, "top": top, "width": width, "height": height}


def capture_region(region: Dict[str, int]) -> Optional[np.ndarray]:
    """Capture screen region via mss and return BGRA numpy array."""
    if not region or region.get("width", 0) <= 0 or region.get("height", 0) <= 0:
        return None
    mon = {
        "left": int(region["left"]),
        "top": int(region["top"]),
        "width": int(region["width"]),
        "height": int(region["height"]),
    }
    with mss.mss() as sct:
        shot = sct.grab(mon)
        return np.array(shot, dtype=np.uint8)


def compute_change_ratio(
    prev_bgra: Optional[np.ndarray],
    curr_bgra: Optional[np.ndarray],
) -> float:
    """Return fraction [0.0..1.0] of pixels that changed significantly between frames."""
    if curr_bgra is None:
        return 0.0
    if prev_bgra is None or prev_bgra.shape != curr_bgra.shape:
        return 1.0

    prev_small = cv2.resize(cv2.cvtColor(prev_bgra, cv2.COLOR_BGRA2GRAY), (160, 90))
    curr_small = cv2.resize(cv2.cvtColor(curr_bgra, cv2.COLOR_BGRA2GRAY), (160, 90))
    diff = cv2.absdiff(prev_small, curr_small)
    return float(np.count_nonzero(diff > 14)) / float(diff.size)


def has_significant_change(
    prev_bgra: Optional[np.ndarray],
    curr_bgra: Optional[np.ndarray],
    threshold: float = 0.025,
) -> bool:
    """Fast visual diff check to avoid redundant OCR calls in live mode."""
    return compute_change_ratio(prev_bgra, curr_bgra) >= threshold


def preprocess_for_ocr(bgra: np.ndarray, enabled: bool = True) -> Tuple[np.ndarray, float]:
    """Preserve RGB color contrast for Windows OCR; gently upscale small tooltip crops."""
    if not enabled:
        return bgra, 1.0

    h, w = bgra.shape[:2]
    if w < 900 and h < 500:
        upscaled = cv2.resize(bgra, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC)
        return upscaled, 2.0

    # Full-screen / large captures read much more cleanly without destructive grayscale/CLAHE
    return bgra, 1.0


class ScreenOCR:
    """Windows native OCR engine with pytesseract fallback."""

    def __init__(self, lang_tag: str = "en-US") -> None:
        self.lang_tag = lang_tag
        self._engine: Any = None
        self._backend = "none"
        self._init_engine()

    def _init_engine(self) -> None:
        if _WINRT_OCR_AVAILABLE:
            try:
                lang = Language(self.lang_tag)
                if WinOcrEngine.is_language_supported(lang):
                    self._engine = WinOcrEngine.try_create_from_language(lang)
                if self._engine is None:
                    self._engine = WinOcrEngine.try_create_from_user_profile_languages()
                if self._engine is not None:
                    self._backend = "windows_ocr"
                    return
            except Exception:
                self._engine = None

        try:
            import pytesseract  # noqa: F401

            self._backend = "pytesseract"
        except Exception:
            self._backend = "none"

    @property
    def backend_name(self) -> str:
        return self._backend

    def recognize(self, bgra: np.ndarray, preprocess: bool = True) -> str:
        """Extract English text from a captured BGRA image."""
        lines = self.recognize_lines(bgra, region=None, preprocess=preprocess)
        return "\n".join(line.text for line in lines)

    def recognize_lines(
        self,
        bgra: np.ndarray,
        region: Optional[Dict[str, int]] = None,
        preprocess: bool = True,
    ) -> List[OCRLine]:
        """Extract lines with physical screen bounding boxes."""
        if bgra is None or bgra.size == 0:
            return []

        processed, scale = preprocess_for_ocr(bgra, enabled=preprocess)
        origin_x = int(region["left"]) if region else 0
        origin_y = int(region["top"]) if region else 0

        if self._backend == "windows_ocr" and self._engine is not None:
            return self._recognize_winrt_lines(processed, origin_x, origin_y, scale)
        if self._backend == "pytesseract":
            return self._recognize_tesseract_lines(processed, origin_x, origin_y, scale)
        return []

    def _recognize_winrt_lines(
        self,
        bgra: np.ndarray,
        origin_x: int,
        origin_y: int,
        scale: float,
    ) -> List[OCRLine]:
        if not bgra.flags["C_CONTIGUOUS"]:
            bgra = np.ascontiguousarray(bgra)

        height, width = bgra.shape[:2]
        raw_bytes = bgra.tobytes()

        async def _run() -> List[OCRLine]:
            writer = DataWriter()
            writer.write_bytes(raw_bytes)
            buf = writer.detach_buffer()
            bitmap = SoftwareBitmap.create_copy_from_buffer(
                buf,
                BitmapPixelFormat.BGRA8,
                width,
                height,
            )
            result = await self._engine.recognize_async(bitmap)
            out: List[OCRLine] = []
            for line in result.lines:
                words = list(line.words)
                if not words:
                    txt = clean_english_ocr_text(line.text)
                    if txt:
                        candidate = OCRLine(
                            text=txt,
                            left=origin_x,
                            top=origin_y,
                            width=round(width / scale),
                            height=24,
                        )
                        if is_valid_english_ocr_line(candidate):
                            out.append(candidate)
                    continue

                # Split horizontal table cells / tabs when consecutive words have a wide gap
                words.sort(key=lambda w: w.bounding_rect.x)
                groups = [[words[0]]]
                for w in words[1:]:
                    prev_w = groups[-1][-1]
                    prev_right = prev_w.bounding_rect.x + prev_w.bounding_rect.width
                    gap = w.bounding_rect.x - prev_right
                    avg_h = max(prev_w.bounding_rect.height, w.bounding_rect.height, 12.0)
                    if gap > max(26.0 * scale, avg_h * 1.75):
                        groups.append([w])
                    else:
                        groups[-1].append(w)

                for grp in groups:
                    raw_txt = " ".join(w.text for w in grp)
                    txt = clean_english_ocr_text(raw_txt)
                    if not txt:
                        continue
                    xs = [w.bounding_rect.x for w in grp]
                    ys = [w.bounding_rect.y for w in grp]
                    x2s = [w.bounding_rect.x + w.bounding_rect.width for w in grp]
                    y2s = [w.bounding_rect.y + w.bounding_rect.height for w in grp]
                    lx = origin_x + round(min(xs) / scale)
                    ly = origin_y + round(min(ys) / scale)
                    lw = max(12, round((max(x2s) - min(xs)) / scale))
                    lh = max(12, round((max(y2s) - min(ys)) / scale))
                    candidate = OCRLine(text=txt, left=lx, top=ly, width=lw, height=lh)
                    if is_valid_english_ocr_line(candidate):
                        out.append(candidate)
            return out

        try:
            return asyncio.run(_run())
        except RuntimeError:
            loop = asyncio.new_event_loop()
            try:
                return loop.run_until_complete(_run())
            finally:
                loop.close()

    def _recognize_tesseract_lines(
        self,
        bgra: np.ndarray,
        origin_x: int,
        origin_y: int,
        scale: float,
    ) -> List[OCRLine]:
        import pytesseract
        from PIL import Image

        rgb = cv2.cvtColor(bgra, cv2.COLOR_BGRA2RGB)
        img = Image.fromarray(rgb)
        text = pytesseract.image_to_string(img, lang="eng", config="--psm 6").strip()
        if not text:
            return []
        h, w = bgra.shape[:2]
        return [
            OCRLine(
                text=text,
                left=origin_x,
                top=origin_y,
                width=max(20, round(w / scale)),
                height=max(20, round(h / scale)),
            )
        ]
