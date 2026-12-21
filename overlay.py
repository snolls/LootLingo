"""Floating dark-theme overlay, glossary editor, and settings dialog."""

from __future__ import annotations

import ctypes
from typing import Dict, Optional

from PyQt6.QtCore import QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizeGrip,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import ConfigManager, get_resource_path
from glossary import DEFAULT_GLOSSARY, GlossaryManager
from region_selector import exclude_from_capture
from updater import APP_VERSION, UpdateInfo

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020

DARK_STYLESHEET = """
QWidget#RootCard {
    background-color: #0F172A;
    border: 1px solid #334155;
    border-radius: 10px;
}
QWidget#TopBar {
    background-color: #1E293B;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
    border-bottom: 1px solid #334155;
}
QLabel {
    color: #E2E8F0;
    font-family: "Segoe UI";
}
QLabel#StatusLive {
    color: #4ADE80;
    font-weight: 600;
    font-size: 11px;
    padding: 2px 8px;
    background-color: rgba(34, 197, 94, 0.16);
    border: 1px solid rgba(74, 222, 128, 0.35);
    border-radius: 10px;
}
QLabel#StatusPaused {
    color: #CBD5E1;
    font-weight: 600;
    font-size: 11px;
    padding: 2px 8px;
    background-color: rgba(148, 163, 184, 0.14);
    border: 1px solid rgba(148, 163, 184, 0.30);
    border-radius: 10px;
}
QLabel#ToastLabel {
    color: #E0F2FE;
    background-color: #0284C7;
    border-radius: 6px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#HintLabel {
    color: #94A3B8;
    font-size: 10px;
}
QPushButton {
    background-color: #334155;
    color: #F1F5F9;
    border: 1px solid #475569;
    border-radius: 5px;
    padding: 3px 8px;
    font-family: "Segoe UI";
    font-size: 11px;
}
QPushButton:hover {
    background-color: #475569;
}
QPushButton:pressed {
    background-color: #1E293B;
}
QPushButton:checked {
    background-color: #0284C7;
    border-color: #38BDF8;
    color: #FFFFFF;
}
QPushButton#CloseBtn {
    background-color: transparent;
    border: none;
    color: #94A3B8;
    font-weight: bold;
    padding: 2px 7px;
}
QPushButton#CloseBtn:hover {
    background-color: #DC2626;
    color: #FFFFFF;
}
QTextEdit#TranslationView {
    background-color: transparent;
    color: #F8FAFC;
    border: none;
    padding: 6px;
    selection-background-color: #0284C7;
}
QScrollBar:vertical {
    background: #0F172A;
    width: 8px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #475569;
    border-radius: 4px;
    min-height: 20px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""

DIALOG_STYLESHEET = """
QDialog {
    background-color: #0F172A;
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
    border-radius: 5px;
    padding: 4px 6px;
}
QTableWidget {
    background-color: #1E293B;
    color: #F8FAFC;
    gridline-color: #334155;
    border: 1px solid #334155;
    border-radius: 6px;
    selection-background-color: #0369A1;
}
QHeaderView::section {
    background-color: #0F172A;
    color: #94A3B8;
    padding: 6px;
    border: none;
    border-bottom: 1px solid #334155;
    font-weight: 600;
}
QPushButton {
    background-color: #334155;
    color: #F8FAFC;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 12px;
}
QPushButton:hover {
    background-color: #475569;
}
QPushButton#PrimaryBtn {
    background-color: #0284C7;
    border-color: #38BDF8;
    font-weight: 600;
}
QPushButton#PrimaryBtn:hover {
    background-color: #0369A1;
}
QPushButton#DangerBtn {
    background-color: #7F1D1D;
    border-color: #B91C1C;
}
QPushButton#DangerBtn:hover {
    background-color: #991B1B;
}
"""


class GlossaryDialog(QDialog):
    """Table editor for glossary.json (English | Spanish) with live reload."""

    glossary_saved = pyqtSignal()

    def __init__(self, glossary: GlossaryManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.glossary = glossary
        self.setWindowTitle("Glosario - Dungeon Defenders 2")
        self.setMinimumSize(540, 440)
        self.setStyleSheet(DIALOG_STYLESHEET)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filtrar términos...")
        self.search_input.textChanged.connect(self._filter_rows)
        layout.addWidget(self.search_input)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Inglés", "Español"])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table)

        btn_row = QHBoxLayout()
        add_btn = QPushButton("+ Añadir")
        add_btn.clicked.connect(self._add_row)
        del_btn = QPushButton("Eliminar")
        del_btn.setObjectName("DangerBtn")
        del_btn.clicked.connect(self._delete_selected)
        reset_btn = QPushButton("Restaurar base")
        reset_btn.clicked.connect(self._restore_defaults)

        save_btn = QPushButton("Guardar")
        save_btn.setObjectName("PrimaryBtn")
        save_btn.clicked.connect(self._save)

        btn_row.addWidget(add_btn)
        btn_row.addWidget(del_btn)
        btn_row.addWidget(reset_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

        self._populate_table(self.glossary.get_entries())

    def _populate_table(self, entries: Dict[str, str]) -> None:
        self.table.setRowCount(0)
        for eng, esp in sorted(entries.items(), key=lambda kv: kv[0].lower()):
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(eng))
            self.table.setItem(row, 1, QTableWidgetItem(esp))

    def _filter_rows(self, text: str) -> None:
        needle = text.strip().lower()
        for row in range(self.table.rowCount()):
            en_item = self.table.item(row, 0)
            es_item = self.table.item(row, 1)
            en_text = en_item.text().lower() if en_item else ""
            es_text = es_item.text().lower() if es_item else ""
            visible = not needle or needle in en_text or needle in es_text
            self.table.setRowHidden(row, not visible)

    def _add_row(self) -> None:
        self.search_input.clear()
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(""))
        self.table.setItem(row, 1, QTableWidgetItem(""))
        self.table.setCurrentCell(row, 0)
        self.table.editItem(self.table.item(row, 0))

    def _delete_selected(self) -> None:
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()}, reverse=True)
        for row in rows:
            self.table.removeRow(row)

    def _restore_defaults(self) -> None:
        reply = QMessageBox.question(
            self,
            "Restaurar glosario base",
            "¿Reemplazar la tabla actual con los términos base de Dungeon Defenders 2?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._populate_table(DEFAULT_GLOSSARY)

    def _save(self) -> None:
        entries: Dict[str, str] = {}
        for row in range(self.table.rowCount()):
            en_item = self.table.item(row, 0)
            es_item = self.table.item(row, 1)
            eng = en_item.text().strip() if en_item else ""
            esp = es_item.text().strip() if es_item else ""
            if eng and esp:
                entries[eng] = esp

        self.glossary.save(entries)
        self.glossary_saved.emit()
        self.accept()


class SettingsDialog(QDialog):
    """Settings panel for scan interval, opacity, font size, cursor box, and updates."""

    settings_changed = pyqtSignal()
    request_check_updates = pyqtSignal()

    def __init__(self, config: ConfigManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.config = config
        self.setWindowTitle(f"Ajustes - TraductDF2 v{APP_VERSION}")
        self.setMinimumWidth(400)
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
        form.addRow("Opacidad del overlay:", opacity_row)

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

        self.preprocess_check = QCheckBox("Mejorar contraste y escalado OCR")
        self.preprocess_check.setChecked(bool(config.get("preprocess_ocr", True)))
        form.addRow("Preprocesado OCR:", self.preprocess_check)

        self.in_place_check = QCheckBox("Superponer traducción sobre el texto original")
        self.in_place_check.setChecked(bool(config.get("in_place_overlay", True)))
        form.addRow("Modo en pantalla:", self.in_place_check)

        self.screenshot_check = QCheckBox("Permitir capturar traducciones en capturas")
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
        self.setWindowTitle(f"Actualización disponible - TraductDF2 {info.tag}")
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
    """Frameless, always-on-top, translucent, draggable & resizable translation overlay."""

    request_select_region = pyqtSignal()
    request_toggle_live = pyqtSignal()
    request_open_glossary = pyqtSignal()
    request_open_settings = pyqtSignal()
    request_toggle_click_through = pyqtSignal()
    request_toggle_in_place = pyqtSignal(bool)
    request_screenshot = pyqtSignal()
    request_clear_all = pyqtSignal()
    request_quit = pyqtSignal()

    def __init__(self, config: ConfigManager) -> None:
        super().__init__()
        self.config = config
        self._drag_offset: Optional[QPoint] = None
        self._click_through = False
        self._live_mode = False

        self.setWindowTitle("TraductDF2")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(360, 150)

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
        card_layout.setContentsMargins(0, 0, 0, 4)
        card_layout.setSpacing(4)

        # Compact top bar (draggable area)
        self.top_bar = QWidget()
        self.top_bar.setObjectName("TopBar")
        self.top_bar.setFixedHeight(36)
        top_layout = QHBoxLayout(self.top_bar)
        top_layout.setContentsMargins(8, 4, 6, 4)
        top_layout.setSpacing(6)

        self.status_label = QLabel("● Pausado")
        self.status_label.setObjectName("StatusPaused")
        self.status_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.status_label.setToolTip("Clic o F10 para activar/pausar modo en vivo")
        self.status_label.mousePressEvent = lambda _e: self.request_toggle_live.emit()  # type: ignore[method-assign]
        top_layout.addWidget(self.status_label)

        top_layout.addStretch(1)

        self.region_btn = QPushButton("Zona")
        self.region_btn.setToolTip("Seleccionar zona fija (Alt+Q)")
        self.region_btn.clicked.connect(self.request_select_region.emit)
        top_layout.addWidget(self.region_btn)

        self.glossary_btn = QPushButton("Glosario")
        self.glossary_btn.setToolTip("Editar glosario de DD2")
        self.glossary_btn.clicked.connect(self.request_open_glossary.emit)
        top_layout.addWidget(self.glossary_btn)

        self.settings_btn = QPushButton("Ajustes")
        self.settings_btn.setToolTip("Configurar intervalo, opacidad, fuente y cursor")
        self.settings_btn.clicked.connect(self.request_open_settings.emit)
        top_layout.addWidget(self.settings_btn)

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

        self.click_through_btn = QPushButton("Traspasar")
        self.click_through_btn.setCheckable(True)
        self.click_through_btn.setToolTip("Modo click-through (Alt+K para activar/desactivar)")
        self.click_through_btn.clicked.connect(self.request_toggle_click_through.emit)
        top_layout.addWidget(self.click_through_btn)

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

        # Translation text area
        self.text_view = QTextEdit()
        self.text_view.setObjectName("TranslationView")
        self.text_view.setReadOnly(True)
        self.text_view.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.text_view.setPlaceholderText(
            "Pulsa Alt+Q para fijar una zona, F9 para traducir zona fija, "
            "F8 para traducir bajo el cursor o F10 para modo en vivo."
        )
        card_layout.addWidget(self.text_view, stretch=1)

        # Bottom quick bar + resize grip
        bottom_row = QHBoxLayout()
        bottom_row.setContentsMargins(8, 0, 4, 0)
        bottom_row.setSpacing(6)

        self.hint_label = QLabel("F9 Zona | F8 Cursor | F10 Vivo | F11 Captura | Alt+T Ocultar")
        self.hint_label.setObjectName("HintLabel")
        bottom_row.addWidget(self.hint_label, stretch=1)

        copy_btn = QPushButton("Copiar")
        copy_btn.setToolTip("Copiar texto traducido")
        copy_btn.clicked.connect(self.copy_translation)
        bottom_row.addWidget(copy_btn)

        clear_btn = QPushButton("Limpiar")
        clear_btn.setToolTip("Limpiar texto")
        clear_btn.clicked.connect(self.clear_translation)
        bottom_row.addWidget(clear_btn)

        grip = QSizeGrip(self)
        grip.setFixedSize(14, 14)
        bottom_row.addWidget(grip, alignment=Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)

        card_layout.addLayout(bottom_row)

    def apply_config(self) -> None:
        opacity = float(self.config.get("opacity", 0.88))
        self.setWindowOpacity(max(0.2, min(1.0, opacity)))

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
            y = int(geom.get("y", 80))
            w = max(360, int(geom.get("width", 500)))
            h = max(150, int(geom.get("height", 240)))
            self.setGeometry(x, y, w, h)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        exclude_from_capture(
            int(self.winId()),
            exclude=not bool(self.config.get("visible_in_screenshots", False)),
        )

    def save_geometry_to_config(self) -> None:
        g = self.geometry()
        self.config.set(
            "window_geometry",
            {"x": g.x(), "y": g.y(), "width": g.width(), "height": g.height()},
        )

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
        self.text_view.setPlainText(text)

    def clear_translation(self) -> None:
        self.text_view.clear()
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
        self._toast_timer.start(duration_ms)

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
