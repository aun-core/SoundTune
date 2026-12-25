"""Stage 7: Permission-gated ambient-noise measurement and gentle treble/loudness offset."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from soundtune.audio.calibration import cleanup_raw_recording, measure_noise_floor_db


@dataclass(frozen=True)
class AmbientAdjustment:
    noise_db: float
    treble_boost_db: float
    loudness_boost_db: float


def compute_ambient_adjustment(noise_db: float) -> AmbientAdjustment:
    """Compute a gentle treble & loudness lift when room noise is elevated."""
    if noise_db <= -42.0:
        return AmbientAdjustment(noise_db=noise_db, treble_boost_db=0.0, loudness_boost_db=0.0)
    excess = min(20.0, noise_db - (-42.0))
    treble = round(min(3.0, excess * 0.15), 1)
    loudness = round(min(2.0, excess * 0.10), 1)
    return AmbientAdjustment(
        noise_db=round(noise_db, 1),
        treble_boost_db=treble,
        loudness_boost_db=loudness,
    )


def measure_ambient_noise(
    duration_s: float = 0.8,
    sample_rate: int = 48000,
    sd_module: Any = None,
) -> AmbientAdjustment:
    """Record a short room-noise sample, compute adjustment, and immediately wipe buffer."""
    sd = sd_module
    if sd is None:
        import sounddevice as sd  # type: ignore[import-untyped]

    raw: np.ndarray | None = None
    try:
        frames = max(1, int(round(duration_s * sample_rate)))
        raw = sd.rec(frames, samplerate=sample_rate, channels=1, dtype="float32")
        sd.wait()
        noise_db = measure_noise_floor_db(raw)
        return compute_ambient_adjustment(noise_db)
    finally:
        cleanup_raw_recording(raw)
