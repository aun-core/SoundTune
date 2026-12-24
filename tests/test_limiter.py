"""Unit tests for soundtune.audio.limiter."""

import pytest

from soundtune.audio.limiter import (
    LimiterSettings,
    apply_limiter_curve,
    calculate_safe_preamp,
    format_apo_limiter_directives,
    limiter_preset_from_mode,
)


def test_limiter_settings_clamps_out_of_range_values() -> None:
    settings = LimiterSettings(
        enabled=True,
        threshold_db=-30.0,
        release_ms=5.0,
        leveling_enabled=True,
        leveling_strength=2.5,
        loudness_db=3.0,
    )
    assert settings.threshold_db == -18.0
    assert settings.release_ms == 20.0
    assert settings.leveling_strength == 1.0

    high = LimiterSettings(threshold_db=5.0, release_ms=5000.0, leveling_strength=-1.0)
    assert high.threshold_db == 0.0
    assert high.release_ms == 1000.0
    assert high.leveling_strength == 0.0


def test_limiter_settings_from_dict() -> None:
    data = {
        "limiter_enabled": True,
        "limiter_threshold_db": -6.0,
        "limiter_release_ms": 200.0,
        "leveling_enabled": True,
        "leveling_strength": 0.8,
        "loudness_db": -2.0,
    }
    settings = LimiterSettings.from_dict(data)
    assert settings.enabled is True
    assert settings.threshold_db == -6.0
    assert settings.release_ms == 200.0
    assert settings.leveling_enabled is True
    assert settings.leveling_strength == 0.8
    assert settings.loudness_db == -2.0


def test_calculate_safe_preamp_flat_is_zero() -> None:
    limiter = LimiterSettings(enabled=False, loudness_db=0.0)
    assert calculate_safe_preamp(0, 0, 0, 0, 0, limiter) == 0.0


def test_calculate_safe_preamp_prevents_clipping_on_boosts() -> None:
    limiter = LimiterSettings(enabled=True, threshold_db=-3.0, loudness_db=3.0)
    preamp = calculate_safe_preamp(
        bass_db=2.0,
        mid_db=0.0,
        treble_db=1.0,
        dialogue_db=3.0,
        loudness_db=3.0,
        limiter=limiter,
    )
    # Worst-case single boost (+3 dB) plus preamp must stay below 0 dBFS.
    assert preamp < 0.0
    assert preamp + 3.0 < 0.0


def test_calculate_safe_preamp_extreme_boosts_clamped_safely() -> None:
    limiter = LimiterSettings(enabled=False, loudness_db=9.0)
    preamp = calculate_safe_preamp(6.0, 6.0, 6.0, 6.0, 9.0, limiter)
    assert preamp <= -6.5
    assert preamp >= -18.0


def test_calculate_safe_preamp_negative_loudness_only() -> None:
    limiter = LimiterSettings(enabled=True, threshold_db=-6.0, loudness_db=-2.0)
    preamp = calculate_safe_preamp(-3.0, 0.0, 0.0, 0.0, -2.0, limiter)
    assert preamp == -2.0


@pytest.mark.parametrize(
    ("mode", "expected_enabled", "expected_strength"),
    [
        ("Off", False, 0.0),
        ("light", True, 0.25),
        (" Moderate ", True, 0.5),
        ("STRONG", True, 0.8),
    ],
)
def test_limiter_preset_from_mode(mode: str, expected_enabled: bool, expected_strength: float) -> None:
    preset = limiter_preset_from_mode(mode)
    assert set(preset.keys()) == {
        "limiter_enabled",
        "limiter_threshold_db",
        "limiter_release_ms",
        "leveling_enabled",
        "leveling_strength",
    }
    assert preset["limiter_enabled"] is expected_enabled
    assert preset["leveling_strength"] == expected_strength


def test_limiter_preset_from_mode_invalid() -> None:
    with pytest.raises(ValueError, match="Unknown limiter mode"):
        limiter_preset_from_mode("Turbo")


def test_apply_limiter_curve_is_smooth_and_caps_peaks() -> None:
    settings = LimiterSettings(
        enabled=True,
        threshold_db=-3.0,
        release_ms=150.0,
        leveling_enabled=True,
        leveling_strength=0.5,
        loudness_db=2.0,
    )
    levels = [x / 2.0 for x in range(-80, 21)]  # -40 dB to +10 dB in 0.5 dB steps
    outputs = [apply_limiter_curve(x, settings) for x in levels]

    # Output never exceeds the limiter threshold.
    assert max(outputs) <= settings.threshold_db

    # Monotonically non-decreasing with no sudden jumps.
    for prev, curr in zip(outputs, outputs[1:]):
        assert curr >= prev - 1e-6
        assert (curr - prev) <= 1.0


def test_apply_limiter_curve_quiet_lift_and_bypass() -> None:
    leveled = LimiterSettings(
        enabled=False,
        leveling_enabled=True,
        leveling_strength=0.8,
        loudness_db=0.0,
    )
    bypass = LimiterSettings(
        enabled=False,
        leveling_enabled=False,
        leveling_strength=0.0,
        loudness_db=0.0,
    )
    assert apply_limiter_curve(-30.0, bypass) == -30.0
    assert apply_limiter_curve(-30.0, leveled) > -30.0


def test_format_apo_limiter_directives_on_and_off() -> None:
    on_settings = LimiterSettings(
        enabled=True,
        threshold_db=-3.0,
        release_ms=150.0,
        leveling_enabled=True,
        leveling_strength=0.5,
        loudness_db=3.0,
    )
    on_lines = format_apo_limiter_directives(on_settings)
    joined_on = "\n".join(on_lines)
    assert "Limiter: ON" in joined_on
    assert "-3.0 dB" in joined_on
    assert "150 ms" in joined_on
    assert "1-3s" in joined_on
    assert "50%" in joined_on

    off_settings = LimiterSettings(
        enabled=False,
        leveling_enabled=False,
        leveling_strength=0.0,
        loudness_db=0.0,
    )
    joined_off = "\n".join(format_apo_limiter_directives(off_settings))
    assert "Limiter: OFF" in joined_off
    assert "Gain leveling: OFF" in joined_off
