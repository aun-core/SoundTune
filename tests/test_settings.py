"""Unit tests for soundtune.storage.settings and logger resilience."""

from __future__ import annotations

import json
from pathlib import Path

from soundtune.storage.settings import SettingsManager
from soundtune.utils.logger import get_logger, log_error


def test_missing_file_returns_factory_defaults(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    mgr = SettingsManager(path=settings_path)

    assert mgr.get("enabled") is True
    assert mgr.get("active_profile") == "Movie"
    assert mgr.get("default_profile") == "Movie"
    assert mgr.get("selected_device") is None
    assert mgr.get("theme") == "dark"
    assert mgr.get("start_with_windows") is False
    assert mgr.get("start_minimized") is False
    assert mgr.get("device_behavior") == "remember"
    assert mgr.get("apo_config_path") is None

    overrides = mgr.get("overrides")
    assert isinstance(overrides, dict)
    for key in (
        "bass_db",
        "mid_db",
        "treble_db",
        "dialogue_db",
        "loudness_db",
        "limiter_enabled",
        "limiter_threshold_db",
        "limiter_release_ms",
        "leveling_enabled",
        "leveling_strength",
    ):
        assert key in overrides


def test_corrupted_json_restores_defaults(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    settings_path.write_text("{not valid json", encoding="utf-8")

    mgr = SettingsManager(path=settings_path)
    assert mgr.get("active_profile") == "Movie"
    assert mgr.get("enabled") is True


def test_non_object_json_restores_defaults(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    settings_path.write_text("[1, 2, 3]", encoding="utf-8")

    mgr = SettingsManager(path=settings_path)
    assert mgr.get("active_profile") == "Movie"


def test_set_and_reload_persists_atomically(tmp_path: Path) -> None:
    settings_path = tmp_path / "nested" / "settings.json"
    mgr = SettingsManager(path=settings_path)
    mgr.set("active_profile", "Night")
    mgr.set("theme", "light")
    mgr.set("selected_device", "Nu Republic Soundbar")

    assert settings_path.exists()
    raw = json.loads(settings_path.read_text(encoding="utf-8"))
    assert raw["active_profile"] == "Night"
    assert raw["theme"] == "light"

    reloaded = SettingsManager(path=settings_path)
    assert reloaded.get("active_profile") == "Night"
    assert reloaded.get("theme") == "light"
    assert reloaded.get("selected_device") == "Nu Republic Soundbar"


def test_update_merges_overrides_without_dropping_other_keys(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    mgr = SettingsManager(path=settings_path)
    mgr.update({"enabled": False, "overrides": {"bass_db": 4.5}})

    reloaded = SettingsManager(path=settings_path)
    assert reloaded.get("enabled") is False
    overrides = reloaded.get("overrides")
    assert overrides["bass_db"] == 4.5
    assert "dialogue_db" in overrides
    assert "limiter_threshold_db" in overrides


def test_reset_restores_defaults_and_saves(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    mgr = SettingsManager(path=settings_path)
    mgr.set("active_profile", "Voice")
    mgr.set("enabled", False)

    defaults = mgr.reset()
    assert defaults["active_profile"] == "Movie"
    assert defaults["enabled"] is True

    reloaded = SettingsManager(path=settings_path)
    assert reloaded.get("active_profile") == "Movie"
    assert reloaded.get("enabled") is True


def test_get_returns_deep_copy(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    mgr = SettingsManager(path=settings_path)
    overrides = mgr.get("overrides")
    overrides["bass_db"] = 999.0

    assert mgr.get("overrides")["bass_db"] != 999.0


def test_logger_helpers_do_not_crash() -> None:
    logger = get_logger("soundtune.test")
    logger.info("Logger smoke test")
    log_error("Error smoke test", RuntimeError("sample"))
