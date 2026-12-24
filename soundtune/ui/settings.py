"""Plain-language Settings dialog for SoundTune."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QKeySequenceEdit,
    QMessageBox,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from soundtune.automation.app_rules import parse_app_profile_rules
from soundtune.automation.hotkeys import parse_hotkey_sequence
from soundtune.storage.settings import SettingsManager
from soundtune.utils.constants import (
    APP_NAME,
    APP_VERSION,
    DEFAULT_APP_PROFILE_RULES,
    LOG_FILE,
    PROFILE_ORDER,
)
from soundtune.utils.logger import log_error
from soundtune.utils.startup import set_windows_startup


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

        bass_levels_box = QWidget()
        bass_levels_layout = QHBoxLayout(bass_levels_box)
        bass_levels_layout.setContentsMargins(0, 0, 0, 0)
        self._bass_low_spin = QDoubleSpinBox()
        self._bass_mid_spin = QDoubleSpinBox()
        self._bass_high_spin = QDoubleSpinBox()
        for label, spin in (
            ("Low", self._bass_low_spin),
            ("Mid", self._bass_mid_spin),
            ("High", self._bass_high_spin),
        ):
            spin.setRange(-12.0, 12.0)
            spin.setDecimals(1)
            spin.setSingleStep(0.5)
            spin.setSuffix(" dB")
            spin.setAccessibleName(f"{label} bass level")
            bass_levels_layout.addWidget(QLabel(label))
            bass_levels_layout.addWidget(spin)
        form.addRow("Bass buttons", bass_levels_box)

        self._app_switch_cb = QCheckBox("Switch profiles for active audio apps")
        form.addRow("App switching", self._app_switch_cb)

        self._app_rules_edit = QLineEdit()
        self._app_rules_edit.setToolTip(
            "Use process.exe=Profile rules separated by semicolons. "
            "Earlier rules take priority when multiple apps play audio."
        )
        self._app_rules_edit.setPlaceholderText(
            "spotify.exe=Music; vlc.exe=Movie"
        )
        form.addRow("App rules", self._app_rules_edit)

        self._hotkeys_cb = QCheckBox("Enable global keyboard shortcuts")
        form.addRow("Hotkeys", self._hotkeys_cb)

        self._toggle_hotkey_edit = QKeySequenceEdit()
        self._toggle_hotkey_edit.setToolTip(
            "Use Ctrl, Alt, Shift, or Windows plus a letter, number, function key, or arrow."
        )
        form.addRow("Toggle processing", self._toggle_hotkey_edit)

        self._next_profile_hotkey_edit = QKeySequenceEdit()
        self._next_profile_hotkey_edit.setToolTip(
            "Use Ctrl, Alt, Shift, or Windows plus a letter, number, function key, or arrow."
        )
        form.addRow("Next profile", self._next_profile_hotkey_edit)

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
        self._start_windows_cb.toggled.connect(self._save_startup_options)
        self._start_minimized_cb.toggled.connect(self._save_startup_options)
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
        self._bass_low_spin.valueChanged.connect(
            lambda value: self._save_key("bass_low_db", float(value))
        )
        self._bass_mid_spin.valueChanged.connect(
            lambda value: self._save_key("bass_mid_db", float(value))
        )
        self._bass_high_spin.valueChanged.connect(
            lambda value: self._save_key("bass_high_db", float(value))
        )
        self._app_switch_cb.toggled.connect(self._save_app_profile_settings)
        self._app_rules_edit.editingFinished.connect(self._save_app_profile_settings)
        self._hotkeys_cb.toggled.connect(self._save_hotkey_settings)
        self._toggle_hotkey_edit.editingFinished.connect(self._save_hotkey_settings)
        self._next_profile_hotkey_edit.editingFinished.connect(self._save_hotkey_settings)
        self._apo_path_edit.editingFinished.connect(self._save_apo_path)

    def _load_values(self) -> None:
        widgets = [
            self._start_windows_cb,
            self._start_minimized_cb,
            self._default_profile_combo,
            self._device_behavior_combo,
            self._theme_combo,
            self._engine_combo,
            self._app_switch_cb,
            self._app_rules_edit,
            self._hotkeys_cb,
            self._toggle_hotkey_edit,
            self._next_profile_hotkey_edit,
            self._bass_low_spin,
            self._bass_mid_spin,
            self._bass_high_spin,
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

        self._bass_low_spin.setValue(float(self._settings.get("bass_low_db", -3.0)))
        self._bass_mid_spin.setValue(float(self._settings.get("bass_mid_db", 0.0)))
        self._bass_high_spin.setValue(float(self._settings.get("bass_high_db", 4.0)))

        self._app_switch_cb.setChecked(
            bool(self._settings.get("app_profile_switching", False))
        )
        self._app_rules_edit.setText(
            str(self._settings.get("app_profile_rules", DEFAULT_APP_PROFILE_RULES))
        )
        self._hotkeys_cb.setChecked(bool(self._settings.get("hotkeys_enabled", False)))
        self._toggle_hotkey_edit.setKeySequence(
            QKeySequence(str(self._settings.get("hotkey_toggle_processing", "Ctrl+Alt+S")))
        )
        self._next_profile_hotkey_edit.setKeySequence(
            QKeySequence(
                str(self._settings.get("hotkey_next_profile", "Ctrl+Alt+Right"))
            )
        )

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

    def _save_startup_options(self, _checked: bool = False) -> None:
        old_startup = bool(self._settings.get("start_with_windows", False))
        old_minimized = bool(self._settings.get("start_minimized", False))
        startup = self._start_windows_cb.isChecked()
        minimized = self._start_minimized_cb.isChecked()
        try:
            set_windows_startup(startup, minimized)
            self._settings.update(
                {
                    "start_with_windows": startup,
                    "start_minimized": minimized,
                }
            )
            self.settings_changed.emit()
        except Exception as exc:
            log_error("Failed to update Windows startup settings", exc)
            QMessageBox.warning(
                self,
                "Startup settings",
                f"Could not update Windows startup settings: {exc}",
            )
            self._start_windows_cb.blockSignals(True)
            self._start_minimized_cb.blockSignals(True)
            self._start_windows_cb.setChecked(old_startup)
            self._start_minimized_cb.setChecked(old_minimized)
            self._start_windows_cb.blockSignals(False)
            self._start_minimized_cb.blockSignals(False)

    def _save_app_profile_settings(self, _checked: bool = False) -> None:
        rules = self._app_rules_edit.text().strip()
        try:
            parse_app_profile_rules(rules)
            self._settings.update(
                {
                    "app_profile_switching": self._app_switch_cb.isChecked(),
                    "app_profile_rules": rules,
                }
            )
            self.settings_changed.emit()
        except ValueError as exc:
            QMessageBox.warning(self, "App profile rules", str(exc))
            self._app_switch_cb.blockSignals(True)
            self._app_rules_edit.blockSignals(True)
            self._app_switch_cb.setChecked(
                bool(self._settings.get("app_profile_switching", False))
            )
            self._app_rules_edit.setText(
                str(self._settings.get("app_profile_rules", DEFAULT_APP_PROFILE_RULES))
            )
            self._app_switch_cb.blockSignals(False)
            self._app_rules_edit.blockSignals(False)
        except Exception as exc:
            log_error("Failed to save app profile settings", exc)
            QMessageBox.warning(
                self,
                "App profile settings",
                f"Could not save app profile settings: {exc}",
            )

    def _save_hotkey_settings(self, _checked: bool = False) -> None:
        toggle = self._toggle_hotkey_edit.keySequence().toString(
            QKeySequence.SequenceFormat.PortableText
        )
        next_profile = self._next_profile_hotkey_edit.keySequence().toString(
            QKeySequence.SequenceFormat.PortableText
        )
        try:
            toggle_chord = parse_hotkey_sequence(toggle)
            next_profile_chord = parse_hotkey_sequence(next_profile)
            if toggle_chord == next_profile_chord:
                raise ValueError("Choose different shortcuts for each action.")
            self._settings.update(
                {
                    "hotkeys_enabled": self._hotkeys_cb.isChecked(),
                    "hotkey_toggle_processing": toggle,
                    "hotkey_next_profile": next_profile,
                }
            )
            self.settings_changed.emit()
        except ValueError as exc:
            QMessageBox.warning(self, "Global hotkeys", str(exc))
            self._hotkeys_cb.blockSignals(True)
            self._toggle_hotkey_edit.blockSignals(True)
            self._next_profile_hotkey_edit.blockSignals(True)
            self._hotkeys_cb.setChecked(
                bool(self._settings.get("hotkeys_enabled", False))
            )
            self._toggle_hotkey_edit.setKeySequence(
                QKeySequence(
                    str(self._settings.get("hotkey_toggle_processing", "Ctrl+Alt+S"))
                )
            )
            self._next_profile_hotkey_edit.setKeySequence(
                QKeySequence(
                    str(self._settings.get("hotkey_next_profile", "Ctrl+Alt+Right"))
                )
            )
            self._hotkeys_cb.blockSignals(False)
            self._toggle_hotkey_edit.blockSignals(False)
            self._next_profile_hotkey_edit.blockSignals(False)
        except Exception as exc:
            log_error("Failed to save global hotkey settings", exc)
            QMessageBox.warning(
                self,
                "Global hotkeys",
                f"Could not save global hotkey settings: {exc}",
            )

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
            try:
                set_windows_startup(False, False)
            except Exception as exc:
                log_error("Could not remove SoundTune from Windows startup during reset", exc)
                QMessageBox.warning(
                    self,
                    "Reset settings",
                    f"Could not remove the Windows startup entry: {exc}",
                )
                return
            self._settings.reset()
            self._load_values()
            self.reset_requested.emit()
            self.settings_changed.emit()
