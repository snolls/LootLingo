"""Fullscreen fixed-region selector and brief capture flash indicator."""

from __future__ import annotations

import ctypes
from typing import Dict, List, Optional, Tuple

from PyQt6.QtCore import QPoint, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QApplication, QWidget

WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE = 0x08000000


def exclude_from_capture(hwnd: int, exclude: bool = True) -> bool:
    """Hide (or show) a window in screen capture (mss/Snipping Tool) while keeping it visible."""
    try:
        flag = WDA_EXCLUDEFROMCAPTURE if exclude else WDA_NONE
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, flag))
    except Exception:
        return False


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def get_physical_cursor_pos() -> Tuple[int, int]:
    """Return cursor coordinates in physical screen pixels (matches mss)."""
    pt = _POINT()
    if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
        return int(pt.x), int(pt.y)
    from PyQt6.QtGui import QCursor

    pos = QCursor.pos()
    return int(pos.x()), int(pos.y())


def _virtual_desktop_logical_rect() -> QRect:
    screens = QApplication.screens()
    if not screens:
        return QRect(0, 0, 1920, 1080)
    rect = QRect(screens[0].geometry())
    for scr in screens[1:]:
        rect = rect.united(scr.geometry())
    return rect


def _physical_region_to_logical_rect(region: Dict[str, int]) -> QRect:
    """Convert a physical pixel mss region dict to Qt logical QRect for display."""
    left = int(region["left"])
    top = int(region["top"])
    width = int(region["width"])
    height = int(region["height"])

    screens = QApplication.screens()
    for scr in screens:
        dpr = scr.devicePixelRatio() or 1.0
        geo = scr.geometry()
        # Approximate physical bounds of this screen
        phys_left = round(geo.x() * dpr)
        phys_top = round(geo.y() * dpr)
        phys_w = round(geo.width() * dpr)
        phys_h = round(geo.height() * dpr)
        cx = left + width // 2
        cy = top + height // 2
        if phys_left <= cx < phys_left + phys_w and phys_top <= cy < phys_top + phys_h:
            lx = geo.x() + round((left - phys_left) / dpr)
            ly = geo.y() + round((top - phys_top) / dpr)
            lw = max(10, round(width / dpr))
            lh = max(10, round(height / dpr))
            return QRect(lx, ly, lw, lh)

    primary = QApplication.primaryScreen()
    dpr = primary.devicePixelRatio() if primary else 1.0
    return QRect(
        round(left / dpr),
        round(top / dpr),
        max(10, round(width / dpr)),
        max(10, round(height / dpr)),
    )


class RegionSelectorOverlay(QWidget):
    """Dims the desktop and lets the user drag-select a fixed capture rectangle."""

    region_selected = pyqtSignal(dict)
    selection_cancelled = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.CrossCursor)

        self._dragging = False
        self._start_local = QPoint()
        self._end_local = QPoint()
        self._start_phys: Tuple[int, int] = (0, 0)
        self._end_phys: Tuple[int, int] = (0, 0)

    def start_selection(self) -> None:
        self._dragging = False
        self._start_local = QPoint()
        self._end_local = QPoint()
        self.setGeometry(_virtual_desktop_logical_rect())
        self.show()
        self.raise_()
        self.activateWindow()
        self.update()

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            self.selection_cancelled.emit()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            pt = event.position().toPoint()
            self._start_local = pt
            self._end_local = pt
            self._start_phys = get_physical_cursor_pos()
            self._end_phys = self._start_phys
            self.update()
        elif event.button() == Qt.MouseButton.RightButton:
            self.hide()
            self.selection_cancelled.emit()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._dragging:
            self._end_local = event.position().toPoint()
            self._end_phys = get_physical_cursor_pos()
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self._end_local = event.position().toPoint()
            self._end_phys = get_physical_cursor_pos()
            self.hide()

            x1, y1 = self._start_phys
            x2, y2 = self._end_phys
            left = min(x1, x2)
            top = min(y1, y2)
            width = abs(x2 - x1)
            height = abs(y2 - y1)

            if width >= 15 and height >= 15:
                self.region_selected.emit(
                    {"left": left, "top": top, "width": width, "height": height}
                )
            else:
                self.selection_cancelled.emit()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        full_path = QPainterPath()
        full_path.addRect(self.rect().toRectF())

        if self._dragging:
            sel_rect = QRect(self._start_local, self._end_local).normalized()
            cut_path = QPainterPath()
            cut_path.addRect(sel_rect.toRectF())
            dim_path = full_path.subtracted(cut_path)
            painter.fillPath(dim_path, QColor(10, 14, 22, 130))

            pen = QPen(QColor(56, 189, 248), 2)
            painter.setPen(pen)
            painter.drawRect(sel_rect)

            phys_w = abs(self._end_phys[0] - self._start_phys[0])
            phys_h = abs(self._end_phys[1] - self._start_phys[1])
            label = f"{phys_w} x {phys_h} px"
            painter.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
            tag_rect = QRect(sel_rect.left(), max(8, sel_rect.top() - 26), 130, 22)
            painter.fillRect(tag_rect, QColor(15, 23, 42, 220))
            painter.setPen(QColor(224, 242, 254))
            painter.drawText(tag_rect, Qt.AlignmentFlag.AlignCenter, label)
        else:
            painter.fillPath(full_path, QColor(10, 14, 22, 130))
            painter.setFont(QFont("Segoe UI", 13, QFont.Weight.DemiBold))
            painter.setPen(QColor(241, 245, 249))
            hint = "Arrastra para seleccionar la zona fija de OCR (ESC para cancelar)"
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, hint)


class CaptureFlashOverlay(QWidget):
    """Brief non-interactive glowing border indicating the captured screen area."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._border_color = QColor(56, 189, 248, 235)
        self._fill_color = QColor(56, 189, 248, 28)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def flash(self, region: Dict[str, int], duration_ms: int = 420) -> None:
        rect = _physical_region_to_logical_rect(region)
        self.setGeometry(rect)
        self.show()
        exclude_from_capture(int(self.winId()))
        self.update()
        self._timer.start(duration_ms)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        inner = self.rect().adjusted(2, 2, -2, -2)
        painter.fillRect(inner, self._fill_color)
        pen = QPen(self._border_color, 3)
        painter.setPen(pen)
        painter.drawRoundedRect(inner, 6, 6)


class InPlaceTranslationOverlay(QWidget):
    """Click-through transparent layer that draws Spanish translations directly over game text."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._items: List[Dict[str, object]] = []
        self._exclude_capture = True

    def set_capture_excluded(self, excluded: bool) -> None:
        self._exclude_capture = bool(excluded)
        if self.isVisible():
            exclude_from_capture(int(self.winId()), exclude=self._exclude_capture)

    def _ensure_click_through_and_excluded(self) -> None:
        hwnd = int(self.winId())
        try:
            user32 = ctypes.windll.user32
            ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ex_style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)
        except Exception:
            pass
        exclude_from_capture(hwnd, exclude=self._exclude_capture)

    def set_items(self, items: List[Dict[str, object]]) -> None:
        self._items = list(items)
        if not self._items:
            self.hide()
            return
        self.setGeometry(_virtual_desktop_logical_rect())
        self.show()
        self.raise_()
        self._ensure_click_through_and_excluded()
        self.update()

    def clear(self) -> None:
        self._items = []
        self.hide()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        if not self._items:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        origin = self.geometry().topLeft()
        bg_color = QColor(12, 18, 30, 232)
        border_color = QColor(56, 189, 248, 130)
        text_color = QColor(248, 250, 252)

        # 1. Convert all items to widget-local rects first so we know neighbor layout
        entries: List[Tuple[str, QRect]] = []
        for item in self._items:
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            logical = _physical_region_to_logical_rect(
                {
                    "left": int(item["left"]),
                    "top": int(item["top"]),
                    "width": int(item["width"]),
                    "height": int(item["height"]),
                }
            )
            local_rect = QRect(logical.topLeft() - origin, logical.size())
            entries.append((text, local_rect))

        # Sort top-to-bottom, left-to-right for deterministic non-overlapping layout
        entries.sort(key=lambda pair: (pair[1].top(), pair[1].left()))

        placed_rects: List[QRect] = []
        pad_x = 4
        pad_y = 1

        for idx, (text, local_rect) in enumerate(entries):
            # 2. Compute max allowed right edge before hitting a horizontal neighbor (tab/column)
            max_right = self.width() - 4
            for j, (_, other) in enumerate(entries):
                if j == idx:
                    continue
                v_overlap = min(local_rect.bottom(), other.bottom()) - max(local_rect.top(), other.top())
                if v_overlap >= -2 and other.left() > local_rect.left() + 4:
                    max_right = min(max_right, other.left() - 4)

            # 3. Compute max allowed bottom edge before hitting a vertical neighbor (table row/button)
            max_bottom = self.height() - 4
            for j, (_, other) in enumerate(entries):
                if j == idx:
                    continue
                h_overlap = min(local_rect.right(), other.right()) - max(local_rect.left(), other.left())
                if h_overlap >= -4 and other.top() > local_rect.top() + 4:
                    max_bottom = min(max_bottom, other.top() - 2)

            left = max(4, local_rect.left() - pad_x)
            top = max(4, local_rect.top() - pad_y)
            avail_w = max(24, max_right - left)
            avail_h = max(12, max_bottom - top)

            # 4. Auto-fit font size inside the available cell height & width
            max_font_px = max(9, min(22, int(min(local_rect.height(), avail_h) * 0.80)))
            font_px = max_font_px
            font = QFont("Segoe UI")
            font.setWeight(QFont.Weight.DemiBold)
            font.setPixelSize(font_px)
            metrics = QFontMetrics(font)

            # Allow modest expansion if there is free space, capped strictly by neighbor boundary
            soft_cap_w = min(avail_w, max(local_rect.width() + 90, int(local_rect.width() * 1.45)))
            while font_px > 9 and (metrics.horizontalAdvance(text) + pad_x * 2 > soft_cap_w or metrics.height() + pad_y * 2 > avail_h):
                font_px -= 1
                font.setPixelSize(font_px)
                metrics = QFontMetrics(font)

            text_w = metrics.horizontalAdvance(text)
            text_h = metrics.height()

            box_w = min(avail_w, max(local_rect.width() + pad_x * 2, text_w + pad_x * 2))
            box_h = min(avail_h, max(local_rect.height() + pad_y * 2, text_h + pad_y * 2))

            draw_rect = QRect(left, top, box_w, box_h)

            # 5. Final collision check against already-placed pills (guarantees zero overlap)
            for prev in placed_rects:
                if draw_rect.intersects(prev):
                    # Prefer trimming horizontally if side-by-side, else vertically
                    if prev.right() >= draw_rect.left() and prev.left() < draw_rect.left():
                        new_left = prev.right() + 3
                        if draw_rect.right() - new_left >= 20:
                            draw_rect.setLeft(new_left)
                    elif prev.bottom() >= draw_rect.top() and prev.top() < draw_rect.top():
                        new_top = prev.bottom() + 2
                        if draw_rect.bottom() - new_top >= 11:
                            draw_rect.setTop(new_top)

            if draw_rect.width() < 16 or draw_rect.height() < 10:
                continue

            # If still intersecting after trim, skip drawing to avoid covering another label
            if any(draw_rect.intersects(prev) for prev in placed_rects):
                continue

            placed_rects.append(draw_rect)

            painter.setBrush(bg_color)
            painter.setPen(QPen(border_color, 1))
            painter.drawRoundedRect(draw_rect, 4, 4)

            inner_rect = draw_rect.adjusted(pad_x, 0, -pad_x, 0)
            painter.setFont(font)
            painter.setPen(text_color)

            # Wrap into 2 lines if tall cell, else elide cleanly so text never overflows
            if text_w > inner_rect.width() and inner_rect.height() >= metrics.height() * 2:
                painter.drawText(
                    inner_rect,
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
                    text,
                )
            else:
                display_text = metrics.elidedText(text, Qt.TextElideMode.ElideRight, max(8, inner_rect.width()))
                painter.drawText(
                    inner_rect,
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                    display_text,
                )
