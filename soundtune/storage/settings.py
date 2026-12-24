"""JSON settings persistence with atomic writes and safe fallback."""

from __future__ import annotations

import copy
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from soundtune.utils.constants import DEFAULT_APP_PROFILE_RULES, SETTINGS_FILE
from soundtune.utils.logger import get_logger, log_error

logger = get_logger(__name__)

_LEGACY_EQ_KEYS = {"bass_db", "mid_db", "treble_db", "dialogue_db"}


def _migrate_legacy_eq_values(data: dict[str, Any]) -> None:
    """Remove legacy EQ tweaks while preserving volume and limiter preferences."""
    overrides = data.get("overrides")
    if isinstance(overrides, dict):
        if any(key in overrides for key in _LEGACY_EQ_KEYS):
            for key in _LEGACY_EQ_KEYS:
                overrides.pop(key, None)
        else:
            for profile_overrides in overrides.values():
                if isinstance(profile_overrides, dict):
                    for key in _LEGACY_EQ_KEYS:
                        profile_overrides.pop(key, None)

    device_profiles = data.get("device_profiles")
    if isinstance(device_profiles, dict):
        for record in device_profiles.values():
            if not isinstance(record, dict):
                continue
            profile_overrides = record.get("profiles")
            if not isinstance(profile_overrides, dict):
                continue
            for profile_values in profile_overrides.values():
                if isinstance(profile_values, dict):
                    for key in _LEGACY_EQ_KEYS:
                        profile_values.pop(key, None)


def _default_overrides() -> dict[str, Any]:
    return {
        "bass_db": 2.0,
        "mid_db": 0.0,
        "treble_db": 1.0,
        "dialogue_db": 3.0,
        "loudness_db": 3.0,
        "limiter_enabled": True,
        "limiter_threshold_db": -3.0,
        "limiter_release_ms": 150,
        "leveling_enabled": True,
        "leveling_strength": 0.5,
    }


def factory_defaults() -> dict[str, Any]:
    """Return a fresh copy of the factory default settings dictionary."""
    return {
        "enabled": True,
        "active_profile": "Movie",
        "default_profile": "Movie",
        "selected_device": None,
        "selected_device_id": None,
        "device_profiles": {},
        "theme": "dark",
        "start_with_windows": False,
        "start_minimized": False,
        "device_behavior": "remember",
        "apo_config_path": None,
        "app_profile_switching": False,
        "app_profile_rules": DEFAULT_APP_PROFILE_RULES,
        "hotkeys_enabled": False,
        "hotkey_toggle_processing": "Ctrl+Alt+S",
        "hotkey_next_profile": "Ctrl+Alt+Right",
        "hotkey_bass_low": "Ctrl+Alt+1",
        "hotkey_bass_mid": "Ctrl+Alt+2",
        "hotkey_bass_high": "Ctrl+Alt+3",
        "hotkey_bass_down": "Ctrl+Alt+Down",
        "hotkey_bass_up": "Ctrl+Alt+Up",
        "bass_low_db": -3.0,
        "bass_mid_db": 0.0,
        "bass_high_db": 4.0,
        "eq_schema_version": 2,
        "eq_mode": "10",
        "eq_bands": {},
        "custom_profiles": {},
        "overrides": _default_overrides(),
    }


class SettingsManager:
    """Manages loading, updating, resetting, and atomically saving settings."""

    def __init__(self, path: Path | None = None) -> None:
        self.path: Path = Path(path) if path is not None else SETTINGS_FILE
        self._data: dict[str, Any] = factory_defaults()
        self.load()

    def load(self) -> dict[str, Any]:
        """Load settings from JSON; restore factory defaults if missing or invalid."""
        defaults = factory_defaults()

        if not self.path.exists():
            logger.info("Settings file not found at %s; using factory defaults.", self.path)
            self._data = defaults
            self.save()
            return copy.deepcopy(self._data)

        try:
            raw_text = self.path.read_text(encoding="utf-8")
            loaded = json.loads(raw_text)
            if not isinstance(loaded, dict):
                raise ValueError("Settings root must be a JSON object")
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            log_error(
                f"Failed to load settings from {self.path}; restoring factory defaults",
                exc,
            )
            self._data = defaults
            return copy.deepcopy(self._data)

        merged = defaults
        for key, value in loaded.items():
            if key == "overrides" and isinstance(value, dict):
                merged_overrides = copy.deepcopy(defaults["overrides"])
                merged_overrides.update(value)
                merged["overrides"] = merged_overrides
            else:
                merged[key] = value

        if int(loaded.get("eq_schema_version", 1)) < 2:
            _migrate_legacy_eq_values(merged)
            merged["eq_schema_version"] = 2
            merged["eq_mode"] = "10"
            merged["eq_bands"] = {}

        self._data = merged
        return copy.deepcopy(self._data)

    def save(self) -> None:
        """Write settings atomically using a temporary file and os.replace."""
        temp_path: Path | None = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists():
                shutil.copy2(self.path, self.path.with_suffix(self.path.suffix + ".bak"))
            payload = json.dumps(self._data, indent=2, sort_keys=False) + "\n"
            fd, temp_name = tempfile.mkstemp(
                dir=str(self.path.parent),
                prefix=".settings_",
                suffix=".tmp",
            )
            temp_path = Path(temp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                    tmp_file.write(payload)
                    tmp_file.flush()
                    os.fsync(tmp_file.fileno())
            except Exception:
                raise
            os.replace(temp_path, self.path)
            temp_path = None
        except OSError as exc:
            log_error(f"Failed to save settings to {self.path}", exc)
        finally:
            if temp_path is not None and temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value by key, or default if absent."""
        value = self._data.get(key, default)
        return copy.deepcopy(value)

    def set(self, key: str, value: Any) -> None:
        """Set a single setting value and persist immediately."""
        self._data[key] = copy.deepcopy(value)
        self.save()

    def update(self, values: dict[str, Any]) -> None:
        """Update multiple settings at once and persist immediately."""
        for key, value in values.items():
            if key == "overrides" and isinstance(value, dict) and isinstance(self._data.get("overrides"), dict):
                self._data["overrides"].update(copy.deepcopy(value))
            else:
                self._data[key] = copy.deepcopy(value)
        self.save()

    def reset(self) -> dict[str, Any]:
        """Restore factory defaults, persist to disk, and return a copy."""
        self._data = factory_defaults()
        self.save()
        return copy.deepcopy(self._data)
