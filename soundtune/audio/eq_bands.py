"""10-band and 31-band EQ definitions and profile curve helpers."""

from __future__ import annotations

import math
from typing import Iterable

BAND_10_FREQS = (31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
STANDARD_31_FREQS = (
    20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500,
    630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000,
    10000, 12500, 16000, 20000,
)

EQ_MIN_DB = -12.0
EQ_MAX_DB = 12.0


def clamp_gain(value: float) -> float:
    return max(EQ_MIN_DB, min(EQ_MAX_DB, round(float(value), 1)))


def interpolate_bands(source_freqs: Iterable[float], source_gains: Iterable[float],
                      target_freqs: Iterable[float]) -> dict[float, float]:
    """Logarithmically interpolate band gains between centre frequencies."""
    sources = sorted(zip(source_freqs, source_gains), key=lambda pair: pair[0])
    result: dict[float, float] = {}
    for target in target_freqs:
        target = float(target)
        if target <= sources[0][0]:
            gain = sources[0][1]
        elif target >= sources[-1][0]:
            gain = sources[-1][1]
        else:
            left = sources[0]
            right = sources[-1]
            for index in range(len(sources) - 1):
                if sources[index][0] <= target <= sources[index + 1][0]:
                    left, right = sources[index], sources[index + 1]
                    break
            span = math.log10(right[0]) - math.log10(left[0])
            fraction = (math.log10(target) - math.log10(left[0])) / span if span else 0.0
            gain = left[1] + (right[1] - left[1]) * fraction
        result[target if not target.is_integer() else float(int(target))] = clamp_gain(gain)
    return result


def derive_profile_bands(bass_db: float, mid_db: float, treble_db: float,
                         dialogue_db: float) -> dict[str, dict[int, float]]:
    """Approximate the legacy four-control profile as 10/31-band curves."""
    # The legacy curve has a low shelf, mid peak, dialogue peak, and high shelf.
    # Use broad target gains rather than copying low-frequency EQ to every band.
    gains_10 = {
        31: bass_db * 0.35,
        62: bass_db * 0.70,
        125: bass_db,
        250: bass_db * 0.65,
        500: mid_db * 0.25,
        1000: mid_db,
        2000: dialogue_db * 0.50,
        4000: (dialogue_db * 0.85) + (treble_db * 0.15),
        8000: treble_db,
        16000: treble_db * 0.75,
    }
    gains_10 = {freq: clamp_gain(gain) for freq, gain in gains_10.items()}
    gains_31 = interpolate_bands(
        BAND_10_FREQS,
        [gains_10[freq] for freq in BAND_10_FREQS],
        STANDARD_31_FREQS,
    )
    return {"10": gains_10, "31": gains_31}


def normalize_band_gains(bands: dict, frequencies: tuple[int, ...]) -> dict[int, float]:
    """Normalize JSON/UI gain values to a complete, clamped frequency map."""
    if not isinstance(bands, dict):
        bands = {}
    return {freq: clamp_gain(bands.get(str(freq), bands.get(freq, 0.0)))
            for freq in frequencies}
