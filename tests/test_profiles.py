"""Unit tests for soundtune.profiles.manager and built-in presets."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from soundtune.profiles.manager import ProfileManager
from soundtune.utils.constants import (
    BASS_MAX_DB,
    BASS_MIN_DB,
    DEFAULT_PROFILE,
    LOUDNESS_MAX_DB,
    LOUDNESS_MIN_DB,
    MID_MAX_DB,
    MID_MIN_DB,
    PROFILE_ORDER,
    TREBLE_MAX_DB,
    TREBLE_MIN_DB,
)


def test_list_profiles_follows_profile_order() -> None:
    manager = ProfileManager()
    profiles = manager.list_profiles()
    assert [p["name"] for p in profiles] == PROFILE_ORDER


def test_preset_values_match_spec() -> None:
    manager = ProfileManager()

    expected = {
        "Flat": (0, 0, 0, 0, 0, False, -1.0, 100, False, 0.0, "Off"),
        "Movie": (2, 0, 1, 3, 3, True, -3.0, 150, True, 0.5, "Moderate"),
        "Music": (1, 0, 1, 0, 2, True, -1.5, 120, True, 0.25, "Light"),
        "Night": (-3, 0, 0, 2, -2, True, -6.0, 200, True, 0.8, "Strong"),
        "Voice": (-1, 1, 0, 4, 0, True, -3.0, 150, True, 0.6, "Moderate"),
    }

    for name, vals in expected.items():
        profile = manager.get_profile(name)
        assert profile["name"] == name
        assert profile["id"] == name.lower()
        assert isinstance(profile["description"], str) and profile["description"]
        assert profile["bass_db"] == vals[0]
        assert profile["mid_db"] == vals[1]
        assert profile["treble_db"] == vals[2]
        assert profile["dialogue_db"] == vals[3]
        assert profile["loudness_db"] == vals[4]
        assert profile["limiter_enabled"] is vals[5]
        assert profile["limiter_threshold_db"] == vals[6]
        assert profile["limiter_release_ms"] == vals[7]
        assert profile["leveling_enabled"] is vals[8]
        assert profile["leveling_strength"] == vals[9]
        assert profile["limiter_mode"] == vals[10]

        assert BASS_MIN_DB <= profile["bass_db"] <= BASS_MAX_DB
        assert MID_MIN_DB <= profile["mid_db"] <= MID_MAX_DB
        assert TREBLE_MIN_DB <= profile["treble_db"] <= TREBLE_MAX_DB
        assert LOUDNESS_MIN_DB <= profile["loudness_db"] <= LOUDNESS_MAX_DB


def test_get_profile_returns_deep_copy() -> None:
    manager = ProfileManager()
    movie = manager.get_profile("Movie")
    movie["bass_db"] = 999.0
    movie["extra"] = "mutated"

    fresh = manager.get_profile("Movie")
    assert fresh["bass_db"] == 2.0
    assert "extra" not in fresh


def test_get_default_profile() -> None:
    manager = ProfileManager()
    default = manager.get_default_profile()
    assert default["name"] == DEFAULT_PROFILE


def test_case_insensitive_and_reset_profile_values() -> None:
    manager = ProfileManager()
    lower = manager.get_profile("night")
    reset = manager.reset_profile_values("Night")
    assert lower == reset
    assert reset["limiter_mode"] == "Strong"


def test_unknown_profile_raises_key_error() -> None:
    manager = ProfileManager()
    with pytest.raises(KeyError):
        manager.get_profile("NonExistent")


def test_custom_presets_file(tmp_path: Path) -> None:
    custom_path = tmp_path / "presets.json"
    custom_path.write_text(
        json.dumps(
            {
                "profiles": {
                    "Flat": {
                        "id": "flat",
                        "name": "Flat",
                        "description": "Custom flat.",
                        "limiter_mode": "Off",
                        "bass_db": 0.0,
                        "mid_db": 0.0,
                        "treble_db": 0.0,
                        "dialogue_db": 0.0,
                        "loudness_db": 0.0,
                        "limiter_enabled": False,
                        "limiter_threshold_db": -1.0,
                        "limiter_release_ms": 100,
                        "leveling_enabled": False,
                        "leveling_strength": 0.0,
                    },
                    "Custom": {
                        "id": "custom",
                        "name": "Custom",
                        "description": "Extra preset.",
                        "limiter_mode": "Light",
                        "bass_db": 1.0,
                        "mid_db": 0.0,
                        "treble_db": 0.0,
                        "dialogue_db": 0.0,
                        "loudness_db": 1.0,
                        "limiter_enabled": True,
                        "limiter_threshold_db": -2.0,
                        "limiter_release_ms": 120,
                        "leveling_enabled": True,
                        "leveling_strength": 0.3,
                    },
                }
            }
        ),
        encoding="utf-8",
    )

    manager = ProfileManager(presets_path=custom_path)
    names = [p["name"] for p in manager.list_profiles()]
    assert names == ["Flat", "Custom"]
