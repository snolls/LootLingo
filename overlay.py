"""Floating dark-glass overlay (preview-matched), settings dialog, and update dialog."""

from __future__ import annotations

import ctypes
from typing import Optional

from PyQt6.QtCore import QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizeGrip,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import ConfigManager, get_resource_path
from region_selector import exclude_from_capture
from updater import APP_VERSION, UpdateInfo

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020

DARK_STYLESHEET = """
QWidget#RootCard {
    background-color: rgba(11, 18, 32, 242);
    border: 1.5px solid rgba(56, 189, 248, 0.60);
    border-radius: 12px;
}
QWidget#TopBar {
    background-color: rgba(15, 23, 42, 235);
    border-top-left-radius: 11px;
    border-top-right-radius: 11px;
    border-bottom: 1px solid rgba(56, 189, 248, 0.25);
}
QWidget#TopBar[compact="true"] {
    border-radius: 11px;
    border-bottom: none;
}
QLabel {
    color: #E2E8F0;
    font-family: "Segoe UI";
}
QLabel#StatusLive {
    color: #4ADE80;
    font-weight: 700;
    font-size: 11px;
    padding: 3px 9px;
    background-color: rgba(34, 197, 94, 0.16);
    border: 1px solid rgba(74, 222, 128, 0.45);
    border-radius: 11px;
}
QLabel#StatusPaused {
    color: #CBD5E1;
    font-weight: 600;
    font-size: 11px;
    padding: 3px 9px;
    background-color: rgba(148, 163, 184, 0.14);
    border: 1px solid rgba(148, 163, 184, 0.30);
    border-radius: 11px;
}
QLabel#ToastLabel {
    color: #F0F9FF;
    background-color: rgba(2, 132, 199, 0.92);
    border-radius: 6px;
    padding: 4px 10px;
    margin: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#GuideLabel {
    color: #94A3B8;
    font-size: 12px;
    padding: 10px 12px;
}
QLabel#HintLabel {
    color: #64748B;
    font-size: 10px;
}
QPushButton {
    background-color: rgba(30, 41, 59, 0.85);
    color: #E2E8F0;
    border: 1px solid rgba(71, 85, 105, 0.65);
    border-radius: 7px;
    padding: 4px 9px;
    font-family: "Segoe UI";
    font-size: 11px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: rgba(51, 65, 85, 0.95);
    border-color: rgba(56, 189, 248, 0.65);
    color: #FFFFFF;
}
QPushButton:pressed {
    background-color: #0F172A;
}
QPushButton:checked {
    background-color: rgba(2, 132, 199, 0.92);
    border-color: #38BDF8;
    color: #FFFFFF;
}
QPushButton#UpdateBtn {
    background-color: rgba(16, 185, 129, 0.22);
    border: 1px solid #34D399;
    color: #6EE7B7;
}
QPushButton#UpdateBtn:hover {
    background-color: rgba(16, 185, 129, 0.40);
    color: #FFFFFF;
}
QPushButton#IconBtn {
    background-color: transparent;
    border: none;
    color: #94A3B8;
    font-weight: bold;
    padding: 3px 6px;
}
QPushButton#IconBtn:hover {
    background-color: rgba(51, 65, 85, 0.8);
    color: #FFFFFF;
}
QPushButton#CloseBtn {
    background-color: transparent;
    border: none;
    color: #94A3B8;
    font-weight: bold;
    padding: 3px 7px;
}
QPushButton#CloseBtn:hover {
    background-color: #DC2626;
    color: #FFFFFF;
}
QTextEdit#TranslationView {
    background-color: transparent;
    color: #F8FAFC;
    border: none;
    padding: 8px 10px;
    selection-background-color: #0284C7;
}
QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: rgba(100, 116, 139, 0.7);
    border-radius: 3px;
    min-height: 20px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""

DIALOG_STYLESHEET = """
QDialog {
    background-color: #0B1220;
    color: #E2E8F0;
    font-family: "Segoe UI";
}
QLabel, QCheckBox {
    color: #E2E8F0;
    font-size: 12px;
}
QLineEdit, QSpinBox, QDoubleSpinBox {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 4px 6px;
}
QPushButton {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #334155;
    border-color: #38BDF8;
}
QPushButton#PrimaryBtn {
    background-color: #0284C7;
    border-color: #38BDF8;
}
QPushButton#PrimaryBtn:hover {
    background-color: #0369A1;
}
QProgressBar {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 6px;
    text-align: center;
    color: #F8FAFC;
    height: 18px;
}
QProgressBar::chunk {
    background-color: #38BDF8;
    border-radius: 5px;
}
"""

SHORTCUT_GUIDE_HTML = (
    "<div style='line-height: 1.55; color: #CBD5E1;'>"
    "<span style='color:#38BDF8; font-weight:700;'>Alt+Q</span> Seleccionar zona fija &nbsp;&nbsp;·&nbsp;&nbsp; "
    "<span style='color:#38BDF8; font-weight:700;'>F9</span> Traducir zona fija<br>"
    "<span style='color:#38BDF8; font-weight:700;'>F8</span> Traducir bajo el cursor (tooltips) &nbsp;&nbsp;·&nbsp;&nbsp; "
    "<span style='color:#38BDF8; font-weight:700;'>F10</span> Modo en vivo<br>"
    "<span style='color:#38BDF8; font-weight:700;'>F11</span> Captura con traducciones &nbsp;&nbsp;·&nbsp;&nbsp; "
    "<span style='color:#38BDF8; font-weight:700;'>Alt+T</span> Ocultar barra &nbsp;&nbsp;·&nbsp;&nbsp; "
    "<span style='color:#38BDF8; font-weight:700;'>Alt+K</span> Traspasar"
    "</div>"
)


class SettingsDialog(QDialog):
    """Settings panel for scan interval, opacity, font size, cursor box, and updates."""

    settings_changed = pyqtSignal()
    request_check_updates = pyqtSignal()

    def __init__(self, config: ConfigManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.config = config
        self.setWindowTitle(f"Ajustes - LootLingo v{APP_VERSION}")
        self.setMinimumWidth(420)
        self.setStyleSheet(DIALOG_STYLESHEET)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)

        self.interval_spin = QDoubleSpinBox()
        self.interval_spin.setRange(0.4, 5.0)
        self.interval_spin.setSingleStep(0.1)
        self.interval_spin.setSuffix(" s")
        self.interval_spin.setValue(float(config.get("auto_interval_ms", 1000)) / 1000.0)
        form.addRow("Intervalo modo en vivo:", self.interval_spin)

        opacity_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(25, 100)
        self.opacity_slider.setValue(int(round(float(config.get("opacity", 0.88)) * 100)))
        self.opacity_val_label = QLabel(f"{self.opacity_slider.value()}%")
        self.opacity_slider.valueChanged.connect(
            lambda v: self.opacity_val_label.setText(f"{v}%")
        )
        opacity_row.addWidget(self.opacity_slider)
        opacity_row.addWidget(self.opacity_val_label)
        form.addRow("Opacidad de la barra:", opacity_row)

        self.font_spin = QSpinBox()
        self.font_spin.setRange(9, 28)
        self.font_spin.setSuffix(" pt")
        self.font_spin.setValue(int(config.get("font_size", 13)))
        form.addRow("Tamaño de fuente:", self.font_spin)

        self.cursor_w_spin = QSpinBox()
        self.cursor_w_spin.setRange(140, 1200)
        self.cursor_w_spin.setSingleStep(20)
        self.cursor_w_spin.setSuffix(" px")
        self.cursor_w_spin.setValue(int(config.get("cursor_box_width", 420)))
        form.addRow("Ancho recuadro cursor (F8):", self.cursor_w_spin)

        self.cursor_h_spin = QSpinBox()
        self.cursor_h_spin.setRange(100, 900)
        self.cursor_h_spin.setSingleStep(20)
        self.cursor_h_spin.setSuffix(" px")
        self.cursor_h_spin.setValue(int(config.get("cursor_box_height", 260)))
        form.addRow("Alto recuadro cursor (F8):", self.cursor_h_spin)

        self.preprocess_check = QCheckBox("Reescalar tooltips pequeños para mejorar OCR")
        self.preprocess_check.setChecked(bool(config.get("preprocess_ocr", True)))
        form.addRow("Preprocesado OCR:", self.preprocess_check)

        self.in_place_check = QCheckBox("Superponer traducción sobre el texto original")
        self.in_place_check.setChecked(bool(config.get("in_place_overlay", True)))
        form.addRow("Modo en pantalla:", self.in_place_check)

        self.screenshot_check = QCheckBox("Permitir capturar traducciones con Win+Shift+S")
        self.screenshot_check.setChecked(bool(config.get("visible_in_screenshots", False)))
        form.addRow("Capturas de pantalla:", self.screenshot_check)

        layout.addLayout(form)

        btn_row = QHBoxLayout()
        update_btn = QPushButton("Buscar actualizaciones")
        update_btn.clicked.connect(self.request_check_updates.emit)
        btn_row.addWidget(update_btn)
        btn_row.addStretch(1)
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Guardar")
        save_btn.setObjectName("PrimaryBtn")
        save_btn.clicked.connect(self._save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

    def _save(self) -> None:
        self.config.set("auto_interval_ms", int(round(self.interval_spin.value() * 1000)))
        self.config.set("opacity", round(self.opacity_slider.value() / 100.0, 2))
        self.config.set("font_size", int(self.font_spin.value()))
        self.config.set("cursor_box_width", int(self.cursor_w_spin.value()))
        self.config.set("cursor_box_height", int(self.cursor_h_spin.value()))
        self.config.set("preprocess_ocr", bool(self.preprocess_check.isChecked()))
        self.config.set("in_place_overlay", bool(self.in_place_check.isChecked()))
        self.config.set("visible_in_screenshots", bool(self.screenshot_check.isChecked()))
        self.config.save()
        self.settings_changed.emit()
        self.accept()


class UpdateDialog(QDialog):
    """Shows available GitHub release details and download progress."""

    request_download = pyqtSignal(object)

    def __init__(self, info: UpdateInfo, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.info = info
        self.setWindowTitle(f"Actualización disponible - LootLingo {info.tag}")
        self.setMinimumSize(440, 280)
        self.setStyleSheet(DIALOG_STYLESHEET)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        header = QLabel(
            f"Nueva versión disponible: <b>{info.tag}</b> (actual: v{APP_VERSION})"
        )
        layout.addWidget(header)

        notes = QTextEdit()
        notes.setReadOnly(True)
        notes.setPlainText(info.notes or "Mejoras y correcciones en esta versión.")
        notes.setStyleSheet(
            "background-color: #1E293B; color: #E2E8F0; border: 1px solid #334155; border-radius: 6px; padding: 6px;"
        )
        layout.addWidget(notes, stretch=1)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.hide()
        layout.addWidget(self.progress)

        self.status_label = QLabel("")
        self.status_label.hide()
        layout.addWidget(self.status_label)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.later_btn = QPushButton("Más tarde")
        self.later_btn.clicked.connect(self.reject)
        self.install_btn = QPushButton("Descargar e instalar")
        self.install_btn.setObjectName("PrimaryBtn")
        self.install_btn.clicked.connect(self._start_download)
        btn_row.addWidget(self.later_btn)
        btn_row.addWidget(self.install_btn)
        layout.addLayout(btn_row)

    def _start_download(self) -> None:
        self.install_btn.setEnabled(False)
        self.later_btn.setEnabled(False)
        self.progress.show()
        self.status_label.setText(f"Descargando {self.info.asset_name}...")
        self.status_label.show()
        self.request_download.emit(self.info)

    def set_progress(self, downloaded: int, total: int) -> None:
        if total > 0:
            pct = min(100, int(downloaded * 100 / total))
            self.progress.setValue(pct)
            mb_done = downloaded / (1024 * 1024)
            mb_tot = total / (1024 * 1024)
            self.status_label.setText(f"Descargando: {mb_done:.1f} / {mb_tot:.1f} MB ({pct}%)")

    def set_error(self, message: str) -> None:
        self.status_label.setText(f"Error: {message}")
        self.install_btn.setEnabled(True)
        self.later_btn.setEnabled(True)


class TranslatorOverlay(QWidget):
    """Frameless, always-on-top, translucent floating control bar + collapsible panel."""

    request_select_region = pyqtSignal()
    request_toggle_live = pyqtSignal()
    request_open_settings = pyqtSignal()
    request_toggle_click_through = pyqtSignal()
    request_toggle_in_place = pyqtSignal(bool)
    request_screenshot = pyqtSignal()
    request_open_update = pyqtSignal()
    request_clear_all = pyqtSignal()
    request_quit = pyqtSignal()

    def __init__(self, config: ConfigManager) -> None:
        super().__init__()
        self.config = config
        self._drag_offset: Optional[QPoint] = None
        self._click_through = False
        self._live_mode = False
        self._compact = bool(self.config.get("compact_bar", False))
        self._expanded_height = max(195, int((self.config.get("window_geometry") or {}).get("height", 235)))

        self.setWindowTitle("LootLingo")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumWidth(520)

        self._build_ui()
        self.apply_config()

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self.toast_label.hide)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.card = QWidget()
        self.card.setObjectName("RootCard")
        self.card.setStyleSheet(DARK_STYLESHEET)
        outer.addWidget(self.card)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        # Sleek floating top pill bar (draggable)
        self.top_bar = QWidget()
        self.top_bar.setObjectName("TopBar")
        self.top_bar.setFixedHeight(42)
        top_layout = QHBoxLayout(self.top_bar)
        top_layout.setContentsMargins(10, 5, 8, 5)
        top_layout.setSpacing(6)

        logo_label = QLabel()
        icon_path = get_resource_path("assets/icon.ico")
        if icon_path.exists():
            pix = QPixmap(str(icon_path)).scaled(
                20,
                20,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            logo_label.setPixmap(pix)
            top_layout.addWidget(logo_label)

        self.status_label = QLabel("● Pausado")
        self.status_label.setObjectName("StatusPaused")
        self.status_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.status_label.setToolTip("Clic o F10 para activar/pausar modo en vivo")
        self.status_label.mousePressEvent = lambda _e: self.request_toggle_live.emit()  # type: ignore[method-assign]
        top_layout.addWidget(self.status_label)

        self.update_btn = QPushButton("↑ Actualizar")
        self.update_btn.setObjectName("UpdateBtn")
        self.update_btn.setToolTip("Nueva versión disponible en GitHub")
        self.update_btn.clicked.connect(self.request_open_update.emit)
        self.update_btn.hide()
        top_layout.addWidget(self.update_btn)

        top_layout.addStretch(1)

        self.region_btn = QPushButton("Zona")
        self.region_btn.setToolTip("Seleccionar zona fija (Alt+Q)")
        self.region_btn.clicked.connect(self.request_select_region.emit)
        top_layout.addWidget(self.region_btn)

        self.in_place_btn = QPushButton("En pantalla")
        self.in_place_btn.setCheckable(True)
        self.in_place_btn.setChecked(bool(self.config.get("in_place_overlay", True)))
        self.in_place_btn.setToolTip("Superponer traducción directamente encima del texto original")
        self.in_place_btn.toggled.connect(self.request_toggle_in_place.emit)
        top_layout.addWidget(self.in_place_btn)

        self.screenshot_btn = QPushButton("Captura")
        self.screenshot_btn.setToolTip("Guardar captura con traducciones y copiar al portapapeles (F11)")
        self.screenshot_btn.clicked.connect(self.request_screenshot.emit)
        top_layout.addWidget(self.screenshot_btn)

        self.settings_btn = QPushButton("Ajustes")
        self.settings_btn.setToolTip("Configurar intervalo, opacidad, fuente y actualizaciones")
        self.settings_btn.clicked.connect(self.request_open_settings.emit)
        top_layout.addWidget(self.settings_btn)

        self.click_through_btn = QPushButton("Traspasar")
        self.click_through_btn.setCheckable(True)
        self.click_through_btn.setToolTip("Modo click-through (Alt+K para activar/desactivar)")
        self.click_through_btn.clicked.connect(self.request_toggle_click_through.emit)
        top_layout.addWidget(self.click_through_btn)

        self.collapse_btn = QPushButton("▲")
        self.collapse_btn.setObjectName("IconBtn")
        self.collapse_btn.setToolTip("Plegar / desplegar panel de texto")
        self.collapse_btn.clicked.connect(self.toggle_compact_mode)
        top_layout.addWidget(self.collapse_btn)

        close_btn = QPushButton("✕")
        close_btn.setObjectName("CloseBtn")
        close_btn.setToolTip("Cerrar aplicación")
        close_btn.clicked.connect(self.request_quit.emit)
        top_layout.addWidget(close_btn)

        card_layout.addWidget(self.top_bar)

        # Temporary toast banner
        self.toast_label = QLabel("")
        self.toast_label.setObjectName("ToastLabel")
        self.toast_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.toast_label.setWordWrap(True)
        self.toast_label.hide()
        card_layout.addWidget(self.toast_label)

        # Collapsible body (guide / translation text + bottom bar)
        self.body_widget = QWidget()
        body_layout = QVBoxLayout(self.body_widget)
        body_layout.setContentsMargins(0, 2, 0, 6)
        body_layout.setSpacing(4)

        self.content_stack = QStackedWidget()

        self.guide_label = QLabel(SHORTCUT_GUIDE_HTML)
        self.guide_label.setObjectName("GuideLabel")
        self.guide_label.setWordWrap(True)
        self.guide_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.content_stack.addWidget(self.guide_label)

        self.text_view = QTextEdit()
        self.text_view.setObjectName("TranslationView")
        self.text_view.setReadOnly(True)
        self.text_view.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.content_stack.addWidget(self.text_view)

        body_layout.addWidget(self.content_stack, stretch=1)

        bottom_row = QHBoxLayout()
        bottom_row.setContentsMargins(10, 0, 6, 0)
        bottom_row.setSpacing(6)

        self.hint_label = QLabel(f"LootLingo v{APP_VERSION}  ·  Alt+T ocultar barra")
        self.hint_label.setObjectName("HintLabel")
        bottom_row.addWidget(self.hint_label, stretch=1)

        copy_btn = QPushButton("Copiar")
        copy_btn.setToolTip("Copiar texto traducido")
        copy_btn.clicked.connect(self.copy_translation)
        bottom_row.addWidget(copy_btn)

        clear_btn = QPushButton("Limpiar")
        clear_btn.setToolTip("Limpiar texto y etiquetas en pantalla")
        clear_btn.clicked.connect(self.clear_translation)
        bottom_row.addWidget(clear_btn)

        grip = QSizeGrip(self)
        grip.setFixedSize(14, 14)
        bottom_row.addWidget(grip, alignment=Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)

        body_layout.addLayout(bottom_row)
        card_layout.addWidget(self.body_widget, stretch=1)

    def _apply_compact_state(self) -> None:
        self.top_bar.setProperty("compact", "true" if self._compact else "false")
        self.top_bar.style().unpolish(self.top_bar)
        self.top_bar.style().polish(self.top_bar)

        if self._compact:
            if self.height() > 60:
                self._expanded_height = self.height()
            self.body_widget.hide()
            self.collapse_btn.setText("▼")
            self.setMinimumHeight(44)
            self.setMaximumHeight(96)
            self.resize(self.width(), 44)
        else:
            self.setMaximumHeight(16777215)
            self.setMinimumHeight(185)
            self.body_widget.show()
            self.collapse_btn.setText("▲")
            self.resize(self.width(), max(195, self._expanded_height))

    def toggle_compact_mode(self) -> None:
        self._compact = not self._compact
        self.config.set("compact_bar", self._compact, autosave=True)
        self._apply_compact_state()

    def set_update_badge(self, tag: Optional[str]) -> None:
        if tag:
            self.update_btn.setText(f"↑ {tag}")
            self.update_btn.show()
        else:
            self.update_btn.hide()

    def apply_config(self) -> None:
        opacity = float(self.config.get("opacity", 0.88))
        self.setWindowOpacity(max(0.25, min(1.0, opacity)))

        font_size = int(self.config.get("font_size", 13))
        font = QFont("Segoe UI", font_size)
        self.text_view.setFont(font)

        if hasattr(self, "in_place_btn"):
            self.in_place_btn.blockSignals(True)
            self.in_place_btn.setChecked(bool(self.config.get("in_place_overlay", True)))
            self.in_place_btn.blockSignals(False)

        if self.isVisible():
            exclude_from_capture(
                int(self.winId()),
                exclude=not bool(self.config.get("visible_in_screenshots", False)),
            )

        geom = self.config.get("window_geometry")
        if isinstance(geom, dict):
            x = int(geom.get("x", 80))
            y = int(geom.get("y", 40))
            w = max(540, int(geom.get("width", 560)))
            h = max(195, int(geom.get("height", 235)))
            self._expanded_height = h
            self.setGeometry(x, y, w, h)

        self._apply_compact_state()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        exclude_from_capture(
            int(self.winId()),
            exclude=not bool(self.config.get("visible_in_screenshots", False)),
        )

    def save_geometry_to_config(self) -> None:
        g = self.geometry()
        saved_h = self._expanded_height if self._compact else max(195, g.height())
        self.config.set(
            "window_geometry",
            {"x": g.x(), "y": g.y(), "width": g.width(), "height": saved_h},
        )
        self.config.set("compact_bar", self._compact)

    def set_live_state(self, is_live: bool) -> None:
        self._live_mode = is_live
        if is_live:
            self.status_label.setText("● En vivo")
            self.status_label.setObjectName("StatusLive")
        else:
            self.status_label.setText("● Pausado")
            self.status_label.setObjectName("StatusPaused")
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def set_translation(self, text: str) -> None:
        cleaned = text.strip()
        if cleaned:
            self.text_view.setPlainText(cleaned)
            self.content_stack.setCurrentWidget(self.text_view)
        else:
            self.text_view.clear()
            self.content_stack.setCurrentWidget(self.guide_label)

    def clear_translation(self) -> None:
        self.text_view.clear()
        self.content_stack.setCurrentWidget(self.guide_label)
        self.request_clear_all.emit()

    def copy_translation(self) -> None:
        txt = self.text_view.toPlainText().strip()
        if not txt:
            self.show_toast("No hay texto para copiar", 1500)
            return
        QApplication.clipboard().setText(txt)
        self.show_toast("Texto copiado al portapapeles", 1600)

    def show_toast(self, message: str, duration_ms: int = 2200) -> None:
        self.toast_label.setText(message)
        self.toast_label.show()
        if self._compact:
            self.resize(self.width(), 78)
        self._toast_timer.start(duration_ms)
        if self._compact:
            QTimer.singleShot(duration_ms + 30, lambda: self._compact and not self.toast_label.isVisible() and self.resize(self.width(), 44))

    def set_click_through(self, enabled: bool) -> None:
        self._click_through = enabled
        self.click_through_btn.setChecked(enabled)
        hwnd = int(self.winId())
        try:
            user32 = ctypes.windll.user32
            ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if enabled:
                ex_style |= WS_EX_LAYERED | WS_EX_TRANSPARENT
            else:
                ex_style &= ~WS_EX_TRANSPARENT
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)
        except Exception:
            self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, enabled)
            self.show()

        if enabled:
            self.show_toast("Click-through ACTIVO (pulsa Alt+K para desactivar)", 2600)
        else:
            self.show_toast("Click-through desactivado", 1600)

    @property
    def is_click_through(self) -> bool:
        return self._click_through

    # Frameless dragging via top bar
    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            if self.top_bar.geometry().contains(event.position().toPoint()):
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
        super().mouseReleaseEvent(event)
