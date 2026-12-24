"""Unit tests for soundtune.audio.dsp."""

import numpy as np

from soundtune.audio.dsp import RealtimeDSP


def _sine(freq_hz: float, frames: int = 4800, sr: float = 48000.0, amp: float = 0.25) -> np.ndarray:
    t = np.arange(frames, dtype=np.float64) / sr
    sig = (amp * np.sin(2.0 * np.pi * freq_hz * t)).astype(np.float32)
    return np.column_stack([sig, sig])


def test_bypass_passes_audio_unchanged() -> None:
    dsp = RealtimeDSP(sample_rate=48000.0, channels=2)
    dsp.update({"bass_db": 6.0, "loudness_db": 6.0}, enabled=False)
    x = _sine(100.0)
    y = dsp.process(x)
    assert np.allclose(x, y)


def test_bass_boost_increases_low_frequency_energy() -> None:
    dsp = RealtimeDSP(sample_rate=48000.0, channels=2)
    dsp.update({"bass_db": 6.0, "limiter_enabled": False, "leveling_enabled": False}, enabled=True)
    x = _sine(80.0, frames=9600)
    y = dsp.process(x)
    # Compare steady-state second half RMS
    rms_in = float(np.sqrt(np.mean(x[4800:] ** 2)))
    rms_out = float(np.sqrt(np.mean(y[4800:] ** 2)))
    assert rms_out > rms_in * 1.4


def test_dialogue_boost_increases_speech_band() -> None:
    dsp = RealtimeDSP(sample_rate=48000.0, channels=2)
    dsp.update({"dialogue_db": 4.0, "limiter_enabled": False, "leveling_enabled": False}, enabled=True)
    x = _sine(2500.0, frames=9600)
    y = dsp.process(x)
    rms_in = float(np.sqrt(np.mean(x[4800:] ** 2)))
    rms_out = float(np.sqrt(np.mean(y[4800:] ** 2)))
    assert rms_out > rms_in * 1.3


def test_limiter_caps_loud_peaks_below_threshold() -> None:
    dsp = RealtimeDSP(sample_rate=48000.0, channels=2)
    dsp.update(
        {
            "loudness_db": 9.0,
            "limiter_enabled": True,
            "limiter_threshold_db": -6.0,
            "limiter_release_ms": 100.0,
        },
        enabled=True,
    )
    x = _sine(1000.0, amp=0.9)
    y = dsp.process(x)
    thresh_lin = 10.0 ** (-6.0 / 20.0)
    assert float(np.max(np.abs(y))) <= thresh_lin + 1e-4


def test_gain_leveling_lifts_quiet_signal() -> None:
    dsp = RealtimeDSP(sample_rate=48000.0, channels=2)
    dsp.update(
        {
            "leveling_enabled": True,
            "leveling_strength": 1.0,
            "limiter_enabled": False,
        },
        enabled=True,
    )
    x = _sine(1000.0, frames=4800, amp=0.02)
    # Run multiple blocks so 1.5s smoother ramps up
    for _ in range(30):
        y = dsp.process(x)
    assert float(np.sqrt(np.mean(y**2))) > float(np.sqrt(np.mean(x**2))) * 1.5


def test_typed_band_gain_is_applied_in_dsp() -> None:
    dsp = RealtimeDSP(sample_rate=48000.0, channels=2)
    dsp.update(
        {
            "eq_bands": {"125": 6.0, "1000": 0.0},
            "limiter_enabled": False,
            "leveling_enabled": False,
        },
        enabled=True,
    )
    x = _sine(125.0, frames=9600)
    y = dsp.process(x)
    rms_in = float(np.sqrt(np.mean(x[4800:] ** 2)))
    rms_out = float(np.sqrt(np.mean(y[4800:] ** 2)))
    assert rms_out > rms_in * 1.3
