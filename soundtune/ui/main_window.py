"""Main desktop window for SoundTune Phase 1."""

from __future__ import annotations

import ctypes
import math
from pathlib import Path
import subprocess
import sys
import time

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QDoubleSpinBox,
    QGridLayout,
    QMenu,
    QInputDialog,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from soundtune.audio.eq_bands import (
    BAND_10_FREQS,
    EQ_MAX_DB,
    EQ_MIN_DB,
    STANDARD_31_FREQS,
    interpolate_bands,
    derive_profile_bands,
)
from soundtune.automation.app_rules import (
    ActiveAudioAppMonitor,
    matching_profile,
    parse_app_profile_rules,
)
from soundtune.automation.hotkeys import GlobalHotkeyManager
from soundtune.audio.apo_config import (
    APOConfigManager,
    get_apo_config_path,
    is_apo_installed,
)
from soundtune.audio.ambient import measure_ambient_noise
from soundtune.audio.calibration import CalibrationStore
from soundtune.audio.devices import (
    AudioDevice,
    get_default_playback_device,
    is_device_connected,
    list_playback_devices,
)
from soundtune.audio.engine import DEFAULT_BRIDGE_INPUT, RealtimeAudioEngine, has_virtual_cable
from soundtune.audio.limiter import LimiterSettings, calculate_safe_preamp
from soundtune.auto.classifier import ContentClassifier
from soundtune.auto.controller import AutoSoundController
from soundtune.auto.learning import TargetLearning
from soundtune.auto.target import TargetSelector
from soundtune.presets.library import PresetLibrary
from soundtune.profiles.manager import ProfileManager
from soundtune.storage.settings import SettingsManager
from soundtune.storage.usage_log import UsageLogger
from soundtune.ui.eq_curve import EQCurveWidget
from soundtune.ui.profile_cards import ProfileCardRow
from soundtune.ui.settings import SettingsDialog
from soundtune.ui.tab_auto_sound import AutoSoundTab
from soundtune.ui.tab_calibration import CalibrationTab
from soundtune.ui.tab_presets import PresetsTab
from soundtune.ui.tray import SystemTrayController
from soundtune.utils.constants import (
    APO_DOWNLOAD_URL,
    APP_NAME,
    APP_VERSION,
    BASS_MAX_DB,
    BASS_MIN_DB,
    DEFAULT_APP_PROFILE_RULES,
    LOUDNESS_MAX_DB,
    LOUDNESS_MIN_DB,
    MID_MAX_DB,
    MID_MIN_DB,
    PROFILE_ORDER,
    TREBLE_MAX_DB,
    TREBLE_MIN_DB,
    VIRTUAL_CABLE_DOWNLOAD_URL,
)
from soundtune.utils.logger import get_logger, log_error

DIALOGUE_MIN_DB = -3.0
DIALOGUE_MAX_DB = 6.0
LIMITER_THRESH_MIN_DB = -18.0
LIMITER_THRESH_MAX_DB = 0.0
LIMITER_RELEASE_MIN_MS = 20
LIMITER_RELEASE_MAX_MS = 1000
APPLY_DEBOUNCE_MS = 80
DEVICE_POLL_MS = 4000


def _build_stylesheet(dark: bool) -> str:
    if dark:
        bg = "#0f131a"
        surface = "#171c26"
        surface_alt = "#1e2533"
        border = "#2a3242"
        text = "#edf2f7"
        muted = "#95a3ba"
        accent = "#4da3ff"
        accent_hover = "#6bb4ff"
        accent_soft = "#1c2f4a"
        success = "#2ecc71"
        warning_bg = "#352611"
        warning_border = "#9c6b1f"
        warning_text = "#ffd180"
        danger = "#e05252"
        danger_bg = "#331b1b"
        track = "#2b3446"
        handle = "#ffffff"
    else:
        bg = "#eef1f6"
        surface = "#ffffff"
        surface_alt = "#f5f7fb"
        border = "#d5dce6"
        text = "#18202c"
        muted = "#5e6c82"
        accent = "#1e73e8"
        accent_hover = "#175ec2"
        accent_soft = "#e5effd"
        success = "#1f9d55"
        warning_bg = "#fff5e0"
        warning_border = "#e0a943"
        warning_text = "#7a5108"
        danger = "#c93b3b"
        danger_bg = "#fdeaea"
        track = "#cfd7e3"
        handle = "#ffffff"

    return f"""
    QMainWindow, QDialog {{
        background-color: {bg};
        color: {text};
    }}
    QWidget {{
        color: {text};
        font-family: "Segoe UI", "Inter", system-ui, sans-serif;
        font-size: 13px;
    }}
    QScrollArea, QScrollArea > QWidget > QWidget {{
        background: transparent;
        border: none;
    }}
    QLabel#appTitle {{
        font-size: 20px;
        font-weight: 700;
        letter-spacing: 0.3px;
    }}
    QLabel#dialogTitle {{
        font-size: 18px;
        font-weight: 700;
    }}
    QLabel#sectionTitle {{
        font-size: 13px;
        font-weight: 600;
        color: {muted};
        text-transform: uppercase;
        letter-spacing: 0.8px;
    }}
    QLabel#mutedLabel {{
        color: {muted};
        font-size: 12px;
    }}
    QLabel#sliderName {{
        font-size: 13px;
        font-weight: 600;
    }}
    QLabel#sliderValue {{
        font-size: 13px;
        font-weight: 600;
        color: {accent};
        min-width: 64px;
    }}
    QLabel#statusLabel {{
        color: {muted};
        font-size: 12px;
    }}
    QFrame#card {{
        background-color: {surface};
        border: 1px solid {border};
        border-radius: 14px;
    }}
    QTabWidget::pane {{
        border: none;
        background: transparent;
        margin-top: 6px;
    }}
    QTabBar::tab {{
        background-color: {surface};
        color: {muted};
        border: 1px solid {border};
        border-radius: 8px;
        padding: 8px 16px;
        margin-right: 6px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        background-color: {accent_soft};
        color: {text};
        border-color: {accent};
    }}
    QTabBar::tab:hover:!selected {{
        background-color: {surface_alt};
        color: {text};
    }}
    QFrame#bannerWarning {{
        background-color: {warning_bg};
        border: 1px solid {warning_border};
        border-radius: 10px;
    }}
    QFrame#bannerWarning QLabel {{
        color: {warning_text};
    }}
    QFrame#bottomBar {{
        background-color: {surface};
        border-top: 1px solid {border};
    }}
    QFrame#profileCard {{
        background-color: {surface};
        border: 2px solid {border};
        border-radius: 12px;
    }}
    QFrame#profileCard:hover {{
        background-color: {surface_alt};
        border-color: {accent};
    }}
    QFrame#profileCard[selected="true"] {{
        background-color: {accent_soft};
        border: 2px solid {accent};
    }}
    QLabel#profileCardIcon {{
        font-size: 16px;
        background: transparent;
    }}
    QLabel#profileCardTitle {{
        font-size: 13px;
        font-weight: 600;
        background: transparent;
    }}
    QLabel#profileCardSub {{
        font-size: 11px;
        color: {muted};
        background: transparent;
    }}
    QPushButton {{
        background-color: {surface_alt};
        border: 1px solid {border};
        border-radius: 9px;
        padding: 7px 14px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        border-color: {accent};
    }}
    QPushButton:pressed {{
        background-color: {accent_soft};
    }}
    QPushButton#primaryButton {{
        background-color: {accent};
        border: 1px solid {accent};
        color: #ffffff;
    }}
    QPushButton#primaryButton:hover {{
        background-color: {accent_hover};
    }}
    QPushButton#dangerButton {{
        background-color: {danger_bg};
        border: 1px solid {danger};
        color: {danger};
    }}
    QPushButton#powerButton {{
        min-width: 78px;
        min-height: 36px;
        border-radius: 18px;
        font-size: 13px;
        font-weight: 700;
        background-color: {surface_alt};
        border: 2px solid {border};
        color: {muted};
    }}
    QPushButton#powerButton:checked {{
        background-color: {success};
        border-color: {success};
        color: #0b1a12;
    }}
    QPushButton#iconButton {{
        min-width: 36px;
        min-height: 36px;
        padding: 0px;
        border-radius: 9px;
        font-size: 16px;
    }}
    QPushButton#linkButton {{
        background: transparent;
        border: none;
        color: {accent};
        text-decoration: underline;
        padding: 2px 4px;
    }}
    QToolButton#sectionToggle {{
        background: transparent;
        border: none;
        font-weight: 600;
        color: {muted};
        padding: 4px 2px;
    }}
    QToolButton#sectionToggle:hover {{
        color: {text};
    }}
    QComboBox {{
        background-color: {surface};
        border: 1px solid {border};
        border-radius: 9px;
        padding: 6px 12px;
        min-height: 22px;
    }}
    QComboBox:hover {{
        border-color: {accent};
    }}
    QComboBox QAbstractItemView {{
        background-color: {surface};
        border: 1px solid {border};
        selection-background-color: {accent_soft};
        selection-color: {text};
    }}
    QLineEdit {{
        background-color: {surface_alt};
        border: 1px solid {border};
        border-radius: 8px;
        padding: 6px 10px;
    }}
    QCheckBox {{
        spacing: 8px;
        font-weight: 500;
    }}
    QCheckBox::indicator {{
        width: 18px;
        height: 18px;
        border-radius: 5px;
        border: 1px solid {border};
        background-color: {surface_alt};
    }}
    QCheckBox::indicator:checked {{
        background-color: {accent};
        border-color: {accent};
    }}
    QSlider::groove:horizontal {{
        height: 6px;
        background: {track};
        border-radius: 3px;
    }}
    QSlider::sub-page:horizontal {{
        background: {accent};
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: {handle};
        border: 2px solid {accent};
        width: 18px;
        height: 18px;
        margin: -7px 0px;
        border-radius: 10px;
    }}
    QSlider::handle:horizontal:hover {{
        background: {accent_soft};
    }}
    QSlider::handle:horizontal:disabled {{
        background: {muted};
        border-color: {border};
    }}
    QSlider::sub-page:horizontal:disabled {{
        background: {border};
    }}
    """


class _LabeledSliderRow(QWidget):
    """Touch-friendly horizontal slider row with name and live value display."""

    def __init__(
        self,
        label: str,
        min_val: float,
        max_val: float,
        step: float = 0.5,
        unit: str = "dB",
        subtle: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._min = float(min_val)
        self._max = float(max_val)
        self._step = float(step) if step > 0 else 1.0
        self._unit = unit
        if self._step >= 1.0:
            self._scale = 1
            single_step = max(1, int(round(self._step)))
            page_step = max(single_step, single_step * 2)
        else:
            self._scale = max(1, int(round(1.0 / self._step)))
            single_step = 1
            page_step = self._scale

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(12)

        self._name_label = QLabel(label)
        self._name_label.setObjectName("mutedLabel" if subtle else "sliderName")
        self._name_label.setMinimumWidth(122)
        layout.addWidget(self._name_label)

        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setMinimum(int(round(self._min * self._scale)))
        self._slider.setMaximum(int(round(self._max * self._scale)))
        self._slider.setSingleStep(single_step)
        self._slider.setPageStep(page_step)
        self._slider.setMinimumHeight(28)
        self._slider.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._slider.valueChanged.connect(self._update_value_label)
        layout.addWidget(self._slider, 1)

        self._value_label = QLabel()
        self._value_label.setObjectName("sliderValue")
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._value_label)

        self._update_value_label(self._slider.value())

    @property
    def slider(self) -> QSlider:
        return self._slider

    def value(self) -> float:
        return self._slider.value() / self._scale

    def set_value(self, val: float) -> None:
        clamped = max(self._min, min(self._max, float(val)))
        raw = int(round(clamped * self._scale))
        prev = self._slider.blockSignals(True)
        self._slider.setValue(raw)
        self._slider.blockSignals(prev)
        self._update_value_label(raw)

    def _update_value_label(self, raw: int) -> None:
        val = raw / self._scale
        if self._unit == "dB":
            sign = "+" if val > 0 else ""
            if abs(val - round(val)) < 1e-4:
                self._value_label.setText(f"{sign}{int(round(val))} dB")
            else:
                self._value_label.setText(f"{sign}{val:.1f} dB")
        elif self._unit == "%":
            self._value_label.setText(f"{int(round(val))}%")
        elif self._unit == "ms":
            self._value_label.setText(f"{int(round(val))} ms")
        else:
            self._value_label.setText(f"{val:.1f} {self._unit}")


class MainWindow(QMainWindow):
    """SoundTune main window with live EQ curve, profiles, leveling, and status."""

    def __init__(
        self,
        settings_manager: SettingsManager | None = None,
        profile_manager: ProfileManager | None = None,
        apo_manager: APOConfigManager | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._logger = get_logger("soundtune.ui")
        self._settings = settings_manager or SettingsManager()
        self._profiles = profile_manager or ProfileManager()
        self._apo_override_manager = apo_manager
        custom_profiles = self._settings.get("custom_profiles") or {}
        if isinstance(custom_profiles, dict):
            for name, values in custom_profiles.items():
                if isinstance(values, dict):
                    self._profiles.add_profile(str(name), values)

        self._devices: list[AudioDevice] = []
        self._selected_device: str | None = self._settings.get("selected_device")
        self._selected_device_id: str | None = self._settings.get("selected_device_id")
        self._preferred_device: str | None = self._selected_device
        self._preferred_device_id: str | None = self._selected_device_id
        self._active_profile: str = str(
            self._settings.get("active_profile") or self._settings.get("default_profile") or "Movie"
        )
        self._device_disconnected = False
        self._apo_missing = False
        self._apo_write_error: str | None = None
        self._cable_missing = False
        self._loading = False
        self._direct_error: str | None = None
        self._direct_retry_target: str | None = None
        self._direct_retry_attempts = 0
        self._allow_close = False
        self._app_switch_previous: tuple[str, dict] | None = None
        self._auto_sound_active = False
        self._ab_bypass_active = False
        self._session_started_at = time.monotonic()
        self._usage_logger = UsageLogger()
        self._calibration_store = CalibrationStore()
        self._preset_library = PresetLibrary()
        self._auto_learning = TargetLearning()
        self._auto_classifier = ContentClassifier()
        self._auto_target_selector = TargetSelector(
            library=self._preset_library,
            learning=self._auto_learning,
        )
        self._auto_controller = AutoSoundController()
        self._direct_engine = RealtimeAudioEngine(
            input_device_name=DEFAULT_BRIDGE_INPUT,
            on_error=self._on_direct_engine_error,
        )

        self._auto_timer = QTimer(self)
        self._auto_timer.setInterval(1500)
        self._auto_timer.timeout.connect(self._on_auto_sound_tick)

        self._auto_fade_timer = QTimer(self)
        self._auto_fade_timer.setSingleShot(True)
        self._auto_fade_timer.setInterval(300)
        self._auto_fade_timer.timeout.connect(self._apply_to_apo)

        self._engine_retry_timer = QTimer(self)
        self._engine_retry_timer.setSingleShot(True)
        self._engine_retry_timer.setInterval(5000)
        self._engine_retry_timer.timeout.connect(self._retry_direct_engine)

        # Debounce timer for live APO apply so slider dragging stays smooth.
        self._apply_timer = QTimer(self)
        self._apply_timer.setSingleShot(True)
        self._apply_timer.setInterval(APPLY_DEBOUNCE_MS)
        self._apply_timer.timeout.connect(self._apply_to_apo)

        # Periodic device check timer (never crashes, handles Bluetooth disconnect/reconnect).
        self._device_timer = QTimer(self)
        self._device_timer.setInterval(DEVICE_POLL_MS)
        self._device_timer.timeout.connect(self._poll_devices)

        self.setWindowTitle(f"{APP_NAME}")
        self.setMinimumSize(620, 680)
        self.resize(700, 790)

        self._build_ui()
        self._rebuild_band_controls("10")
        self._tray = SystemTrayController(
            parent=self,
            profiles=[str(profile.get("name", "")) for profile in self._profiles.list_profiles()],
            active_profile=lambda: self._active_profile,
            processing_enabled=lambda: self._power_btn.isChecked(),
            on_show=self._show_from_tray,
            on_quit=self._quit_from_tray,
            on_toggle_processing=self._power_btn.setChecked,
            on_select_profile=self._on_profile_selected,
        )
        self._app_monitor = ActiveAudioAppMonitor(self)
        self._app_monitor.apps_detected.connect(self._on_active_audio_apps)
        self._hotkey_manager = GlobalHotkeyManager(self._on_global_hotkey)
        app = QApplication.instance()
        if app is not None:
            app.setQuitOnLastWindowClosed(not self._tray.is_available)
        self._apply_theme()
        self._load_state_into_ui()
        self._refresh_devices(initial=True)
        self._check_apo_status()
        self._update_status_bar()
        self._configure_app_switching()
        self._configure_hotkeys()
        self._schedule_apply()

        self._device_timer.start()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll, 1)

        content = QWidget()
        scroll.setWidget(content)
        main_layout = QVBoxLayout(content)
        main_layout.setContentsMargins(20, 18, 20, 18)
        main_layout.setSpacing(14)

        # Top bar: App name, On/Off toggle, Output device picker, Settings button
        top_bar = QHBoxLayout()
        top_bar.setSpacing(12)

        self._title_label = QLabel(APP_NAME)
        self._title_label.setObjectName("appTitle")
        top_bar.addWidget(self._title_label)

        self._power_btn = QPushButton("ON")
        self._power_btn.setObjectName("powerButton")
        self._power_btn.setCheckable(True)
        self._power_btn.setChecked(True)
        self._power_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._power_btn.setToolTip("Turn sound processing on or off while keeping your settings")
        self._power_btn.toggled.connect(self._on_power_toggled)
        top_bar.addWidget(self._power_btn)

        top_bar.addStretch(1)

        self._device_combo = QComboBox()
        self._device_combo.setMinimumWidth(220)
        self._device_combo.setMaximumWidth(320)
        self._device_combo.setToolTip(
            "Choose the physical speaker or soundbar for Direct Engine output. "
            "Route source audio to Line 1 (Virtual Audio Cable) in Windows; do not choose Line 1 here."
        )
        self._device_combo.currentIndexChanged.connect(self._on_device_changed)
        top_bar.addWidget(self._device_combo)

        self._movie_night_btn = QPushButton("Movie Night")
        self._movie_night_btn.setObjectName("linkButton")
        self._movie_night_btn.setToolTip(
            "Use the Night profile with -2 dB loudness on the current output"
        )
        self._movie_night_btn.setAccessibleName("Movie Night quick preset")
        self._movie_night_btn.clicked.connect(self._apply_movie_night_preset)
        top_bar.addWidget(self._movie_night_btn)

        self._ab_btn = QPushButton("A/B")
        self._ab_btn.setObjectName("linkButton")
        self._ab_btn.setCheckable(True)
        self._ab_btn.setChecked(False)
        self._ab_btn.setAccessibleName("A/B compare processed vs original")
        self._ab_btn.setToolTip("Compare processed sound against unprocessed original audio")
        self._ab_btn.toggled.connect(self._on_ab_toggled)
        top_bar.addWidget(self._ab_btn)

        self._room_noise_btn = QPushButton("Room")
        self._room_noise_btn.setObjectName("linkButton")
        self._room_noise_btn.setAccessibleName("Check room noise")
        self._room_noise_btn.setToolTip("Measure room noise (asks microphone permission first)")
        self._room_noise_btn.clicked.connect(self._on_check_ambient_noise)
        top_bar.addWidget(self._room_noise_btn)

        self._settings_btn = QPushButton("⚙")
        self._settings_btn.setObjectName("iconButton")
        self._settings_btn.setToolTip("Settings")
        self._settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._settings_btn.clicked.connect(self._open_settings)
        top_bar.addWidget(self._settings_btn)

        main_layout.addLayout(top_bar)

        # Missing Equalizer APO banner
        self._apo_banner = QFrame()
        self._apo_banner.setObjectName("bannerWarning")
        apo_layout = QHBoxLayout(self._apo_banner)
        apo_layout.setContentsMargins(14, 10, 14, 10)
        apo_layout.setSpacing(10)

        apo_text = QLabel(
            "Equalizer APO is needed to apply sound changes. "
            "Install it, enable your speaker in its Configurator, then click Check again."
        )
        apo_text.setWordWrap(True)
        apo_layout.addWidget(apo_text, 1)

        apo_link_btn = QPushButton("Download")
        apo_link_btn.setObjectName("linkButton")
        apo_link_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        apo_link_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(APO_DOWNLOAD_URL)))
        apo_layout.addWidget(apo_link_btn)

        apo_recheck_btn = QPushButton("Check again")
        apo_recheck_btn.clicked.connect(self._recheck_apo)
        apo_layout.addWidget(apo_recheck_btn)

        self._apo_banner.setVisible(False)
        main_layout.addWidget(self._apo_banner)

        self._apo_mode_notice = QFrame()
        self._apo_mode_notice.setObjectName("bannerWarning")
        apo_mode_layout = QHBoxLayout(self._apo_mode_notice)
        apo_mode_layout.setContentsMargins(14, 10, 14, 10)
        self._apo_mode_label = QLabel(
            "EQ only: limiter and leveling are not active in Equalizer APO mode."
        )
        self._apo_mode_label.setWordWrap(True)
        apo_mode_layout.addWidget(self._apo_mode_label)
        self._apo_mode_notice.setVisible(False)
        main_layout.addWidget(self._apo_mode_notice)

        self._apo_write_banner = QFrame()
        self._apo_write_banner.setObjectName("bannerWarning")
        apo_write_layout = QHBoxLayout(self._apo_write_banner)
        apo_write_layout.setContentsMargins(14, 10, 14, 10)
        apo_write_layout.setSpacing(10)

        self._apo_write_label = QLabel("")
        self._apo_write_label.setWordWrap(True)
        apo_write_layout.addWidget(self._apo_write_label, 1)

        self._apo_admin_btn = QPushButton("Restart as administrator")
        self._apo_admin_btn.clicked.connect(self._restart_as_admin)
        apo_write_layout.addWidget(self._apo_admin_btn)

        self._apo_write_banner.setVisible(False)
        main_layout.addWidget(self._apo_write_banner)

        self._cable_banner = QFrame()
        self._cable_banner.setObjectName("bannerWarning")
        cable_layout = QHBoxLayout(self._cable_banner)
        cable_layout.setContentsMargins(14, 10, 14, 10)
        cable_layout.setSpacing(10)

        cable_text = QLabel(
            "VB-Audio Virtual Cable is needed for the Direct Engine. "
            "Install it, then click Check again."
        )
        cable_text.setWordWrap(True)
        cable_layout.addWidget(cable_text, 1)

        cable_download_btn = QPushButton("Download")
        cable_download_btn.setObjectName("linkButton")
        cable_download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cable_download_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(VIRTUAL_CABLE_DOWNLOAD_URL))
        )
        cable_layout.addWidget(cable_download_btn)

        cable_recheck_btn = QPushButton("Check again")
        cable_recheck_btn.clicked.connect(self._recheck_virtual_cable)
        cable_layout.addWidget(cable_recheck_btn)

        self._cable_banner.setVisible(False)
        main_layout.addWidget(self._cable_banner)

        # Disconnected device warning banner
        self._disconnect_banner = QFrame()
        self._disconnect_banner.setObjectName("bannerWarning")
        disc_layout = QHBoxLayout(self._disconnect_banner)
        disc_layout.setContentsMargins(14, 10, 14, 10)
        disc_layout.setSpacing(10)

        self._disconnect_label = QLabel(
            "Your selected speaker is disconnected. SoundTune is waiting for it to return."
        )
        self._disconnect_label.setWordWrap(True)
        disc_layout.addWidget(self._disconnect_label, 1)

        disc_refresh_btn = QPushButton("Refresh")
        disc_refresh_btn.clicked.connect(lambda: self._refresh_devices(initial=False))
        disc_layout.addWidget(disc_refresh_btn)

        self._disconnect_banner.setVisible(False)
        main_layout.addWidget(self._disconnect_banner)

        # Four-tab workspace: Manual, Auto Sound, Calibration, Presets
        self._tabs = QTabWidget()
        self._tabs.setAccessibleName("Main sections")
        main_layout.addWidget(self._tabs, 1)

        manual_scroll = QScrollArea()
        manual_scroll.setWidgetResizable(True)
        manual_scroll.setFrameShape(QFrame.Shape.NoFrame)
        manual_content = QWidget()
        manual_scroll.setWidget(manual_content)
        manual_layout = QVBoxLayout(manual_content)
        manual_layout.setContentsMargins(0, 4, 0, 4)
        manual_layout.setSpacing(14)

        # Auto Sound lock banner on Manual tab (§5)
        self._auto_manual_banner = QFrame()
        self._auto_manual_banner.setObjectName("bannerWarning")
        auto_banner_layout = QHBoxLayout(self._auto_manual_banner)
        auto_banner_layout.setContentsMargins(14, 10, 14, 10)
        auto_banner_label = QLabel(
            "Auto Sound is controlling EQ. Turn it off to edit manually."
        )
        auto_banner_label.setWordWrap(True)
        auto_banner_layout.addWidget(auto_banner_label, 1)
        use_manual_inline_btn = QPushButton("Use my settings")
        use_manual_inline_btn.clicked.connect(self._on_use_my_settings)
        auto_banner_layout.addWidget(use_manual_inline_btn)
        self._auto_manual_banner.setVisible(False)
        manual_layout.addWidget(self._auto_manual_banner)

        # Profile row
        profiles = self._profiles.list_profiles()
        self._profile_row = ProfileCardRow(profiles, active_profile=self._active_profile)
        self._profile_row.profile_selected.connect(self._on_profile_selected)
        manual_layout.addWidget(self._profile_row)

        # Live EQ curve graph
        self._eq_curve = EQCurveWidget()
        manual_layout.addWidget(self._eq_curve)

        # EQ sliders card
        eq_card = QFrame()
        eq_card.setObjectName("card")
        eq_layout = QVBoxLayout(eq_card)
        eq_layout.setContentsMargins(18, 14, 18, 14)
        eq_layout.setSpacing(8)

        eq_header = QHBoxLayout()
        eq_title = QLabel("Sound Balance")
        eq_title.setObjectName("sectionTitle")
        eq_header.addWidget(eq_title)
        eq_header.addStretch(1)

        self._reset_profile_btn = QPushButton("Reset to profile")
        self._reset_profile_btn.setToolTip("Undo tweaks and restore this profile's starting values")
        self._reset_profile_btn.clicked.connect(self._on_reset_to_profile)
        eq_header.addWidget(self._reset_profile_btn)

        self._save_profile_btn = QPushButton("Save profile")
        self._save_profile_btn.setAccessibleName("Save custom profile")
        self._save_profile_btn.clicked.connect(self._on_save_custom_profile)
        eq_header.addWidget(self._save_profile_btn)
        eq_layout.addLayout(eq_header)

        mode_row = QHBoxLayout()
        mode_label = QLabel("EQ view")
        mode_label.setAccessibleName("EQ band view")
        mode_row.addWidget(mode_label)
        self._eq_mode_combo = QComboBox()
        self._eq_mode_combo.setAccessibleName("EQ view")
        self._eq_mode_combo.addItem("10 bands", "10")
        self._eq_mode_combo.addItem("31 bands", "31")
        self._eq_mode_combo.currentIndexChanged.connect(self._on_eq_mode_changed)
        mode_row.addWidget(self._eq_mode_combo)
        mode_row.addStretch(1)
        eq_layout.addLayout(mode_row)

        bass_row = QHBoxLayout()
        bass_label = QLabel("Bass level")
        bass_label.setAccessibleName("Bass level")
        bass_row.addWidget(bass_label)
        self._bass_low_btn = QPushButton("Low")
        self._bass_mid_btn = QPushButton("Mid")
        self._bass_high_btn = QPushButton("High")
        for button in (self._bass_low_btn, self._bass_mid_btn, self._bass_high_btn):
            button.setCheckable(True)
            button.setAccessibleName(f"{button.text()} bass level")
        self._bass_low_btn.clicked.connect(lambda: self._on_bass_level_selected("low"))
        self._bass_mid_btn.clicked.connect(lambda: self._on_bass_level_selected("mid"))
        self._bass_high_btn.clicked.connect(lambda: self._on_bass_level_selected("high"))
        bass_row.addWidget(self._bass_low_btn)
        bass_row.addWidget(self._bass_mid_btn)
        bass_row.addWidget(self._bass_high_btn)
        bass_row.addStretch(1)
        eq_layout.addLayout(bass_row)

        self._band_panel = QWidget()
        self._band_grid = QGridLayout(self._band_panel)
        self._band_grid.setContentsMargins(0, 4, 0, 4)
        self._band_grid.setHorizontalSpacing(10)
        self._band_grid.setVerticalSpacing(8)
        eq_layout.addWidget(self._band_panel)
        self._band_sliders: dict[float, QSlider] = {}
        self._band_spinboxes: dict[float, QDoubleSpinBox] = {}
        self._active_band_frequencies: tuple[float, ...] = BAND_10_FREQS
        self._building_band_controls = False

        self._bass_row = _LabeledSliderRow("Bass", BASS_MIN_DB, BASS_MAX_DB, step=0.5, unit="dB")
        self._mid_row = _LabeledSliderRow("Mid", MID_MIN_DB, MID_MAX_DB, step=0.5, unit="dB")
        self._treble_row = _LabeledSliderRow("Treble", TREBLE_MIN_DB, TREBLE_MAX_DB, step=0.5, unit="dB")
        self._loudness_row = _LabeledSliderRow(
            "Loudness", LOUDNESS_MIN_DB, LOUDNESS_MAX_DB, step=0.5, unit="dB"
        )
        self._dialogue_row = _LabeledSliderRow(
            "Voice clarity", DIALOGUE_MIN_DB, DIALOGUE_MAX_DB, step=0.5, unit="dB", subtle=True
        )

        for row in (
            self._bass_row,
            self._mid_row,
            self._treble_row,
            self._loudness_row,
            self._dialogue_row,
        ):
            row.slider.valueChanged.connect(self._on_eq_control_changed)
            eq_layout.addWidget(row)
        for row in (
            self._bass_row,
            self._mid_row,
            self._treble_row,
            self._dialogue_row,
        ):
            row.setVisible(False)

        self._eq_card = eq_card
        manual_layout.addWidget(eq_card)

        # Volume leveling & limiter card
        vol_card = QFrame()
        vol_card.setObjectName("card")
        vol_layout = QVBoxLayout(vol_card)
        vol_layout.setContentsMargins(18, 14, 18, 14)
        vol_layout.setSpacing(8)

        vol_title = QLabel("Volume Comfort")
        vol_title.setObjectName("sectionTitle")
        vol_layout.addWidget(vol_title)

        self._leveling_cb = QCheckBox("Even out volume")
        self._leveling_cb.setToolTip(
            "Gently lifts quiet scenes and softens loud passages over time"
        )
        self._leveling_cb.toggled.connect(self._on_vol_control_changed)
        vol_layout.addWidget(self._leveling_cb)

        self._leveling_strength_row = _LabeledSliderRow(
            "Strength", 0, 100, step=5, unit="%", subtle=True
        )
        self._leveling_strength_row.slider.valueChanged.connect(self._on_vol_control_changed)
        vol_layout.addWidget(self._leveling_strength_row)

        self._limiter_cb = QCheckBox("Prevent sudden jumps")
        self._limiter_cb.setToolTip(
            "Stops sudden explosions, ads, or loud bursts from hurting your ears"
        )
        self._limiter_cb.toggled.connect(self._on_vol_control_changed)
        vol_layout.addWidget(self._limiter_cb)

        # Collapsible Advanced section for Limiter threshold & release
        self._adv_toggle = QToolButton()
        self._adv_toggle.setObjectName("sectionToggle")
        self._adv_toggle.setText("Advanced")
        self._adv_toggle.setCheckable(True)
        self._adv_toggle.setChecked(False)
        self._adv_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self._adv_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._adv_toggle.toggled.connect(self._toggle_limiter_advanced)
        vol_layout.addWidget(self._adv_toggle)

        self._adv_limiter_panel = QWidget()
        adv_lim_layout = QVBoxLayout(self._adv_limiter_panel)
        adv_lim_layout.setContentsMargins(16, 2, 0, 2)
        adv_lim_layout.setSpacing(6)

        self._limiter_thresh_row = _LabeledSliderRow(
            "Ceiling", LIMITER_THRESH_MIN_DB, LIMITER_THRESH_MAX_DB, step=0.5, unit="dB", subtle=True
        )
        self._limiter_release_row = _LabeledSliderRow(
            "Recovery", LIMITER_RELEASE_MIN_MS, LIMITER_RELEASE_MAX_MS, step=10, unit="ms", subtle=True
        )
        self._limiter_thresh_row.slider.valueChanged.connect(self._on_vol_control_changed)
        self._limiter_release_row.slider.valueChanged.connect(self._on_vol_control_changed)
        adv_lim_layout.addWidget(self._limiter_thresh_row)
        adv_lim_layout.addWidget(self._limiter_release_row)

        self._adv_limiter_panel.setVisible(False)
        vol_layout.addWidget(self._adv_limiter_panel)

        self._vol_card = vol_card
        manual_layout.addWidget(vol_card)
        manual_layout.addStretch(1)
        self._tabs.addTab(manual_scroll, "Manual")

        # Auto Sound tab (Stage 6)
        self._auto_sound_tab = AutoSoundTab()
        self._auto_sound_tab.toggled_requested.connect(self._on_auto_sound_toggled)
        self._auto_sound_tab.use_manual_requested.connect(self._on_use_my_settings)
        self._auto_sound_tab.reset_learning_requested.connect(self._on_reset_auto_learning)
        self._tabs.addTab(self._auto_sound_tab, "Auto Sound")

        # Calibration tab (Stage 4)
        self._calibration_tab = CalibrationTab(
            get_device_name=lambda: self._selected_device or "default speaker",
            is_auto_sound_on=lambda: self._auto_sound_active,
            store=self._calibration_store,
        )
        self._tabs.addTab(self._calibration_tab, "Calibration")

        # Presets tab (Stage 5)
        self._presets_tab = PresetsTab(
            get_device_name=lambda: self._selected_device or "All devices",
            library=self._preset_library,
        )
        self._tabs.addTab(self._presets_tab, "Presets")

        # Bottom status bar
        bottom_bar = QFrame()
        bottom_bar.setObjectName("bottomBar")
        bottom_layout = QHBoxLayout(bottom_bar)
        bottom_layout.setContentsMargins(20, 9, 20, 9)

        self._status_label = QLabel("")
        self._status_label.setObjectName("statusLabel")
        bottom_layout.addWidget(self._status_label, 1)

        self._preamp_label = QLabel("")
        self._preamp_label.setObjectName("mutedLabel")
        self._preamp_label.setAccessibleName("Preamp and headroom")
        bottom_layout.addWidget(self._preamp_label)

        outer.addWidget(bottom_bar)

    # ------------------------------------------------------------------
    # Precise EQ bands
    # ------------------------------------------------------------------
    def _rebuild_band_controls(self, mode: str) -> None:
        if mode == "31":
            frequencies: tuple[float, ...] = tuple(STANDARD_31_FREQS)
        else:
            frequencies = tuple(float(freq) for freq in BAND_10_FREQS)

        self._active_band_frequencies = frequencies
        self._building_band_controls = True
        while self._band_grid.count():
            item = self._band_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._band_sliders.clear()
        self._band_spinboxes.clear()

        columns = 5 if mode == "31" else 2
        for index, freq in enumerate(frequencies):
            row = (index // columns) * 3
            column = index % columns

            label = QLabel(self._format_eq_frequency(freq))
            label.setAccessibleName(f"Frequency {self._format_eq_frequency(freq)}")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._band_grid.addWidget(label, row, column)

            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(int(EQ_MIN_DB * 10), int(EQ_MAX_DB * 10))
            slider.setSingleStep(5)
            slider.setPageStep(10)
            slider.setAccessibleName(
                f"Gain at {self._format_eq_frequency(freq)}"
            )
            slider.valueChanged.connect(
                lambda value, f=freq: self._on_band_slider_changed(f, value)
            )
            slider.sliderReleased.connect(
                lambda f=freq: self._on_band_slider_released(f)
            )
            self._band_grid.addWidget(slider, row + 1, column)
            self._band_sliders[freq] = slider

            spin = QDoubleSpinBox()
            spin.setRange(EQ_MIN_DB, EQ_MAX_DB)
            spin.setDecimals(1)
            spin.setSingleStep(0.5)
            spin.setSuffix(" dB")
            spin.setAccessibleName(
                f"Exact gain at {self._format_eq_frequency(freq)}"
            )
            spin.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            spin.customContextMenuRequested.connect(
                lambda _pos, f=freq, s=spin: self._show_band_reset_menu(f, s)
            )
            spin.editingFinished.connect(
                lambda f=freq, s=spin: self._on_band_typed_changed(f, s)
            )
            self._band_grid.addWidget(spin, row + 2, column)
            self._band_spinboxes[freq] = spin

        self._building_band_controls = False

    @staticmethod
    def _format_eq_frequency(freq: float) -> str:
        if freq >= 1000:
            value = freq / 1000
            return f"{value:g} kHz"
        if freq.is_integer():
            return f"{int(freq)} Hz"
        return f"{freq:g} Hz"

    def _current_band_gains(self) -> dict[float, float]:
        return {
            freq: float(self._band_spinboxes[freq].value())
            for freq in self._active_band_frequencies
        }

    def _set_band_gains(self, gains: dict[float, float]) -> None:
        self._building_band_controls = True
        try:
            for freq in self._active_band_frequencies:
                gain = float(gains.get(freq, gains.get(str(freq), 0.0)))
                gain = max(EQ_MIN_DB, min(EQ_MAX_DB, gain))
                if freq in self._band_sliders:
                    self._band_sliders[freq].setValue(int(round(gain * 10)))
                if freq in self._band_spinboxes:
                    self._band_spinboxes[freq].setValue(gain)
        finally:
            self._building_band_controls = False
        self._sync_eq_curve()

    def _on_eq_mode_changed(self, _index: int) -> None:
        mode = str(self._eq_mode_combo.currentData() or "10")
        old_mode = "31" if mode == "10" and getattr(self, "_eq_mode_last", "10") == "31" else "10"
        self._eq_mode_last = mode
        old_gains = self._current_band_gains()
        if old_gains:
            if mode == "31":
                new_gains = interpolate_bands(
                    tuple(old_gains), tuple(old_gains.values()), STANDARD_31_FREQS
                )
            else:
                new_gains = {}
                for freq in BAND_10_FREQS:
                    nearest = min(old_gains, key=lambda f: abs(math.log10(f) - math.log10(freq)))
                    new_gains[float(freq)] = old_gains[nearest]
        else:
            new_gains = {}
        self._rebuild_band_controls(mode)
        self._set_band_gains(new_gains)
        self._save_current_overrides()
        self._schedule_apply()

    def _on_band_slider_changed(self, freq: float, value: int) -> None:
        if self._building_band_controls:
            return
        gain = value / 10.0
        spin = self._band_spinboxes.get(freq)
        if spin is not None:
            spin.blockSignals(True)
            spin.setValue(gain)
            spin.blockSignals(False)
        self._sync_eq_curve()

    def _on_band_slider_released(self, freq: float) -> None:
        if self._building_band_controls:
            return
        self._save_current_overrides()
        self._schedule_apply()

    def _on_band_typed_changed(self, freq: float, spin: QDoubleSpinBox) -> None:
        if self._building_band_controls:
            return
        gain = float(spin.value())
        slider = self._band_sliders.get(freq)
        if slider is not None:
            slider.blockSignals(True)
            slider.setValue(int(round(gain * 10)))
            slider.blockSignals(False)
        self._sync_eq_curve()
        self._save_current_overrides()
        self._schedule_apply()

    def _show_band_reset_menu(self, freq: float, spin: QDoubleSpinBox) -> None:
        menu = QMenu(self)
        reset_action = menu.addAction(
            f"Reset {self._format_eq_frequency(freq)} to profile"
        )
        reset_action.triggered.connect(lambda: self._reset_band_to_profile(freq, spin))
        menu.exec(spin.mapToGlobal(spin.rect().bottomLeft()))

    def _reset_band_to_profile(self, freq: float, spin: QDoubleSpinBox) -> None:
        preset = self._profiles.get_profile(self._active_profile)
        eq_bands = preset.get("eq_bands")
        mode = str(self._eq_mode_combo.currentData() or "10")
        gains = eq_bands.get(mode) if isinstance(eq_bands, dict) else None
        gain = float(gains.get(freq, gains.get(str(freq), 0.0))) if isinstance(gains, dict) else 0.0
        spin.setValue(gain)
        slider = self._band_sliders.get(freq)
        if slider is not None:
            slider.setValue(int(round(gain * 10)))
        self._sync_eq_curve()
        self._save_current_overrides()
        self._schedule_apply()

    def _on_bass_level_selected(self, level: str) -> None:
        key = f"bass_{level}_db"
        gain = float(self._settings.get(key, {"low": -3.0, "mid": 0.0, "high": 4.0}[level]))
        gain = max(EQ_MIN_DB, min(EQ_MAX_DB, gain))
        gains = self._current_band_gains()
        mode = str(self._eq_mode_combo.currentData() or "10")
        frequencies = (
            (63.0, 80.0, 100.0, 125.0, 160.0, 200.0, 250.0)
            if mode == "31"
            else (62.0, 125.0, 250.0)
        )
        for freq in frequencies:
            nearest = min(gains, key=lambda f: abs(math.log10(f) - math.log10(freq)))
            gains[nearest] = gain
        self._set_band_gains(gains)
        self._sync_bass_button_state(level)
        self._save_current_overrides()
        self._schedule_apply()

    def _step_bass(self, steps: int) -> None:
        gains = self._current_band_gains()
        mode = str(self._eq_mode_combo.currentData() or "10")
        frequencies = (
            (63.0, 80.0, 100.0, 125.0, 160.0, 200.0, 250.0)
            if mode == "31"
            else (62.0, 125.0, 250.0)
        )
        for freq in frequencies:
            nearest = min(gains, key=lambda f: abs(math.log10(f) - math.log10(freq)))
            gains[nearest] = max(
                EQ_MIN_DB,
                min(EQ_MAX_DB, float(gains[nearest]) + steps),
            )
        self._set_band_gains(gains)
        self._sync_bass_button_state(None)
        self._save_current_overrides()
        self._schedule_apply()

    def _sync_bass_button_state(self, selected: str | None) -> None:
        for level, button in (
            ("low", self._bass_low_btn),
            ("mid", self._bass_mid_btn),
            ("high", self._bass_high_btn),
        ):
            button.blockSignals(True)
            button.setChecked(level == selected)
            button.blockSignals(False)

    # ------------------------------------------------------------------
    # Theme
    # ------------------------------------------------------------------
    def _is_dark_theme(self) -> bool:
        theme = str(self._settings.get("theme", "dark")).lower()
        if theme == "light":
            return False
        if theme == "system":
            app = QApplication.instance()
            if app is not None:
                win_color = app.palette().color(QPalette.ColorRole.Window)
                return win_color.lightness() < 128
        return True

    def _apply_theme(self) -> None:
        dark = self._is_dark_theme()
        self.setStyleSheet(_build_stylesheet(dark))
        self._eq_curve.set_dark_theme(dark)
        self._calibration_tab.set_dark_theme(dark)
        self._presets_tab.set_dark_theme(dark)

    # ------------------------------------------------------------------
    # State Load / Save
    # ------------------------------------------------------------------
    def _get_apo_manager(self) -> APOConfigManager:
        if self._apo_override_manager is not None:
            return self._apo_override_manager
        custom_path = self._settings.get("apo_config_path")
        cfg_path = get_apo_config_path(custom_path) if custom_path else get_apo_config_path()
        return APOConfigManager(config_path=cfg_path)

    def _current_audio_settings(self) -> dict:
        return {
            "bass_db": self._bass_row.value(),
            "mid_db": self._mid_row.value(),
            "treble_db": self._treble_row.value(),
            "dialogue_db": self._dialogue_row.value(),
            "loudness_db": self._loudness_row.value(),
            "leveling_enabled": self._leveling_cb.isChecked(),
            "leveling_strength": self._leveling_strength_row.value() / 100.0,
            "limiter_enabled": self._limiter_cb.isChecked(),
            "limiter_threshold_db": self._limiter_thresh_row.value(),
            "limiter_release_ms": float(self._limiter_release_row.value()),
            "eq_mode": str(self._eq_mode_combo.currentData() or "10"),
            "eq_bands": {
                str(freq): gain
                for freq, gain in self._current_band_gains().items()
            },
        }

    def _load_values_into_controls(self, values: dict) -> None:
        self._loading = True
        try:
            self._bass_row.set_value(values.get("bass_db", 0.0))
            self._mid_row.set_value(values.get("mid_db", 0.0))
            self._treble_row.set_value(values.get("treble_db", 0.0))
            self._dialogue_row.set_value(values.get("dialogue_db", 0.0))
            self._loudness_row.set_value(values.get("loudness_db", 0.0))

            leveling_on = bool(values.get("leveling_enabled", False))
            self._leveling_cb.setChecked(leveling_on)
            self._leveling_strength_row.set_value(float(values.get("leveling_strength", 0.0)) * 100.0)
            self._leveling_strength_row.slider.setEnabled(leveling_on)

            limiter_on = bool(values.get("limiter_enabled", False))
            self._limiter_cb.setChecked(limiter_on)
            self._limiter_thresh_row.set_value(values.get("limiter_threshold_db", -3.0))
            self._limiter_release_row.set_value(values.get("limiter_release_ms", 150.0))
            self._limiter_thresh_row.slider.setEnabled(limiter_on)
            self._limiter_release_row.slider.setEnabled(limiter_on)

            mode = str(values.get("eq_mode", "10"))
            if mode not in ("10", "31"):
                mode = "10"
            eq_bands = values.get("eq_bands")
            gains: dict | None = None
            if isinstance(eq_bands, dict):
                nested = eq_bands.get(mode)
                if isinstance(nested, dict):
                    gains = nested
                elif eq_bands:
                    gains = eq_bands
            if gains is None:
                gains = {}

            self._eq_mode_combo.blockSignals(True)
            idx = self._eq_mode_combo.findData(mode)
            self._eq_mode_combo.setCurrentIndex(max(0, idx))
            self._eq_mode_combo.blockSignals(False)
            self._rebuild_band_controls(mode)
            self._set_band_gains(gains)
        finally:
            self._loading = False

        self._sync_eq_curve()

    def _load_state_into_ui(self) -> None:
        enabled = bool(self._settings.get("enabled", True))
        self._power_btn.blockSignals(True)
        self._power_btn.setChecked(enabled)
        self._power_btn.setText("ON" if enabled else "OFF")
        self._power_btn.blockSignals(False)

        device_record = self._device_profile_record()
        self._active_profile = str(
            (device_record or {}).get("active_profile")
            or self._settings.get("active_profile")
            or self._settings.get("default_profile")
            or "Movie"
        )
        self._profile_row.set_active_profile(self._active_profile)

        base_values = self._profiles.get_profile(self._active_profile)
        if device_record is not None:
            device_overrides = device_record.get("profiles", {})
            profile_values = (
                device_overrides.get(self._active_profile)
                if isinstance(device_overrides, dict)
                else None
            )
            merged = (
                {**base_values, **profile_values}
                if isinstance(profile_values, dict)
                else base_values
            )
        else:
            overrides = self._settings.get("overrides") or {}
            if isinstance(overrides, dict):
                # Support both flat dict and nested {profile_name: dict} formats cleanly.
                if self._active_profile in overrides and isinstance(overrides[self._active_profile], dict):
                    merged = {**base_values, **overrides[self._active_profile]}
                elif any(k in base_values for k in overrides):
                    merged = {**base_values, **overrides}
                else:
                    merged = base_values
            else:
                merged = base_values

        self._load_values_into_controls(merged)
        self._eq_curve.set_enabled_state(enabled)

    def _save_current_overrides(self) -> None:
        current = self._current_audio_settings()
        values = {
            "active_profile": self._active_profile,
            "enabled": self._power_btn.isChecked(),
            "selected_device": self._selected_device,
            "selected_device_id": self._selected_device_id,
            "overrides": current,
        }
        if self._selected_device_id:
            device_profiles = self._settings.get("device_profiles") or {}
            if not isinstance(device_profiles, dict):
                device_profiles = {}
            record = device_profiles.get(self._selected_device_id)
            if not isinstance(record, dict):
                record = {"profiles": {}}
            profile_values = record.get("profiles")
            if not isinstance(profile_values, dict):
                profile_values = {}
            profile_values[self._active_profile] = current
            record.update(
                {
                    "active_profile": self._active_profile,
                    "profiles": profile_values,
                }
            )
            device_profiles[self._selected_device_id] = record
            values["device_profiles"] = device_profiles
        self._settings.update(values)

    def _device_profile_record(self) -> dict | None:
        if not self._selected_device_id:
            return None
        device_profiles = self._settings.get("device_profiles")
        if not isinstance(device_profiles, dict):
            return None
        record = device_profiles.get(self._selected_device_id)
        return record if isinstance(record, dict) else None

    def _profile_values_for_device(self, profile_name: str) -> dict:
        base_values = self._profiles.get_profile(profile_name)
        record = self._device_profile_record()
        profiles = (record or {}).get("profiles", {})
        if isinstance(profiles, dict):
            stored = profiles.get(profile_name)
            if isinstance(stored, dict):
                return {**base_values, **stored}
        return base_values

    def _sync_eq_curve(self) -> None:
        self._eq_curve.set_gains(
            bass_db=self._bass_row.value(),
            mid_db=self._mid_row.value(),
            treble_db=self._treble_row.value(),
            dialogue_db=self._dialogue_row.value(),
        )
        self._eq_curve.set_band_gains(self._current_band_gains())
        self._eq_curve.set_enabled_state(self._power_btn.isChecked())

        try:
            lim = LimiterSettings(
                enabled=self._limiter_cb.isChecked(),
                threshold_db=self._limiter_thresh_row.value(),
                release_ms=float(self._limiter_release_row.value()),
                leveling_enabled=self._leveling_cb.isChecked(),
                leveling_strength=self._leveling_strength_row.value() / 100.0,
                loudness_db=self._loudness_row.value(),
            )
            preamp = calculate_safe_preamp(
                self._bass_row.value(),
                self._mid_row.value(),
                self._treble_row.value(),
                self._dialogue_row.value(),
                self._loudness_row.value(),
                lim,
            )
            sign = "+" if preamp > 0 else ""
            self._preamp_label.setText(f"Headroom {sign}{preamp:.1f} dB")
            if preamp < -0.05:
                tooltip = (
                    f"The output is reduced by {abs(preamp):.1f} dB of preamp/headroom "
                    "to keep the combined EQ and loudness from clipping."
                )
            elif preamp > 0.05:
                tooltip = (
                    f"The preamp/headroom is set to +{preamp:.1f} dB after the "
                    "safe clipping calculation."
                )
            else:
                tooltip = (
                    "No preamp/headroom reduction is needed for the current "
                    "EQ and loudness settings."
                )
            self._preamp_label.setToolTip(tooltip)
        except Exception:
            self._preamp_label.setText("")

    # ------------------------------------------------------------------
    # Event Handlers
    # ------------------------------------------------------------------
    def _on_power_toggled(self, checked: bool) -> None:
        self._power_btn.setText("ON" if checked else "OFF")
        self._eq_curve.set_enabled_state(checked)
        self._settings.set("enabled", bool(checked))
        self._tray.refresh_state()
        self._update_status_bar()
        self._schedule_apply()

    def _on_profile_selected(self, name: str) -> None:
        self._app_switch_previous = None
        self._activate_profile(name)

    def _apply_movie_night_preset(self) -> None:
        self._activate_profile("Night")
        self._loudness_row.set_value(-2.0)
        self._leveling_cb.setChecked(True)
        self._limiter_cb.setChecked(True)
        self._sync_bass_button_state("low")
        self._sync_eq_curve()
        self._save_current_overrides()
        self._schedule_apply()

    def _activate_profile(self, name: str) -> None:
        try:
            preset = self._profile_values_for_device(name)
        except Exception as exc:
            log_error(f"Could not load profile '{name}'", exc)
            return
        self._active_profile = name
        self._load_values_into_controls(preset)
        self._save_current_overrides()
        self._tray.refresh_state()
        self._update_status_bar()
        self._schedule_apply()

    def _on_reset_to_profile(self) -> None:
        try:
            preset = self._profiles.reset_profile_values(self._active_profile)
        except Exception as exc:
            log_error(f"Could not reset profile '{self._active_profile}'", exc)
            return
        self._load_values_into_controls(preset)
        self._save_current_overrides()
        self._schedule_apply()

    def _on_save_custom_profile(self) -> None:
        name, accepted = QInputDialog.getText(
            self,
            "Save custom profile",
            "Profile name:",
        )
        name = name.strip()
        if not accepted or not name:
            return
        values = self._current_audio_settings()
        values["name"] = name
        values["description"] = f"Custom SoundTune profile: {name}"
        values["eq_bands"] = {
            "10": {
                str(freq): gain
                for freq, gain in derive_profile_bands(
                    values["bass_db"],
                    values["mid_db"],
                    values["treble_db"],
                    values["dialogue_db"],
                )["10"].items()
            },
            "31": {
                str(freq): gain
                for freq, gain in derive_profile_bands(
                    values["bass_db"],
                    values["mid_db"],
                    values["treble_db"],
                    values["dialogue_db"],
                )["31"].items()
            },
        }
        if str(self._eq_mode_combo.currentData() or "10") == "10":
            values["eq_bands"]["10"] = {
                str(freq): gain
                for freq, gain in self._current_band_gains().items()
            }
            values["eq_bands"]["31"] = {
                str(freq): gain
                for freq, gain in interpolate_bands(
                    tuple(self._current_band_gains()),
                    tuple(self._current_band_gains().values()),
                    STANDARD_31_FREQS,
                ).items()
            }
        else:
            values["eq_bands"]["31"] = {
                str(freq): gain
                for freq, gain in self._current_band_gains().items()
            }
        self._profiles.add_profile(name, values)
        custom_profiles = self._settings.get("custom_profiles") or {}
        if not isinstance(custom_profiles, dict):
            custom_profiles = {}
        custom_profiles[name] = values
        self._settings.set("custom_profiles", custom_profiles)
        self._profile_row.add_profile(name)
        self._on_profile_selected(name)

    def _on_eq_control_changed(self, _value=None) -> None:
        if self._loading:
            return
        self._sync_eq_curve()
        self._save_current_overrides()
        self._schedule_apply()

    def _on_vol_control_changed(self, _value=None) -> None:
        if self._loading:
            return
        self._leveling_strength_row.slider.setEnabled(self._leveling_cb.isChecked())
        self._limiter_thresh_row.slider.setEnabled(self._limiter_cb.isChecked())
        self._limiter_release_row.slider.setEnabled(self._limiter_cb.isChecked())
        self._sync_eq_curve()
        self._save_current_overrides()
        self._schedule_apply()

    def _on_device_changed(self, index: int) -> None:
        if self._loading or index < 0:
            return
        device_key = self._device_combo.itemData(index)
        selected = next(
            (device for device in self._devices if device.id == device_key),
            None,
        )
        self._selected_device_id = selected.id if selected is not None else device_key
        if selected is not None:
            self._selected_device = selected.name
            self._preferred_device = selected.name
            self._preferred_device_id = selected.id
        elif device_key is None:
            self._selected_device = None
            self._selected_device_id = None
            self._preferred_device = None
            self._preferred_device_id = None
        self._app_switch_previous = None
        self._settings.update(
            {
                "selected_device": self._selected_device,
                "selected_device_id": self._selected_device_id,
            }
        )
        if self._auto_sound_active:
            self._disable_auto_sound(
                reason="Output device changed. Auto Sound turned off."
            )
        self._load_state_into_ui()
        self._calibration_tab.refresh_for_device(self._selected_device or "default speaker")
        self._update_disconnect_banner()
        self._update_status_bar()
        self._schedule_apply()

    def _toggle_limiter_advanced(self, checked: bool) -> None:
        self._adv_toggle.setArrowType(
            Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow
        )
        self._adv_limiter_panel.setVisible(checked)

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self._settings, parent=self)
        dlg.settings_changed.connect(self._on_settings_dialog_changed)
        dlg.reset_requested.connect(self._on_all_settings_reset)
        dlg.exec()

    def _on_settings_dialog_changed(self) -> None:
        self._apply_theme()
        self._check_apo_status()
        self._configure_app_switching()
        self._configure_hotkeys()
        self._update_status_bar()
        self._schedule_apply()

    def _on_all_settings_reset(self) -> None:
        self._selected_device = self._settings.get("selected_device")
        self._selected_device_id = self._settings.get("selected_device_id")
        self._preferred_device = self._selected_device
        self._preferred_device_id = self._selected_device_id
        self._load_state_into_ui()
        self._refresh_devices(initial=False)
        self._apply_theme()
        self._check_apo_status()
        self._configure_app_switching()
        self._configure_hotkeys()
        self._update_status_bar()
        self._schedule_apply()

    # ------------------------------------------------------------------
    # Devices & Equalizer APO Checks
    # ------------------------------------------------------------------
    def _refresh_devices(self, initial: bool = False) -> None:
        previous_device_id = self._selected_device_id
        try:
            self._devices = list_playback_devices()
        except Exception as exc:
            log_error("Failed to list playback devices", exc)
            self._devices = []

        behavior = str(self._settings.get("device_behavior", "remember"))
        default_dev = None
        try:
            default_dev = get_default_playback_device()
        except Exception as exc:
            log_error("Failed to get default playback device", exc)

        if initial and (not self._selected_device or behavior == "follow_default"):
            if default_dev is not None:
                initial_device = (
                    default_dev
                    if default_dev.name.lower() != DEFAULT_BRIDGE_INPUT.lower()
                    else next(
                        (
                            dev
                            for dev in self._devices
                            if dev.name.lower() != DEFAULT_BRIDGE_INPUT.lower()
                            and "virtual" not in dev.name.lower()
                            and "cable" not in dev.name.lower()
                        ),
                        None,
                    )
                )
                if initial_device is not None:
                    self._selected_device = initial_device.name
                    self._selected_device_id = initial_device.id
                    self._preferred_device = initial_device.name
                    self._preferred_device_id = initial_device.id

        if self._preferred_device_id or self._preferred_device:
            preferred_found = next(
                (
                    dev
                    for dev in self._devices
                    if (self._preferred_device_id and dev.id == self._preferred_device_id)
                    or (not self._preferred_device_id and dev.name == self._preferred_device)
                ),
                None,
            )
            if preferred_found is not None:
                self._selected_device = preferred_found.name
                self._selected_device_id = preferred_found.id
            elif self._preferred_device:
                fallback = next(
                    (
                        dev
                        for dev in self._devices
                        if dev.is_default
                        and dev.name.lower() != DEFAULT_BRIDGE_INPUT.lower()
                    ),
                    None,
                )
                if fallback is None:
                    fallback = next(
                        (
                            dev
                            for dev in self._devices
                            if dev.name.lower() != DEFAULT_BRIDGE_INPUT.lower()
                            and "virtual" not in dev.name.lower()
                            and "cable" not in dev.name.lower()
                        ),
                        None,
                    )
                if fallback is not None:
                    self._selected_device = fallback.name
                    self._selected_device_id = fallback.id

        prev = self._device_combo.blockSignals(True)
        self._device_combo.clear()

        self._device_combo.addItem("All / Default speaker", None)
        found_selected = self._selected_device is None and self._selected_device_id is None

        for dev in self._devices:
            if self._selected_device_id is None and dev.name == self._selected_device:
                self._selected_device_id = dev.id
            if self._selected_device_id == dev.id:
                self._selected_device = dev.name
            label = f"{dev.name} (Default)" if dev.is_default else dev.name
            self._device_combo.addItem(label, dev.id)
            if self._selected_device_id == dev.id or (
                self._selected_device_id is None and dev.name == self._selected_device
            ):
                self._device_combo.setCurrentIndex(self._device_combo.count() - 1)
                found_selected = True

        if not found_selected and self._selected_device:
            self._device_combo.addItem(
                f"{self._selected_device} (Disconnected)",
                self._selected_device_id or self._selected_device,
            )
            self._device_combo.setCurrentIndex(self._device_combo.count() - 1)

        self._device_combo.blockSignals(prev)
        if self._selected_device_id:
            self._settings.update(
                {
                    "selected_device": self._selected_device,
                    "selected_device_id": self._selected_device_id,
                }
            )
        if self._selected_device_id != previous_device_id:
            self._load_state_into_ui()
        self._refresh_cable_status()
        self._update_disconnect_banner()
        self._update_status_bar()

    def _poll_devices(self) -> None:
        try:
            devices = list_playback_devices()
            names_old = [d.name for d in self._devices]
            names_new = [d.name for d in devices]
            if names_old != names_new:
                self._refresh_devices(initial=False)
            else:
                self._devices = devices
                self._update_disconnect_banner()
        except Exception as exc:
            log_error("Error while polling playback devices", exc)

    def _update_disconnect_banner(self) -> None:
        if not self._selected_device:
            self._device_disconnected = False
            self._disconnect_banner.setVisible(False)
            return

        connected = is_device_connected(self._selected_device, self._devices) if self._devices else True
        self._device_disconnected = not connected
        if self._device_disconnected:
            self._disconnect_label.setText(
                f'"{self._selected_device}" is disconnected. '
                "SoundTune is keeping your settings and waiting for it to return."
            )
            self._disconnect_banner.setVisible(True)
        else:
            self._disconnect_banner.setVisible(False)

    def _active_engine_mode(self) -> str:
        if self._apo_override_manager is not None:
            return "apo"
        configured = self._settings.get("audio_engine")
        if configured in ("direct", "apo"):
            return str(configured)
        return "direct" if not self._cable_missing else "apo"

    def _on_direct_engine_error(self, message: str) -> None:
        self._direct_error = message
        if "not currently available" in message.lower():
            if not self._engine_retry_timer.isActive():
                delay_ms = min(
                    5000 * (2 ** min(max(self._direct_retry_attempts - 1, 0), 3)),
                    30000,
                )
                self._engine_retry_timer.start(delay_ms)
            retry_seconds = max(1, round(self._engine_retry_timer.remainingTime() / 1000))
            self._direct_error = f"{message} Retrying in about {retry_seconds} seconds."

    def _check_apo_status(self) -> None:
        if self._active_engine_mode() == "direct":
            self._apo_missing = False
            self._apo_banner.setVisible(False)
            self._apo_mode_notice.setVisible(False)
            return
        if self._apo_override_manager is not None:
            self._apo_missing = False
            self._apo_banner.setVisible(False)
            self._apo_mode_notice.setVisible(True)
            return
        custom_path = self._settings.get("apo_config_path")
        try:
            installed = is_apo_installed(custom_path)
        except Exception as exc:
            log_error("Failed to check Equalizer APO installation", exc)
            installed = False
        self._apo_missing = not installed
        self._apo_banner.setVisible(self._apo_missing)
        self._apo_mode_notice.setVisible(installed)

    def _refresh_cable_status(self) -> None:
        try:
            self._cable_missing = not has_virtual_cable()
        except Exception as exc:
            log_error("Failed to check for VB-Audio Virtual Cable", exc)
            self._cable_missing = True
        self._cable_banner.setVisible(self._cable_missing)

    def _recheck_virtual_cable(self) -> None:
        self._refresh_cable_status()
        self._update_status_bar()
        if not self._cable_missing:
            self._direct_retry_target = None
            self._direct_retry_attempts = 0
            self._schedule_apply()

    def _recheck_apo(self) -> None:
        self._check_apo_status()
        if not self._apo_missing:
            self._schedule_apply()
        self._update_status_bar()

    def _configure_app_switching(self) -> None:
        if self._settings.get("app_profile_switching", False):
            self._app_monitor.start()
            return
        self._app_monitor.stop()
        if self._app_switch_previous is not None:
            profile_name, values = self._app_switch_previous
            self._app_switch_previous = None
            self._restore_profile_state(profile_name, values)

    def _configure_hotkeys(self) -> None:
        if not self._settings.get("hotkeys_enabled", False):
            self._hotkey_manager.stop()
            return
        error = self._hotkey_manager.configure(
            {
                "toggle processing": str(
                    self._settings.get("hotkey_toggle_processing", "Ctrl+Alt+S")
                ),
                "next profile": str(
                    self._settings.get("hotkey_next_profile", "Ctrl+Alt+Right")
                ),
                "bass low": str(self._settings.get("hotkey_bass_low", "Ctrl+Alt+1")),
                "bass mid": str(self._settings.get("hotkey_bass_mid", "Ctrl+Alt+2")),
                "bass high": str(self._settings.get("hotkey_bass_high", "Ctrl+Alt+3")),
                "bass down": str(self._settings.get("hotkey_bass_down", "Ctrl+Alt+Down")),
                "bass up": str(self._settings.get("hotkey_bass_up", "Ctrl+Alt+Up")),
            }
        )
        if error:
            self._logger.warning("Global hotkeys are unavailable: %s", error)
            QMessageBox.warning(self, "Global hotkeys", error)

    def _on_global_hotkey(self, action: str) -> None:
        if action == "toggle processing":
            self._power_btn.setChecked(not self._power_btn.isChecked())
        elif action == "next profile":
            try:
                active_index = next(
                    index
                    for index, name in enumerate(PROFILE_ORDER)
                    if name.lower() == self._active_profile.lower()
                )
            except StopIteration:
                active_index = -1
            next_profile = PROFILE_ORDER[(active_index + 1) % len(PROFILE_ORDER)]
            self._on_profile_selected(next_profile)
        elif action == "bass low":
            self._on_bass_level_selected("low")
        elif action == "bass mid":
            self._on_bass_level_selected("mid")
        elif action == "bass high":
            self._on_bass_level_selected("high")
        elif action == "bass down":
            self._step_bass(-1)
        elif action == "bass up":
            self._step_bass(1)

    def _on_active_audio_apps(self, process_names: object) -> None:
        if not self._settings.get("app_profile_switching", False):
            return
        try:
            rules = parse_app_profile_rules(
                str(self._settings.get("app_profile_rules", DEFAULT_APP_PROFILE_RULES))
            )
            target_profile = matching_profile(set(process_names), rules)
        except (TypeError, ValueError) as exc:
            self._logger.error("Invalid app profile rules: %s", exc)
            return

        if target_profile is not None:
            if self._app_switch_previous is None:
                self._app_switch_previous = (
                    self._active_profile,
                    self._current_audio_settings(),
                )
            if target_profile.lower() != self._active_profile.lower():
                self._activate_profile(target_profile)
        elif self._app_switch_previous is not None:
            profile_name, values = self._app_switch_previous
            self._app_switch_previous = None
            self._restore_profile_state(profile_name, values)

    def _restore_profile_state(self, profile_name: str, values: dict) -> None:
        self._active_profile = profile_name
        self._profile_row.set_active_profile(profile_name)
        self._load_values_into_controls(values)
        self._save_current_overrides()
        self._tray.refresh_state()
        self._update_status_bar()
        self._schedule_apply()

    # ------------------------------------------------------------------
    # Stage 6: Auto Sound
    # ------------------------------------------------------------------
    def _set_manual_controls_locked(self, locked: bool) -> None:
        self._auto_manual_banner.setVisible(locked)
        self._profile_row.setEnabled(not locked)
        self._eq_card.setEnabled(not locked)
        self._vol_card.setEnabled(not locked)

    def _on_auto_sound_toggled(self, enabled: bool) -> None:
        if enabled:
            device_name = self._selected_device or "default speaker"
            cal = self._calibration_store.get_calibration(device_name)
            if cal is None:
                self._auto_sound_tab.set_active_state(False)
                self._auto_sound_tab.set_message(
                    f"Calibration is required for {device_name} before turning Auto Sound on."
                )
                return

            self._auto_controller.save_manual_snapshot(self._current_audio_settings())
            self._auto_controller.reset()
            self._auto_sound_active = True
            self._auto_sound_tab.set_message(None)
            self._set_manual_controls_locked(True)
            self._direct_engine.set_tap_enabled(True)
            self._auto_timer.start()
            self._on_auto_sound_tick()
            self._auto_fade_timer.start()
        else:
            self._disable_auto_sound()

    def _disable_auto_sound(self, reason: str | None = None) -> None:
        self._auto_timer.stop()
        self._direct_engine.set_tap_enabled(False)
        self._auto_sound_active = False
        self._auto_sound_tab.set_active_state(False)
        self._auto_sound_tab.clear_status()
        if reason:
            self._auto_sound_tab.set_message(reason)
        self._set_manual_controls_locked(False)
        snap = self._auto_controller.pop_manual_snapshot()
        if snap is not None:
            self._load_values_into_controls(snap)
        self._auto_fade_timer.start()
        self._update_status_bar()

    def _on_use_my_settings(self) -> None:
        if self._auto_sound_active:
            self._disable_auto_sound()
        self._tabs.setCurrentIndex(0)

    def _on_reset_auto_learning(self) -> None:
        self._auto_learning.reset()
        self._auto_sound_tab.set_message("Auto Sound learning data cleared.")

    def _on_auto_sound_tick(self) -> None:
        if not self._auto_sound_active:
            return
        device_name = self._selected_device or "default speaker"
        cal = self._calibration_store.get_calibration(device_name)
        if cal is None:
            self._disable_auto_sound(
                reason=f"Calibration missing for {device_name}. Auto Sound turned off."
            )
            return

        samples, sr = self._direct_engine.get_recent_audio(1.5)
        if samples is not None and samples.size >= 256:
            result = self._auto_classifier.classify(samples, sample_rate=sr)
            content_type = result.content_type
            loudness_db = result.features.get("loudness_db", -18.0)
        else:
            content_type = "music"
            loudness_db = -18.0

        target = self._auto_target_selector.select_target(content_type)
        output = self._auto_controller.compute_step(
            target_31=target.curve_31,
            calibration_31=cal.curve_31,
            content_type=content_type,
            measured_loudness_db=loudness_db,
        )

        self._loading = True
        try:
            self._eq_mode_combo.setCurrentIndex(self._eq_mode_combo.findData("31"))
            self._rebuild_band_controls("31")
            self._set_band_gains(output.eq_bands_31)
            self._loudness_row.set_value(output.loudness_db)
            self._limiter_cb.setChecked(True)
            self._leveling_cb.setChecked(True)
        finally:
            self._loading = False

        avg_eq = sum(output.eq_bands_31.values()) / max(1, len(output.eq_bands_31))
        self._auto_sound_tab.update_status(
            content_type=content_type,
            preset_name=target.name,
            device_name=device_name,
            eq_summary=f"Avg {avg_eq:+.1f} dB | Loudness {output.loudness_db:+.1f} dB | Limiter ON",
        )
        self._schedule_apply()

    def _schedule_apply(self) -> None:
        self._apply_timer.start()

    def _resolve_direct_output_device(self) -> str | None:
        if self._selected_device and self._selected_device.lower() != DEFAULT_BRIDGE_INPUT.lower():
            return self._selected_device
        for dev in self._devices:
            if dev.name.lower() != DEFAULT_BRIDGE_INPUT.lower() and dev.is_default:
                return dev.name
        for dev in self._devices:
            if dev.name.lower() != DEFAULT_BRIDGE_INPUT.lower():
                return dev.name
        return None

    def _apply_to_apo(self) -> None:
        if self._active_engine_mode() == "direct":
            audio_cfg = self._current_audio_settings()
            enabled = self._power_btn.isChecked() and not self._ab_bypass_active
            self._direct_engine.update_settings(audio_cfg, enabled=enabled)
            if not enabled:
                self._direct_engine.stop()
                self._direct_retry_target = None
                self._direct_retry_attempts = 0
                self._update_status_bar()
                return
            target = self._resolve_direct_output_device()
            if target:
                if target != self._direct_retry_target:
                    self._engine_retry_timer.stop()
                    self._direct_retry_target = target
                    self._direct_retry_attempts = 0
                if (
                    not self._engine_retry_timer.isActive()
                ):
                    self._direct_error = None
                    self._direct_retry_attempts += 1
                    if self._direct_engine.start(target):
                        self._direct_retry_attempts = 0
                        self._direct_error = None
            else:
                self._direct_engine.stop()
                self._engine_retry_timer.stop()
                self._direct_retry_target = None
                self._direct_retry_attempts = 0
                self._direct_error = "No speaker or soundbar found for Direct Engine."
            self._update_status_bar()
            return

        self._engine_retry_timer.stop()
        self._direct_engine.stop()
        if self._apo_missing and self._apo_override_manager is None:
            return
        try:
            mgr = self._get_apo_manager()
            if mgr is None or (
                getattr(mgr, "main_config_path", None) is None
                and getattr(mgr, "managed_path", None) is None
                and self._apo_override_manager is None
            ):
                return
            mgr.apply_settings(
                self._current_audio_settings(),
                device_name=self._selected_device,
                enabled=self._power_btn.isChecked() and not self._ab_bypass_active,
            )
            self._apo_write_error = None
            self._apo_write_label.setText("")
            self._apo_admin_btn.setVisible(False)
            self._apo_write_banner.setVisible(False)
        except Exception as exc:
            log_error("Could not write Equalizer APO config", exc)
            self._apo_write_error = str(exc)
            if isinstance(exc, PermissionError):
                self._apo_write_label.setText(
                    "SoundTune needs administrator permission to update Equalizer APO."
                )
                self._apo_admin_btn.setVisible(True)
            else:
                self._apo_write_label.setText(f"Could not update Equalizer APO: {exc}")
                self._apo_admin_btn.setVisible(False)
            self._apo_write_banner.setVisible(True)
            self._update_status_bar()

    def _retry_direct_engine(self) -> None:
        target = self._resolve_direct_output_device()
        if (
            target is None
            or target != self._direct_retry_target
            or not self._power_btn.isChecked()
            or self._active_engine_mode() != "direct"
        ):
            return
        self._direct_retry_attempts += 1
        if self._direct_engine.start(target):
            self._direct_retry_attempts = 0
            self._direct_error = None
        self._update_status_bar()

    def _restart_as_admin(self) -> None:
        try:
            shell_execute = ctypes.windll.shell32.ShellExecuteW
            shell_execute.restype = ctypes.c_void_p
            arguments = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
            result = shell_execute(
                None,
                "runas",
                sys.executable,
                subprocess.list2cmdline(arguments),
                str(Path.cwd()),
                1,
            )
        except (AttributeError, OSError) as exc:
            log_error("Could not restart SoundTune as administrator", exc)
            self._apo_write_label.setText(
                "Could not request administrator permission. Close SoundTune and restart it as administrator."
            )
            return
        if not result or result <= 32:
            self._apo_write_label.setText(
                "Windows could not restart SoundTune as administrator. Close it and try again."
            )
            return
        QApplication.quit()

    def _update_status_bar(self) -> None:
        if not self._power_btn.isChecked():
            self._status_label.setText("Processing paused — keeping your settings")
            return
        if self._active_engine_mode() == "direct":
            if self._direct_error:
                self._status_label.setText(self._direct_error)
                return
            target = self._resolve_direct_output_device() or "speaker"
            self._status_label.setText(
                f"{self._active_profile} profile active (Direct Engine) -> {target}"
            )
            return
        if self._apo_write_error:
            self._status_label.setText(self._apo_write_label.text())
            return
        if self._apo_missing:
            self._status_label.setText(
                "Equalizer APO not detected — install it to apply audio changes"
            )
            return
        device_text = self._selected_device or "default speaker"
        if self._device_disconnected:
            self._status_label.setText(
                f"{self._active_profile} profile saved — waiting for {device_text}"
            )
            return
        self._status_label.setText(f"{self._active_profile} profile active on {device_text}")

    def start_minimized_to_tray(self) -> bool:
        if not self._tray.is_available:
            return False
        self.hide()
        return True

    def _show_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_from_tray(self) -> None:
        self._allow_close = True
        self.close()
        QApplication.quit()

    def _on_ab_toggled(self, bypassed: bool) -> None:
        self._ab_bypass_active = bool(bypassed)
        self._ab_btn.setText("A/B: Raw" if bypassed else "A/B")
        self._apply_to_apo()
        if bypassed:
            self._status_label.setText("A/B Compare: Original (unprocessed) audio")
        else:
            self._update_status_bar()

    def _on_check_ambient_noise(self) -> None:
        answer = QMessageBox.question(
            self,
            "Check room noise?",
            "SoundTune will briefly listen with your microphone (under 1 second) "
            "to suggest a gentle clarity boost. Raw audio is deleted immediately.\n\n"
            "Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            adj = measure_ambient_noise()
            if adj.treble_boost_db > 0 or adj.loudness_boost_db > 0:
                self._loudness_row.set_value(
                    min(LOUDNESS_MAX_DB, self._loudness_row.value() + adj.loudness_boost_db)
                )
                self._save_current_overrides()
                self._schedule_apply()
            self._status_label.setText(
                f"Room noise {adj.noise_db:.1f} dBFS "
                f"(+{adj.loudness_boost_db:.1f} dB loudness)"
            )
        except Exception as exc:
            log_error("Ambient noise check failed", exc)
            QMessageBox.warning(self, "Room noise check", f"Could not measure room noise:\n{exc}")

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._tray.is_available and not self._allow_close:
            event.ignore()
            self.hide()
            return

        elapsed = max(0.0, time.monotonic() - self._session_started_at)
        try:
            self._usage_logger.record_session(
                mode="Auto Sound" if self._auto_sound_active else "Manual",
                profile=self._active_profile,
                device=self._selected_device or "Default speaker",
                duration_s=elapsed,
            )
        except Exception:
            pass

        self._device_timer.stop()
        self._engine_retry_timer.stop()
        self._app_monitor.stop()
        self._hotkey_manager.stop()
        if self._apply_timer.isActive():
            self._apply_timer.stop()
            self._apply_to_apo()
        self._direct_engine.stop()
        self._tray.hide()
        super().closeEvent(event)
