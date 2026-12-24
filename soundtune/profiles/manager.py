"""Profile preset loader and accessor for SoundTune."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from soundtune.audio.eq_bands import derive_profile_bands
from soundtune.utils.constants import DEFAULT_PROFILE, PROFILE_ORDER
from soundtune.utils.logger import log_error

_DEFAULT_PRESETS_PATH = Path(__file__).with_name("presets.json")


class ProfileManager:
    """Loads built-in sound profiles and returns immutable copies to callers."""

    def __init__(self, presets_path: Path | None = None) -> None:
        self.presets_path: Path = (
            Path(presets_path) if presets_path is not None else _DEFAULT_PRESETS_PATH
        )
        self._profiles: dict[str, dict[str, Any]] = {}
        self._load_presets()

    def _load_presets(self) -> None:
        try:
            raw = json.loads(self.presets_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log_error(f"Failed to load presets from {self.presets_path}", exc)
            raise

        profiles = raw.get("profiles") if isinstance(raw, dict) else None
        if not isinstance(profiles, dict) or not profiles:
            raise ValueError(f"Invalid presets file format: {self.presets_path}")

        self._profiles = {
            str(name): copy.deepcopy(data)
            for name, data in profiles.items()
            if isinstance(data, dict)
        }
        for profile in self._profiles.values():
            profile["eq_bands"] = derive_profile_bands(
                float(profile.get("bass_db", 0.0)),
                float(profile.get("mid_db", 0.0)),
                float(profile.get("treble_db", 0.0)),
                float(profile.get("dialogue_db", 0.0)),
            )

    def list_profiles(self) -> list[dict[str, Any]]:
        """Return all profiles as deep copies, ordered by PROFILE_ORDER."""
        ordered: list[dict[str, Any]] = []
        seen: set[str] = set()

        for name in PROFILE_ORDER:
            if name in self._profiles:
                ordered.append(copy.deepcopy(self._profiles[name]))
                seen.add(name)

        for name, data in self._profiles.items():
            if name not in seen:
                ordered.append(copy.deepcopy(data))

        return ordered

    def get_profile(self, name: str) -> dict[str, Any]:
        """Return a deep copy of the named profile preset (case-insensitive lookup)."""
        if name in self._profiles:
            return copy.deepcopy(self._profiles[name])

        lowered = name.strip().lower()
        for key, data in self._profiles.items():
            if key.lower() == lowered or str(data.get("id", "")).lower() == lowered:
                return copy.deepcopy(data)

        raise KeyError(f"Unknown profile: {name!r}")

    def get_default_profile(self) -> dict[str, Any]:
        """Return a deep copy of the default profile."""
        if DEFAULT_PROFILE in self._profiles:
            return copy.deepcopy(self._profiles[DEFAULT_PROFILE])
        first_key = next(iter(self._profiles))
        return copy.deepcopy(self._profiles[first_key])

    def reset_profile_values(self, name: str) -> dict[str, Any]:
        """Return the built-in starting values for the named profile."""
        return self.get_profile(name)

    def add_profile(self, name: str, values: dict[str, Any]) -> None:
        """Add or replace an in-memory custom profile."""
        cleaned = str(name).strip()
        if not cleaned:
            raise ValueError("Profile name cannot be empty.")
        profile = copy.deepcopy(values)
        profile["name"] = cleaned
        profile["id"] = cleaned.lower().replace(" ", "-")
        profile.setdefault("description", f"Custom SoundTune profile: {cleaned}")
        if "eq_bands" not in profile:
            profile["eq_bands"] = derive_profile_bands(
                float(profile.get("bass_db", 0.0)),
                float(profile.get("mid_db", 0.0)),
                float(profile.get("treble_db", 0.0)),
                float(profile.get("dialogue_db", 0.0)),
            )
        self._profiles[cleaned] = profile
