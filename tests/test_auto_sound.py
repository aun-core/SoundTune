"""Stage 6 unit tests for Auto Sound (classifier, target, controller, learning, UI)."""

from pathlib import Path

import numpy as np

from soundtune.audio.calibration import CalibrationResult, CalibrationStore
from soundtune.audio.eq_bands import STANDARD_31_FREQS
from soundtune.auto.classifier import ContentClassifier
from soundtune.auto.controller import AutoSoundController, MAX_BAND_STEP_DB
from soundtune.auto.learning import TargetLearning
from soundtune.auto.target import TargetSelector
from soundtune.presets.library import PresetLibrary


def _tone(freqs: list[tuple[float, float]], duration_s: float = 1.0, sr: int = 48000) -> np.ndarray:
    t = np.arange(int(duration_s * sr), dtype=np.float64) / sr
    sig = np.zeros_like(t)
    for f, amp in freqs:
        sig += amp * np.sin(2.0 * np.pi * f * t)
    return sig.astype(np.float32)


def test_classifier_distinguishes_speech_music_and_effects() -> None:
    clf = ContentClassifier()

    speech_clip = _tone([(1200.0, 0.25), (2200.0, 0.20)])
    effects_clip = _tone([(45.0, 0.35), (80.0, 0.30)])
    # Add transient spike to mimic explosion
    effects_clip[1000:1200] *= 4.0
    music_clip = _tone([(100.0, 0.15), (440.0, 0.20), (2500.0, 0.12), (8000.0, 0.15)])

    assert clf.classify(speech_clip).content_type == "speech"
    assert clf.classify(effects_clip).content_type == "effects"
    assert clf.classify(music_clip).content_type == "music"


def test_controller_computes_target_minus_calibration_and_caps_step() -> None:
    ctrl = AutoSoundController(max_step_db=3.0)
    target = {float(f): 6.0 for f in STANDARD_31_FREQS}
    cal = {float(f): -2.0 for f in STANDARD_31_FREQS}

    # Desired = 6 - (-2) = +8 dB, but step 1 must not exceed +3.0 dB
    out1 = ctrl.compute_step(target, cal, content_type="music")
    assert out1.limiter_enabled is True
    assert all(abs(g) <= MAX_BAND_STEP_DB + 1e-6 for g in out1.eq_bands_31.values())

    # After 3 steps, reaches +8.0 dB
    ctrl.compute_step(target, cal, content_type="music")
    out3 = ctrl.compute_step(target, cal, content_type="music")
    assert out3.eq_bands_31[1000.0] == 8.0


def test_target_learning_influences_selection_and_resets(tmp_path: Path) -> None:
    lib = PresetLibrary(path=tmp_path / "presets.json")
    p1 = lib.add_preset(
        name="Target A",
        source="AutoEq",
        license_note="MIT",
        rights_confirmed=True,
        target_device="NuR_Soundbar20",
        content_type="music",
        format_name="GraphicEQ",
        curve_31={float(f): 0.0 for f in STANDARD_31_FREQS},
    )
    p2 = lib.add_preset(
        name="Target B",
        source="AutoEq",
        license_note="MIT",
        rights_confirmed=True,
        target_device="NuR_Soundbar20",
        content_type="music",
        format_name="GraphicEQ",
        curve_31={float(f): 1.0 for f in STANDARD_31_FREQS},
    )

    learning = TargetLearning(path=tmp_path / "learning.json")
    learning.record_outcome("music", p2.id, kept=True)
    learning.record_outcome("music", p1.id, kept=False)

    selector = TargetSelector(library=lib, learning=learning)
    assert selector.select_target("music").preset_id == p2.id

    learning.reset()
    assert learning.score_preset("music", p2.id) == 0


def test_auto_sound_ui_rules_and_manual_restore(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.audio.devices import AudioDevice
    from soundtune.storage.settings import SettingsManager

    devs = [
        AudioDevice(id="dev1", name="Headphones (NuR_Soundbar20)", is_default=True, is_bluetooth=True),
        AudioDevice(id="dev2", name="Speaker/HP (Realtek)", is_default=False, is_bluetooth=False),
    ]
    monkeypatch.setattr(main_window, "list_playback_devices", lambda: devs)
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: devs[0])
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)

    cal_file = tmp_path / "calibrations.json"
    monkeypatch.setattr(
        main_window,
        "CalibrationStore",
        lambda: CalibrationStore(path=cal_file),
    )

    class APOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, *_args, **_kwargs):
            pass

    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(
        settings_manager=SettingsManager(path=tmp_path / "settings.json"),
        apo_manager=APOManager(),
    )
    window._apply_timer.stop()

    # Off by default; refuses when calibration is missing
    assert window._auto_sound_active is False
    window._on_auto_sound_toggled(True)
    assert window._auto_sound_active is False
    assert "calibration is required" in window._auto_sound_tab._message_label.text().lower()

    # Save calibration for dev1 and turn Auto Sound ON
    CalibrationStore(path=cal_file).save_calibration(
        CalibrationResult(
            device_name="Headphones (NuR_Soundbar20)",
            curve_31={float(f): 0.0 for f in STANDARD_31_FREQS},
            noise_floor_db=-50.0,
            signal_type="pink_noise",
            measured_at="2026-12-25T00:00:00+00:00",
            summary="Test",
        )
    )
    manual_before = window._current_audio_settings()
    window._on_auto_sound_toggled(True)
    assert window._auto_sound_active is True
    assert not window._auto_manual_banner.isHidden()
    assert window._eq_card.isEnabled() is False

    # Use my settings restores Manual EQ and switches to Manual tab
    window._on_use_my_settings()
    assert window._auto_sound_active is False
    assert window._tabs.currentIndex() == 0
    assert window._eq_card.isEnabled() is True
    assert window._current_audio_settings()["loudness_db"] == manual_before["loudness_db"]

    # Output device change disables Auto Sound
    window._on_auto_sound_toggled(True)
    assert window._auto_sound_active is True
    idx2 = window._device_combo.findData("dev2")
    window._device_combo.setCurrentIndex(idx2)
    app.processEvents()
    assert window._auto_sound_active is False
    assert "output device changed" in window._auto_sound_tab._message_label.text().lower()

    window._auto_timer.stop()
    window._auto_fade_timer.stop()
    window._allow_close = True
    window.close()
    app.processEvents()
