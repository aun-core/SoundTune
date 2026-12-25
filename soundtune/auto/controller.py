"""Stage 6: Auto Sound EQ controller (target - calibration, step limit, manual snapshot)."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from soundtune.audio.eq_bands import EQ_MAX_DB, EQ_MIN_DB, STANDARD_31_FREQS, clamp_gain

MAX_BAND_STEP_DB = 3.0


@dataclass(frozen=True)
class AutoSoundOutput:
    eq_bands_31: dict[float, float]
    loudness_db: float
    limiter_enabled: bool = True
    leveling_enabled: bool = True
    leveling_strength: float = 0.65


class AutoSoundController:
    """Computes safe, step-limited Auto Sound EQ from target and device calibration."""

    def __init__(self, max_step_db: float = MAX_BAND_STEP_DB) -> None:
        self.max_step_db = float(max_step_db)
        self._current_eq: dict[float, float] = {float(f): 0.0 for f in STANDARD_31_FREQS}
        self._manual_snapshot: dict[str, Any] | None = None

    def save_manual_snapshot(self, settings: dict[str, Any]) -> None:
        self._manual_snapshot = deepcopy(settings)

    def pop_manual_snapshot(self) -> dict[str, Any] | None:
        snap = deepcopy(self._manual_snapshot)
        self._manual_snapshot = None
        return snap

    @property
    def has_manual_snapshot(self) -> bool:
        return self._manual_snapshot is not None

    def compute_step(
        self,
        target_31: dict[float, float],
        calibration_31: dict[float, float],
        content_type: str,
        measured_loudness_db: float = -18.0,
    ) -> AutoSoundOutput:
        """Compute next EQ curve = target - calibration, limited to <=3 dB per step."""
        next_eq: dict[float, float] = {}
        for freq in STANDARD_31_FREQS:
            f = float(freq)
            desired = float(target_31.get(f, 0.0)) - float(calibration_31.get(f, 0.0))
            desired = max(EQ_MIN_DB, min(EQ_MAX_DB, desired))
            prev = float(self._current_eq.get(f, 0.0))
            delta = desired - prev
            if abs(delta) > self.max_step_db:
                delta = self.max_step_db if delta > 0 else -self.max_step_db
            next_eq[f] = clamp_gain(prev + delta)

        self._current_eq = next_eq

        # Steady loudness target (-3 dB to +9 dB)
        if content_type == "speech":
            base_loudness = 2.5
        elif content_type == "effects":
            base_loudness = 0.0
        else:
            base_loudness = 1.5

        if measured_loudness_db < -28.0:
            base_loudness += 2.0
        elif measured_loudness_db > -12.0:
            base_loudness -= 2.0

        loudness_db = max(-3.0, min(9.0, round(base_loudness, 1)))
        return AutoSoundOutput(
            eq_bands_31=dict(next_eq),
            loudness_db=loudness_db,
            limiter_enabled=True,
            leveling_enabled=True,
            leveling_strength=0.65,
        )

    def reset(self) -> None:
        self._current_eq = {float(f): 0.0 for f in STANDARD_31_FREQS}
