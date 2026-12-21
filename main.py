"""Entry point and controller for LootLingo real-time OCR gaming overlay."""

from __future__ import annotations

import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Dict, Optional

import cv2
import keyboard
import mss
import numpy as np
from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon, QImage
from PyQt6.QtWidgets import QApplication

from config import ConfigManager, get_app_dir, get_resource_path
from glossary import GlossaryManager
from ocr import ScreenOCR, capture_region, compute_change_ratio, compute_cursor_region
from overlay import GlossaryDialog, SettingsDialog, TranslatorOverlay, UpdateDialog
from region_selector import (
    CaptureFlashOverlay,
    InPlaceTranslationOverlay,
    RegionSelectorOverlay,
    exclude_from_capture,
    get_physical_cursor_pos,
)
from translator import TranslationService
from updater import (
    APP_VERSION,
    UpdateInfo,
    check_for_updates,
    download_update,
    launch_installer_and_exit,
)


class ControllerSignals(QObject):
    hotkey_action = pyqtSignal(str)
    translation_ready = pyqtSignal(str, list)
    clear_in_place = pyqtSignal()
    toast_message = pyqtSignal(str, int)
    flash_region = pyqtSignal(dict)
    update_available = pyqtSignal(object)
    update_progress = pyqtSignal(int, int)
    update_error = pyqtSignal(str)
    update_ready_to_install = pyqtSignal(object)


class AppController:
    """Connects hotkeys, background OCR/translation worker, and PyQt6 UI."""

    def __init__(self, app: QApplication) -> None:
        self.app = app
        self.config = ConfigManager()
        self.glossary = GlossaryManager()
        self.ocr = ScreenOCR(lang_tag="en-US")
        self.translator = TranslationService(self.glossary)

        self.signals = ControllerSignals()
        self.overlay = TranslatorOverlay(self.config)
        self.in_place = InPlaceTranslationOverlay()
        self.selector = RegionSelectorOverlay()
        self.flash = CaptureFlashOverlay()

        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ocr-worker")
        self._busy_lock = threading.Lock()
        self._is_busy = False
        self._live_active = False
        self._last_live_frame: Optional[np.ndarray] = None
        self._last_live_text: str = ""
        self._motion_pending_settle: bool = False
        self._stable_boxes: Dict[str, tuple[int, int, int, int]] = {}
        self._active_update_dialog: Optional[UpdateDialog] = None

        self.in_place.set_capture_excluded(
            not bool(self.config.get("visible_in_screenshots", False))
        )

        self._live_timer = QTimer()
        self._live_timer.timeout.connect(self._on_live_tick)
        self._sync_live_interval()

        self._connect_signals()
        self._register_hotkeys()

        self.overlay.show()
        self.overlay.show_toast(f"LootLingo v{APP_VERSION} listo ({self.ocr.backend_name})", 2200)
        QTimer.singleShot(2500, lambda: self.check_updates_async(manual=False))

    def _connect_signals(self) -> None:
        self.signals.hotkey_action.connect(self._handle_hotkey_action)
        self.signals.translation_ready.connect(self._on_translation_ready)
        self.signals.clear_in_place.connect(self.in_place.clear)
        self.signals.toast_message.connect(self.overlay.show_toast)
        self.signals.flash_region.connect(self.flash.flash)
        self.signals.update_available.connect(self._show_update_dialog)
        self.signals.update_progress.connect(self._on_update_progress)
        self.signals.update_error.connect(self._on_update_error)
        self.signals.update_ready_to_install.connect(self._apply_downloaded_update)

        self.overlay.request_select_region.connect(self.start_region_selection)
        self.overlay.request_toggle_live.connect(self.toggle_live_mode)
        self.overlay.request_open_glossary.connect(self.open_glossary_dialog)
        self.overlay.request_open_settings.connect(self.open_settings_dialog)
        self.overlay.request_toggle_click_through.connect(self.toggle_click_through)
        self.overlay.request_toggle_in_place.connect(self._on_toggle_in_place)
        self.overlay.request_screenshot.connect(self.take_screenshot_with_translations)
        self.overlay.request_clear_all.connect(self.in_place.clear)
        self.overlay.request_quit.connect(self.shutdown)

        self.selector.region_selected.connect(self._on_region_selected)
        self.selector.selection_cancelled.connect(
            lambda: self.overlay.show_toast("Selección cancelada", 1500)
        )

        self.app.aboutToQuit.connect(self._cleanup)

    def _register_hotkeys(self) -> None:
        bindings = {
            "alt+q": "select_region",
            "f9": "translate_fixed",
            "f8": "translate_cursor",
            "f10": "toggle_live",
            "f11": "take_screenshot",
            "alt+t": "toggle_visibility",
            "alt+k": "toggle_click_through",
        }
        for combo, action in bindings.items():
            try:
                keyboard.add_hotkey(combo, lambda a=action: self.signals.hotkey_action.emit(a))
            except Exception:
                pass

    def _handle_hotkey_action(self, action: str) -> None:
        if action == "select_region":
            self.start_region_selection()
        elif action == "translate_fixed":
            self.translate_fixed_region()
        elif action == "translate_cursor":
            self.translate_under_cursor()
        elif action == "toggle_live":
            self.toggle_live_mode()
        elif action == "take_screenshot":
            self.take_screenshot_with_translations()
        elif action == "toggle_visibility":
            self.toggle_visibility()
        elif action == "toggle_click_through":
            self.toggle_click_through()

    def _sync_live_interval(self) -> None:
        interval = max(400, int(self.config.get("auto_interval_ms", 1000)))
        self._live_timer.setInterval(interval)

    def start_region_selection(self) -> None:
        if self._live_active:
            self.toggle_live_mode()
        self.selector.start_selection()

    def _on_region_selected(self, region: Dict[str, int]) -> None:
        self.config.set("fixed_region", region, autosave=True)
        self._last_live_frame = None
        self._last_live_text = ""
        self.flash.flash(region, duration_ms=450)
        self.overlay.show_toast(
            f"Zona fija guardada ({region['width']}x{region['height']} px)", 2400
        )

    def toggle_visibility(self) -> None:
        if self.overlay.isVisible():
            self.overlay.hide()
        else:
            self.overlay.show()
            self.overlay.raise_()

    def _on_toggle_in_place(self, enabled: bool) -> None:
        self.config.set("in_place_overlay", bool(enabled), autosave=True)
        if not enabled:
            self.in_place.clear()
            self.overlay.show_toast("Modo en pantalla DESACTIVADO (solo ventana)", 1800)
        else:
            self.overlay.show_toast("Modo en pantalla ACTIVO (traduce encima del juego)", 2000)

    def _on_translation_ready(self, full_text: str, overlay_items: list) -> None:
        self.overlay.set_translation(full_text)
        if bool(self.config.get("in_place_overlay", True)):
            self.in_place.set_items(overlay_items)
        else:
            self.in_place.clear()

    def toggle_click_through(self) -> None:
        self.overlay.set_click_through(not self.overlay.is_click_through)

    def take_screenshot_with_translations(self) -> None:
        """Capture screen INCLUDING visible translations, copy to clipboard, and save PNG."""
        was_live = self._live_active
        if was_live:
            self._live_timer.stop()

        # Temporarily allow DWM capture of the overlay and in-place translations
        self.in_place.set_capture_excluded(False)
        exclude_from_capture(int(self.overlay.winId()), exclude=False)
        if self.in_place.isVisible():
            self.in_place.raise_()

        def _grab_and_restore() -> None:
            try:
                with mss.mss() as sct:
                    mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
                    shot = sct.grab(mon)
                    bgra = np.array(shot, dtype=np.uint8)

                # Copy to clipboard for instant Ctrl+V
                h, w = bgra.shape[:2]
                rgba = cv2.cvtColor(bgra, cv2.COLOR_BGRA2RGBA)
                qimg = QImage(rgba.data, w, h, w * 4, QImage.Format.Format_RGBA8888).copy()
                QApplication.clipboard().setImage(qimg)

                # Save PNG next to executable in capturas/
                out_dir = get_app_dir() / "capturas"
                out_dir.mkdir(exist_ok=True)
                fname = f"captura_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                cv2.imwrite(str(out_dir / fname), cv2.cvtColor(bgra, cv2.COLOR_BGRA2BGR))
                self.overlay.show_toast(f"Captura copiada (Ctrl+V) y guardada: capturas/{fname}", 2600)
            except Exception as exc:
                self.overlay.show_toast(f"Error al capturar: {exc}", 2600)
            finally:
                exclude_flag = not bool(self.config.get("visible_in_screenshots", False))
                self.in_place.set_capture_excluded(exclude_flag)
                exclude_from_capture(int(self.overlay.winId()), exclude=exclude_flag)
                if was_live and self._live_active:
                    self._live_timer.start()

        QTimer.singleShot(90, _grab_and_restore)

    def toggle_live_mode(self) -> None:
        fixed = self.config.get("fixed_region")
        if not self._live_active and not fixed:
            self.overlay.show_toast("Primero selecciona una zona fija con Alt+Q", 2500)
            return

        self._live_active = not self._live_active
        self.overlay.set_live_state(self._live_active)
        if self._live_active:
            self._last_live_frame = None
            self._last_live_text = ""
            self._sync_live_interval()
            self._live_timer.start()
            self._on_live_tick()
            self.overlay.show_toast("Modo en vivo ACTIVADO", 1600)
        else:
            self._live_timer.stop()
            self.overlay.show_toast("Modo en vivo PAUSADO", 1600)

    def translate_fixed_region(self) -> None:
        region = self.config.get("fixed_region")
        if not region:
            self.overlay.show_toast("No hay zona fija guardada (usa Alt+Q)", 2400)
            return
        if not bool(self.config.get("in_place_overlay", True)) and not self.overlay.isVisible():
            self.overlay.show()
        self.signals.flash_region.emit(region)
        self._submit_capture_job(region, is_live=False)

    def translate_under_cursor(self) -> None:
        cx, cy = get_physical_cursor_pos()
        box_w = int(self.config.get("cursor_box_width", 420))
        box_h = int(self.config.get("cursor_box_height", 260))
        region = compute_cursor_region(cx, cy, box_w, box_h)
        if not bool(self.config.get("in_place_overlay", True)) and not self.overlay.isVisible():
            self.overlay.show()
        self.signals.flash_region.emit(region)
        self._submit_capture_job(region, is_live=False)

    def _on_live_tick(self) -> None:
        if not self._live_active:
            return
        region = self.config.get("fixed_region")
        if not region:
            self.toggle_live_mode()
            return
        self._submit_capture_job(region, is_live=True)

    def _submit_capture_job(self, region: Dict[str, int], is_live: bool) -> None:
        with self._busy_lock:
            if self._is_busy:
                return
            self._is_busy = True

        preprocess = bool(self.config.get("preprocess_ocr", True))
        threshold = float(self.config.get("change_threshold", 0.025))
        self._executor.submit(self._run_ocr_and_translate, dict(region), is_live, preprocess, threshold)

    def _run_ocr_and_translate(
        self,
        region: Dict[str, int],
        is_live: bool,
        preprocess: bool,
        threshold: float,
    ) -> None:
        try:
            frame = capture_region(region)
            if frame is None:
                return

            if is_live:
                ratio = compute_change_ratio(self._last_live_frame, frame)
                self._last_live_frame = frame
                if ratio > 0.32:
                    # Camera/scene actively moving: clear stale pills and wait until scene settles
                    self._motion_pending_settle = True
                    self._last_live_text = ""
                    self._stable_boxes.clear()
                    self.signals.clear_in_place.emit()
                    return
                if ratio < threshold and not self._motion_pending_settle:
                    return
                self._motion_pending_settle = False

            ocr_lines = self.ocr.recognize_lines(frame, region=region, preprocess=preprocess)
            if not ocr_lines:
                if is_live:
                    self._last_live_text = ""
                    self._stable_boxes.clear()
                    self.signals.clear_in_place.emit()
                else:
                    self.signals.toast_message.emit("No se detectó texto en la zona", 1800)
                return

            extracted = "\n".join(ln.text for ln in ocr_lines)
            if is_live and extracted == self._last_live_text:
                return
            if is_live:
                self._last_live_text = extracted

            translated_lines = self.translator.translate_lines([ln.text for ln in ocr_lines])
            new_stable: Dict[str, tuple[int, int, int, int]] = {}
            overlay_items = []
            for ln, tr in zip(ocr_lines, translated_lines):
                tr_clean = tr.strip()
                if not tr_clean or tr_clean.lower() == ln.text.strip().lower():
                    continue
                key = ln.text.strip().lower()
                left, top, width, height = ln.left, ln.top, ln.width, ln.height
                prev = self._stable_boxes.get(key)
                if prev is not None and abs(left - prev[0]) <= 24 and abs(top - prev[1]) <= 24:
                    left, top, width, height = prev
                new_stable[key] = (left, top, width, height)
                overlay_items.append(
                    {
                        "text": tr_clean,
                        "left": left,
                        "top": top,
                        "width": width,
                        "height": height,
                    }
                )
            self._stable_boxes = new_stable
            full_text = "\n".join(tr for tr in translated_lines if tr.strip())
            if full_text:
                self.signals.translation_ready.emit(full_text, overlay_items)
        except Exception as exc:
            self.signals.toast_message.emit(f"Error OCR/Traducción: {exc}", 2800)
        finally:
            with self._busy_lock:
                self._is_busy = False

    def open_glossary_dialog(self) -> None:
        dlg = GlossaryDialog(self.glossary, parent=self.overlay)
        dlg.glossary_saved.connect(self._on_glossary_saved)
        dlg.exec()
        if self.in_place.isVisible():
            self.in_place.raise_()

    def _on_glossary_saved(self) -> None:
        self.glossary.reload()
        self.translator.clear_cache()
        self._last_live_text = ""
        self.overlay.show_toast("Glosario guardado y caché limpiada", 2200)

    def open_settings_dialog(self) -> None:
        dlg = SettingsDialog(self.config, parent=self.overlay)
        dlg.settings_changed.connect(self._on_settings_changed)
        dlg.request_check_updates.connect(lambda: self.check_updates_async(manual=True))
        dlg.exec()
        if self.in_place.isVisible():
            self.in_place.raise_()

    def check_updates_async(self, manual: bool = False) -> None:
        def _worker() -> None:
            try:
                info = check_for_updates()
                if info is not None:
                    self.signals.update_available.emit(info)
                elif manual:
                    self.signals.toast_message.emit(
                        f"Ya tienes la última versión (v{APP_VERSION})", 2200
                    )
            except Exception as exc:
                if manual:
                    self.signals.toast_message.emit(f"No se pudo comprobar actualización: {exc}", 2800)

        threading.Thread(target=_worker, daemon=True, name="update-check").start()

    def _show_update_dialog(self, info: UpdateInfo) -> None:
        if self._active_update_dialog is not None:
            return
        dlg = UpdateDialog(info, parent=self.overlay)
        self._active_update_dialog = dlg
        dlg.request_download.connect(self._start_update_download)
        dlg.exec()
        self._active_update_dialog = None

    def _start_update_download(self, info: UpdateInfo) -> None:
        def _worker() -> None:
            try:
                path = download_update(
                    info,
                    progress_cb=lambda d, t: self.signals.update_progress.emit(d, t),
                )
                self.signals.update_ready_to_install.emit(path)
            except Exception as exc:
                self.signals.update_error.emit(str(exc))

        threading.Thread(target=_worker, daemon=True, name="update-download").start()

    def _on_update_progress(self, downloaded: int, total: int) -> None:
        if self._active_update_dialog is not None:
            self._active_update_dialog.set_progress(downloaded, total)

    def _on_update_error(self, message: str) -> None:
        if self._active_update_dialog is not None:
            self._active_update_dialog.set_error(message)

    def _apply_downloaded_update(self, installer_path) -> None:
        try:
            launch_installer_and_exit(installer_path)
            self.shutdown()
        except Exception as exc:
            self._on_update_error(str(exc))

    def _on_settings_changed(self) -> None:
        self.overlay.apply_config()
        self._sync_live_interval()
        self.in_place.set_capture_excluded(
            not bool(self.config.get("visible_in_screenshots", False))
        )
        if not bool(self.config.get("in_place_overlay", True)):
            self.in_place.clear()
        self.overlay.show_toast("Ajustes guardados", 1800)

    def shutdown(self) -> None:
        self.in_place.clear()
        self.app.quit()

    def _cleanup(self) -> None:
        self._live_timer.stop()
        self.overlay.save_geometry_to_config()
        self.config.save()
        try:
            keyboard.unhook_all()
        except Exception:
            pass
        self._executor.shutdown(wait=False, cancel_futures=True)


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    icon_path = get_resource_path("assets/icon.ico")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    controller = AppController(app)
    _ = controller  # Keep reference alive
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
