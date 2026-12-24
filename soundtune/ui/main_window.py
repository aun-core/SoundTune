"""Main desktop window for SoundTune Phase 1."""

from __future__ import annotations

from pathlib import Path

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
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from soundtune.audio.apo_config import (
    APOConfigManager,
    get_apo_config_path,
    is_apo_installed,
)
from soundtune.audio.devices import (
    AudioDevice,
    get_default_playback_device,
    is_device_connected,
    list_playback_devices,
)
from soundtune.audio.engine import DEFAULT_BRIDGE_INPUT, RealtimeAudioEngine, has_virtual_cable
from soundtune.audio.limiter import LimiterSettings, calculate_safe_preamp
from soundtune.profiles.manager import ProfileManager
from soundtune.storage.settings import SettingsManager
from soundtune.ui.eq_curve import EQCurveWidget
from soundtune.ui.profile_cards import ProfileCardRow
from soundtune.ui.settings import SettingsDialog
from soundtune.utils.constants import (
    APO_DOWNLOAD_URL,
    APP_NAME,
    APP_VERSION,
    BASS_MAX_DB,
    BASS_MIN_DB,
    LOUDNESS_MAX_DB,
    LOUDNESS_MIN_DB,
    MID_MAX_DB,
    MID_MIN_DB,
    TREBLE_MAX_DB,
    TREBLE_MIN_DB,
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

        self._devices: list[AudioDevice] = []
        self._selected_device: str | None = self._settings.get("selected_device")
        self._active_profile: str = str(
            self._settings.get("active_profile") or self._settings.get("default_profile") or "Movie"
        )
        self._device_disconnected = False
        self._apo_missing = False
        self._loading = False
        self._direct_error: str | None = None
        self._direct_engine = RealtimeAudioEngine(
            input_device_name=DEFAULT_BRIDGE_INPUT,
            on_error=self._on_direct_engine_error,
        )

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
        self._apply_theme()
        self._load_state_into_ui()
        self._refresh_devices(initial=True)
        self._check_apo_status()
        self._update_status_bar()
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
        self._device_combo.setToolTip("Choose the speaker or soundbar to tune")
        self._device_combo.currentIndexChanged.connect(self._on_device_changed)
        top_bar.addWidget(self._device_combo)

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

        # Profile row
        profiles = self._profiles.list_profiles()
        self._profile_row = ProfileCardRow(profiles, active_profile=self._active_profile)
        self._profile_row.profile_selected.connect(self._on_profile_selected)
        main_layout.addWidget(self._profile_row)

        # Live EQ curve graph
        self._eq_curve = EQCurveWidget()
        main_layout.addWidget(self._eq_curve)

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
        eq_layout.addLayout(eq_header)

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

        main_layout.addWidget(eq_card)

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

        main_layout.addWidget(vol_card)
        main_layout.addStretch(1)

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
        bottom_layout.addWidget(self._preamp_label)

        outer.addWidget(bottom_bar)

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
        finally:
            self._loading = False

        self._sync_eq_curve()

    def _load_state_into_ui(self) -> None:
        enabled = bool(self._settings.get("enabled", True))
        self._power_btn.blockSignals(True)
        self._power_btn.setChecked(enabled)
        self._power_btn.setText("ON" if enabled else "OFF")
        self._power_btn.blockSignals(False)

        self._active_profile = str(
            self._settings.get("active_profile") or self._settings.get("default_profile") or "Movie"
        )
        self._profile_row.set_active_profile(self._active_profile)

        base_values = self._profiles.get_profile(self._active_profile)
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
        self._settings.update(
            {
                "active_profile": self._active_profile,
                "enabled": self._power_btn.isChecked(),
                "selected_device": self._selected_device,
                "overrides": current,
            }
        )

    def _sync_eq_curve(self) -> None:
        self._eq_curve.set_gains(
            bass_db=self._bass_row.value(),
            mid_db=self._mid_row.value(),
            treble_db=self._treble_row.value(),
            dialogue_db=self._dialogue_row.value(),
        )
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
        except Exception:
            self._preamp_label.setText("")

    # ------------------------------------------------------------------
    # Event Handlers
    # ------------------------------------------------------------------
    def _on_power_toggled(self, checked: bool) -> None:
        self._power_btn.setText("ON" if checked else "OFF")
        self._eq_curve.set_enabled_state(checked)
        self._settings.set("enabled", bool(checked))
        self._update_status_bar()
        self._schedule_apply()

    def _on_profile_selected(self, name: str) -> None:
        try:
            preset = self._profiles.get_profile(name)
        except Exception as exc:
            log_error(f"Could not load profile '{name}'", exc)
            return
        self._active_profile = name
        self._load_values_into_controls(preset)
        self._save_current_overrides()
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
        dev_name = self._device_combo.itemData(index)
        self._selected_device = dev_name
        self._settings.set("selected_device", dev_name)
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
        self._update_status_bar()
        self._schedule_apply()

    def _on_all_settings_reset(self) -> None:
        self._selected_device = self._settings.get("selected_device")
        self._load_state_into_ui()
        self._refresh_devices(initial=False)
        self._apply_theme()
        self._check_apo_status()
        self._update_status_bar()
        self._schedule_apply()

    # ------------------------------------------------------------------
    # Devices & Equalizer APO Checks
    # ------------------------------------------------------------------
    def _refresh_devices(self, initial: bool = False) -> None:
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
                self._selected_device = default_dev.name

        prev = self._device_combo.blockSignals(True)
        self._device_combo.clear()

        self._device_combo.addItem("All / Default speaker", None)
        found_selected = self._selected_device is None

        for dev in self._devices:
            label = f"{dev.name} (Default)" if dev.is_default else dev.name
            self._device_combo.addItem(label, dev.name)
            if self._selected_device and dev.name == self._selected_device:
                self._device_combo.setCurrentIndex(self._device_combo.count() - 1)
                found_selected = True

        if not found_selected and self._selected_device:
            self._device_combo.addItem(
                f"{self._selected_device} (Disconnected)",
                self._selected_device,
            )
            self._device_combo.setCurrentIndex(self._device_combo.count() - 1)

        self._device_combo.blockSignals(prev)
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
        return "direct" if has_virtual_cable() else "apo"

    def _on_direct_engine_error(self, message: str) -> None:
        self._direct_error = message

    def _check_apo_status(self) -> None:
        if self._active_engine_mode() == "direct":
            self._apo_missing = False
            self._apo_banner.setVisible(False)
            return
        if self._apo_override_manager is not None:
            self._apo_missing = False
            self._apo_banner.setVisible(False)
            return
        custom_path = self._settings.get("apo_config_path")
        try:
            installed = is_apo_installed(custom_path)
        except Exception as exc:
            log_error("Failed to check Equalizer APO installation", exc)
            installed = False
        self._apo_missing = not installed
        self._apo_banner.setVisible(self._apo_missing)

    def _recheck_apo(self) -> None:
        self._check_apo_status()
        if not self._apo_missing:
            self._schedule_apply()
        self._update_status_bar()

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
            self._direct_error = None
            audio_cfg = self._current_audio_settings()
            enabled = self._power_btn.isChecked()
            self._direct_engine.update_settings(audio_cfg, enabled=enabled)
            if not enabled:
                self._direct_engine.stop()
                self._update_status_bar()
                return
            target = self._resolve_direct_output_device()
            if target:
                self._direct_engine.start(target)
            else:
                self._direct_engine.stop()
                self._direct_error = "No speaker or soundbar found for Direct Engine."
            self._update_status_bar()
            return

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
                enabled=self._power_btn.isChecked(),
            )
        except Exception as exc:
            log_error("Could not write Equalizer APO config", exc)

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

    def closeEvent(self, event) -> None:  # noqa: N802
        self._device_timer.stop()
        if self._apply_timer.isActive():
            self._apply_timer.stop()
            self._apply_to_apo()
        self._direct_engine.stop()
        super().closeEvent(event)
