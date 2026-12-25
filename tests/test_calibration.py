"""Stage 4 unit tests for soundtune.audio.calibration and CalibrationTab."""

from pathlib import Path

import numpy as np
import pytest

from soundtune.audio.calibration import (
    CalibrationResult,
    CalibrationSession,
    CalibrationStore,
    cleanup_raw_recording,
    compute_correction_curve,
    generate_pink_noise,
)


def test_calibration_curve_compensates_bass_dip_and_repeats_similarly() -> None:
    ref = generate_pink_noise(duration_s=1.0, sample_rate=48000, seed=7)
    # Simulate a speaker with reduced low-end by high-passing slightly
    rec1 = ref - 0.5 * np.roll(ref, 1)
    rec2 = ref - 0.5 * np.roll(ref, 1)

    c1 = compute_correction_curve(rec1, ref, sample_rate=48000)
    c2 = compute_correction_curve(rec2, ref, sample_rate=48000)

    assert len(c1) == 31
    # Low frequencies should need positive boost relative to highs
    assert c1[63.0] > c1[4000.0]
    # Second calibration yields a similar curve
    max_diff = max(abs(c1[f] - c2[f]) for f in c1)
    assert max_diff < 0.2


def test_calibration_store_saves_per_device(tmp_path: Path) -> None:
    store = CalibrationStore(path=tmp_path / "calibrations.json")
    res = CalibrationResult(
        device_name="Headphones (NuR_Soundbar20)",
        curve_31={100.0: 2.5, 1000.0: -1.0},
        noise_floor_db=-48.0,
        signal_type="pink_noise",
        measured_at="2026-12-25T00:00:00+00:00",
        summary="Test summary",
    )
    store.save_calibration(res)
    loaded = store.get_calibration("Headphones (NuR_Soundbar20)")
    assert loaded is not None
    assert loaded.curve_31[100.0] == 2.5
    assert store.get_calibration("Other Device") is None


def test_noisy_room_triggers_warning() -> None:
    class NoisySD:
        def rec(self, frames, **_kwargs):
            return np.full((frames, 1), 0.25, dtype=np.float32)

        def wait(self):
            pass

        def stop(self):
            pass

    session = CalibrationSession(sd_module=NoisySD(), max_noise_db=-32.0)
    with pytest.raises(RuntimeError, match="too noisy"):
        session.run(device_name="NuR_Soundbar20", duration_s=0.2)


def test_cleanup_raw_recording_zeros_buffer_and_deletes_files(tmp_path: Path) -> None:
    buf = np.ones((100, 1), dtype=np.float32)
    tmp_wav = tmp_path / "raw.wav"
    tmp_wav.write_bytes(b"RIFF")

    cleanup_raw_recording(buf, [tmp_wav])
    assert float(np.max(np.abs(buf))) == 0.0
    assert not tmp_wav.exists()


def test_calibration_session_stop_aborts_cleanly() -> None:
    class StoppingSD:
        def __init__(self, session_holder: dict):
            self.holder = session_holder

        def rec(self, frames, **_kwargs):
            self.holder["session"].stop()
            return np.zeros((frames, 1), dtype=np.float32)

        def wait(self):
            pass

        def stop(self):
            self.holder["stopped"] = True

    holder: dict = {"stopped": False}
    session = CalibrationSession(sd_module=StoppingSD(holder))
    holder["session"] = session
    with pytest.raises(InterruptedError):
        session.run(device_name="NuR_Soundbar20", duration_s=0.2)
    assert holder["stopped"] is True


def test_calibration_tab_blocks_auto_sound_and_requires_approval(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox

    from soundtune.ui.tab_calibration import CalibrationTab

    app = QApplication.instance() or QApplication([])
    auto_on = [True]
    tab = CalibrationTab(
        get_device_name=lambda: "Headphones (NuR_Soundbar20)",
        is_auto_sound_on=lambda: auto_on[0],
        store=CalibrationStore(path=tmp_path / "calibrations.json"),
    )

    tab._on_start_clicked()
    assert "turn auto sound off" in tab._status_label.text().lower()

    auto_on[0] = False
    asked: list[str] = []

    def fake_question(_parent, _title, text, *_args):
        asked.append(text)
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", fake_question)
    tab._on_start_clicked()
    assert len(asked) == 1
    assert "NuR_Soundbar20" in asked[0]
    assert tab._start_btn.isEnabled() is True
    app.processEvents()
