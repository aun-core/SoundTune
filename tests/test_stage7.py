"""Stage 7 unit tests: UsageLogger, ambient noise adjustment, and A/B compare."""

from pathlib import Path

import numpy as np

from soundtune.audio.ambient import compute_ambient_adjustment, measure_ambient_noise
from soundtune.storage.usage_log import UsageLogger


def test_usage_logger_records_summarizes_and_clears(tmp_path: Path) -> None:
    log = UsageLogger(path=tmp_path / "usage_log.json")
    log.record_session("Manual", "Movie", "Headphones (NuR_Soundbar20)", 120.0)
    log.record_session("Auto Sound", "Music", "Headphones (NuR_Soundbar20)", 60.0)
    log.record_session("Manual", "Movie", "Headphones (NuR_Soundbar20)", 30.0)

    summary = log.summary()
    assert summary["sessions"] == 3
    assert summary["total_minutes"] == 3.5
    assert summary["top_profile"] == "Movie"

    log.clear()
    assert log.list_entries() == []


def test_ambient_adjustment_scales_with_noise_and_cleans_buffer() -> None:
    quiet = compute_ambient_adjustment(-55.0)
    assert quiet.treble_boost_db == 0.0
    assert quiet.loudness_boost_db == 0.0

    loud = compute_ambient_adjustment(-25.0)
    assert loud.treble_boost_db > 0.0
    assert loud.loudness_boost_db > 0.0

    holder: dict = {}

    class FakeSD:
        def rec(self, frames, **_kwargs):
            arr = np.full((frames, 1), 0.1, dtype=np.float32)
            holder["buf"] = arr
            return arr

        def wait(self):
            pass

    adj = measure_ambient_noise(duration_s=0.1, sd_module=FakeSD())
    assert adj.noise_db > -25.0
    assert float(np.max(np.abs(holder["buf"]))) == 0.0


def test_ab_compare_toggles_bypass_without_losing_settings(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.storage.settings import SettingsManager

    monkeypatch.setattr(main_window, "list_playback_devices", lambda: [])
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: None)
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)

    applied: list[bool] = []

    class APOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, _settings, device_name=None, enabled=True):
            applied.append(bool(enabled))

    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(
        settings_manager=SettingsManager(path=tmp_path / "settings.json"),
        apo_manager=APOManager(),
    )
    window._apply_timer.stop()

    window._ab_btn.setChecked(True)
    assert window._ab_bypass_active is True
    assert applied[-1] is False
    assert "original" in window._status_label.text().lower()

    window._ab_btn.setChecked(False)
    assert window._ab_bypass_active is False
    assert applied[-1] is True

    window._allow_close = True
    window.close()
    app.processEvents()
