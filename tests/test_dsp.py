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


def test_system_volume_and_mute_scale_output_even_in_bypass() -> None:
    dsp = RealtimeDSP(sample_rate=48000.0, channels=2)
    x = _sine(440.0, frames=1024, amp=0.5)

    dsp.update({}, enabled=False)
    dsp.set_system_volume(0.5, muted=False)
    dsp.process(x)  # Ramp from 1.0 -> 0.25
    y_half = dsp.process(x)
    assert float(np.max(np.abs(y_half))) < float(np.max(np.abs(x))) * 0.5

    dsp.set_system_volume(0.8, muted=True)
    # Process 2 blocks so ramp finishes to 0.0
    dsp.process(x)
    y_muted = dsp.process(x)
    assert float(np.max(np.abs(y_muted))) < 1e-6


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


def test_system_volume_and_mute_scale_output_even_in_bypass() -> None:
    dsp = RealtimeDSP(sample_rate=48000.0, channels=2)
    x = _sine(440.0, frames=1024, amp=0.5)

    dsp.update({}, enabled=False)
    dsp.set_system_volume(0.5, muted=False)
    dsp.process(x)  # Ramp from 1.0 -> 0.25
    y_half = dsp.process(x)
    assert float(np.max(np.abs(y_half))) < float(np.max(np.abs(x))) * 0.5

    dsp.set_system_volume(0.8, muted=True)
    # Process 2 blocks so ramp finishes to 0.0
    dsp.process(x)
    y_muted = dsp.process(x)
    assert float(np.max(np.abs(y_muted))) < 1e-6


def test_100_view_switches_between_10_and_31_bands_during_playback() -> None:
    from soundtune.audio.eq_bands import BAND_10_FREQS, STANDARD_31_FREQS

    dsp = RealtimeDSP(sample_rate=48000.0, channels=2)
    bands_10 = {str(f): 2.0 for f in BAND_10_FREQS}
    bands_31 = {str(f): -1.5 for f in STANDARD_31_FREQS}
    block = _sine(440.0, frames=512)

    for idx in range(100):
        dsp.update({"eq_bands": bands_10 if idx % 2 == 0 else bands_31}, enabled=True)
        out = dsp.process(block)
        assert out.shape == block.shape
        assert np.all(np.isfinite(out))
