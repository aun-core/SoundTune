"""Plain-language Settings dialog for SoundTune."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from soundtune.storage.settings import SettingsManager
from soundtune.utils.constants import APP_NAME, APP_VERSION, LOG_FILE, PROFILE_ORDER
from soundtune.utils.logger import log_error


class SettingsDialog(QDialog):
    """User-friendly settings dialog with collapsible Advanced section."""

    settings_changed = Signal()
    reset_requested = Signal()

    def __init__(
        self,
        settings_manager: SettingsManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings_manager

        self.setWindowTitle(f"{APP_NAME} Settings")
        self.setMinimumWidth(460)
        self.setModal(True)

        self._build_ui()
        self._load_values()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        title = QLabel("Settings")
        title.setObjectName("dialogTitle")
        root.addWidget(title)

        subtitle = QLabel("Changes are saved automatically.")
        subtitle.setObjectName("mutedLabel")
        root.addWidget(subtitle)

        # General options card
        general_card = QFrame()
        general_card.setObjectName("card")
        form = QFormLayout(general_card)
        form.setContentsMargins(16, 16, 16, 16)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(14)

        # Startup behavior
        startup_box = QWidget()
        startup_layout = QVBoxLayout(startup_box)
        startup_layout.setContentsMargins(0, 0, 0, 0)
        startup_layout.setSpacing(6)
        self._start_windows_cb = QCheckBox("Open SoundTune when Windows starts")
        self._start_minimized_cb = QCheckBox("Start minimized in the background")
        startup_layout.addWidget(self._start_windows_cb)
        startup_layout.addWidget(self._start_minimized_cb)
        form.addRow("Startup", startup_box)

        # Default profile
        self._default_profile_combo = QComboBox()
        for name in PROFILE_ORDER:
            self._default_profile_combo.addItem(name, name)
        form.addRow("Default profile", self._default_profile_combo)

        # Device behavior
        self._device_behavior_combo = QComboBox()
        self._device_behavior_combo.addItem("Remember my last speaker", "remember")
        self._device_behavior_combo.addItem("Always follow Windows default", "follow_default")
        form.addRow("Output speaker", self._device_behavior_combo)

        # Theme
        self._theme_combo = QComboBox()
        self._theme_combo.addItem("Dark", "dark")
        self._theme_combo.addItem("Light", "light")
        self._theme_combo.addItem("Follow system", "system")
        form.addRow("Appearance", self._theme_combo)

        # Audio engine
        self._engine_combo = QComboBox()
        self._engine_combo.addItem("Direct Engine (Recommended for Bluetooth)", "direct")
        self._engine_combo.addItem("Equalizer APO (System-wide)", "apo")
        form.addRow("Audio engine", self._engine_combo)

        root.addWidget(general_card)

        # Collapsible Advanced section
        self._adv_toggle = QToolButton()
        self._adv_toggle.setObjectName("sectionToggle")
        self._adv_toggle.setText("Advanced")
        self._adv_toggle.setCheckable(True)
        self._adv_toggle.setChecked(False)
        self._adv_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self._adv_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._adv_toggle.toggled.connect(self._toggle_advanced)
        root.addWidget(self._adv_toggle)

        self._adv_panel = QFrame()
        self._adv_panel.setObjectName("card")
        adv_layout = QVBoxLayout(self._adv_panel)
        adv_layout.setContentsMargins(16, 14, 16, 14)
        adv_layout.setSpacing(10)

        path_label = QLabel("Custom Equalizer APO config.txt path (optional):")
        path_label.setObjectName("mutedLabel")
        adv_layout.addWidget(path_label)

        path_row = QHBoxLayout()
        self._apo_path_edit = QLineEdit()
        self._apo_path_edit.setPlaceholderText("Leave blank to detect automatically")
        self._browse_btn = QPushButton("Browse…")
        self._browse_btn.clicked.connect(self._browse_apo_path)
        path_row.addWidget(self._apo_path_edit, 1)
        path_row.addWidget(self._browse_btn)
        adv_layout.addLayout(path_row)

        log_row = QHBoxLayout()
        self._open_log_btn = QPushButton("Open error log")
        self._open_log_btn.clicked.connect(self._open_error_log)
        log_row.addWidget(self._open_log_btn)
        log_row.addStretch(1)
        adv_layout.addLayout(log_row)

        version_label = QLabel(f"{APP_NAME} v{APP_VERSION}")
        version_label.setObjectName("mutedLabel")
        adv_layout.addWidget(version_label)

        self._adv_panel.setVisible(False)
        root.addWidget(self._adv_panel)

        # Bottom row: Reset all + Close
        bottom = QHBoxLayout()
        self._reset_all_btn = QPushButton("Reset all settings")
        self._reset_all_btn.setObjectName("dangerButton")
        self._reset_all_btn.clicked.connect(self._confirm_reset_all)
        bottom.addWidget(self._reset_all_btn)
        bottom.addStretch(1)

        self._close_btn = QPushButton("Done")
        self._close_btn.setObjectName("primaryButton")
        self._close_btn.setDefault(True)
        self._close_btn.clicked.connect(self.accept)
        bottom.addWidget(self._close_btn)
        root.addLayout(bottom)

        # Connect auto-save handlers
        self._start_windows_cb.toggled.connect(
            lambda v: self._save_key("start_with_windows", bool(v))
        )
        self._start_minimized_cb.toggled.connect(
            lambda v: self._save_key("start_minimized", bool(v))
        )
        self._default_profile_combo.currentIndexChanged.connect(
            lambda _: self._save_key("default_profile", self._default_profile_combo.currentData())
        )
        self._device_behavior_combo.currentIndexChanged.connect(
            lambda _: self._save_key("device_behavior", self._device_behavior_combo.currentData())
        )
        self._theme_combo.currentIndexChanged.connect(
            lambda _: self._save_key("theme", self._theme_combo.currentData())
        )
        self._engine_combo.currentIndexChanged.connect(
            lambda _: self._save_key("audio_engine", self._engine_combo.currentData())
        )
        self._apo_path_edit.editingFinished.connect(self._save_apo_path)

    def _load_values(self) -> None:
        widgets = [
            self._start_windows_cb,
            self._start_minimized_cb,
            self._default_profile_combo,
            self._device_behavior_combo,
            self._theme_combo,
            self._engine_combo,
        ]
        for w in widgets:
            w.blockSignals(True)

        self._start_windows_cb.setChecked(bool(self._settings.get("start_with_windows", False)))
        self._start_minimized_cb.setChecked(bool(self._settings.get("start_minimized", False)))

        default_profile = self._settings.get("default_profile", "Movie")
        idx = self._default_profile_combo.findData(default_profile)
        self._default_profile_combo.setCurrentIndex(max(0, idx))

        device_behavior = self._settings.get("device_behavior", "remember")
        idx = self._device_behavior_combo.findData(device_behavior)
        self._device_behavior_combo.setCurrentIndex(max(0, idx))

        theme = self._settings.get("theme", "dark")
        idx = self._theme_combo.findData(theme)
        self._theme_combo.setCurrentIndex(max(0, idx))

        engine = self._settings.get("audio_engine", "direct")
        idx = self._engine_combo.findData(engine)
        self._engine_combo.setCurrentIndex(max(0, idx))

        apo_path = self._settings.get("apo_config_path") or ""
        self._apo_path_edit.setText(str(apo_path))

        for w in widgets:
            w.blockSignals(False)

    def _save_key(self, key: str, value) -> None:
        try:
            self._settings.set(key, value)
            self.settings_changed.emit()
        except Exception as exc:
            log_error(f"Failed to save setting '{key}'", exc)

    def _save_apo_path(self) -> None:
        raw = self._apo_path_edit.text().strip()
        self._save_key("apo_config_path", raw or None)

    def _toggle_advanced(self, checked: bool) -> None:
        self._adv_toggle.setArrowType(
            Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow
        )
        self._adv_panel.setVisible(checked)

    def _browse_apo_path(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Select Equalizer APO config.txt",
            str(Path("C:/Program Files/EqualizerAPO/config")),
            "Config files (config.txt *.txt);;All files (*.*)",
        )
        if selected:
            self._apo_path_edit.setText(selected)
            self._save_apo_path()

    def _open_error_log(self) -> None:
        try:
            log_path = Path(LOG_FILE)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            if not log_path.exists():
                log_path.write_text("", encoding="utf-8")
            if hasattr(os, "startfile"):
                os.startfile(str(log_path))  # type: ignore[attr-defined]
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_path)))
        except Exception as exc:
            log_error("Could not open error log file", exc)
            QMessageBox.information(
                self,
                "Error log",
                f"You can find the error log at:\n{LOG_FILE}",
            )

    def _confirm_reset_all(self) -> None:
        answer = QMessageBox.question(
            self,
            "Reset all settings?",
            "This will restore all SoundTune settings, profiles, and preferences "
            "back to their defaults.\n\nDo you want to continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._settings.reset()
            self._load_values()
            self.reset_requested.emit()
            self.settings_changed.emit()
