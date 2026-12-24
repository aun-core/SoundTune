"""Volume leveling and loudness limiter math and Equalizer APO translation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

THRESHOLD_MIN_DB = -18.0
THRESHOLD_MAX_DB = 0.0
RELEASE_MIN_MS = 20.0
RELEASE_MAX_MS = 1000.0
STRENGTH_MIN = 0.0
STRENGTH_MAX = 1.0
PREAMP_MIN_DB = -18.0
PREAMP_MAX_DB = 9.0

_SOFT_KNEE_WIDTH_DB = 6.0
_LEVELING_TARGET_DB = -18.0
_LEVELING_MAX_LIFT_DB = 6.0
_LEVELING_MAX_ATTENUATION_DB = 6.0


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, float(value)))


@dataclass(slots=True)
class LimiterSettings:
    """Configuration for loudness limiting and gentle volume leveling."""

    enabled: bool = True
    threshold_db: float = -3.0
    release_ms: float = 150.0
    leveling_enabled: bool = True
    leveling_strength: float = 0.5
    loudness_db: float = 0.0

    def __post_init__(self) -> None:
        self.enabled = bool(self.enabled)
        self.threshold_db = _clamp(self.threshold_db, THRESHOLD_MIN_DB, THRESHOLD_MAX_DB)
        self.release_ms = _clamp(self.release_ms, RELEASE_MIN_MS, RELEASE_MAX_MS)
        self.leveling_enabled = bool(self.leveling_enabled)
        self.leveling_strength = _clamp(self.leveling_strength, STRENGTH_MIN, STRENGTH_MAX)
        self.loudness_db = float(self.loudness_db)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LimiterSettings":
        """Create LimiterSettings from a SoundTune settings or profile dict."""
        return cls(
            enabled=bool(data.get("limiter_enabled", data.get("enabled", True))),
            threshold_db=float(data.get("limiter_threshold_db", data.get("threshold_db", -3.0))),
            release_ms=float(data.get("limiter_release_ms", data.get("release_ms", 150.0))),
            leveling_enabled=bool(data.get("leveling_enabled", True)),
            leveling_strength=float(data.get("leveling_strength", 0.5)),
            loudness_db=float(data.get("loudness_db", 0.0)),
        )


def calculate_safe_preamp(
    bass_db: float,
    mid_db: float,
    treble_db: float,
    dialogue_db: float,
    loudness_db: float,
    limiter: LimiterSettings,
) -> float:
    """Calculate safe Equalizer APO preamp gain to prevent harsh digital clipping.

    Accounts for the highest positive EQ boost and realistic overlap between
    adjacent shelving/peaking bands (Bass, Mid, Dialogue, Treble). When no
    positive EQ boost or positive loudness is requested, returns the requested
    loudness adjustment directly so neutral presets (like Flat) stay at 0 dB.
    """
    pos_bass = max(0.0, float(bass_db))
    pos_mid = max(0.0, float(mid_db))
    pos_dialogue = max(0.0, float(dialogue_db))
    pos_treble = max(0.0, float(treble_db))
    loudness = float(loudness_db)

    max_single_boost = max(pos_bass, pos_mid, pos_dialogue, pos_treble)
    overlap_boost = (
        pos_bass
        + pos_mid * 0.35
        + pos_dialogue * 0.35
        + pos_treble * 0.25
    )
    effective_boost = max(max_single_boost, overlap_boost)

    if effective_boost == 0.0 and loudness <= 0.0:
        return round(_clamp(loudness, PREAMP_MIN_DB, PREAMP_MAX_DB), 2)

    safety_margin_db = 0.3 if limiter.enabled else 0.5
    max_safe_preamp = -effective_boost - safety_margin_db
    preamp = min(loudness, max_safe_preamp)
    return round(_clamp(preamp, PREAMP_MIN_DB, PREAMP_MAX_DB), 2)


_LIMITER_MODE_PRESETS: dict[str, dict[str, Any]] = {
    "off": {
        "limiter_enabled": False,
        "limiter_threshold_db": -1.0,
        "limiter_release_ms": 100.0,
        "leveling_enabled": False,
        "leveling_strength": 0.0,
    },
    "light": {
        "limiter_enabled": True,
        "limiter_threshold_db": -1.5,
        "limiter_release_ms": 120.0,
        "leveling_enabled": True,
        "leveling_strength": 0.25,
    },
    "moderate": {
        "limiter_enabled": True,
        "limiter_threshold_db": -3.0,
        "limiter_release_ms": 150.0,
        "leveling_enabled": True,
        "leveling_strength": 0.5,
    },
    "strong": {
        "limiter_enabled": True,
        "limiter_threshold_db": -6.0,
        "limiter_release_ms": 200.0,
        "leveling_enabled": True,
        "leveling_strength": 0.8,
    },
}


def limiter_preset_from_mode(mode: str) -> dict[str, Any]:
    """Map a plain-English limiter mode name to limiter/leveling parameters.

    Supported modes: ``"Off"``, ``"Light"``, ``"Moderate"``, ``"Strong"``.
    """
    if not isinstance(mode, str):
        raise ValueError(f"Limiter mode must be a string, got {type(mode).__name__}")
    key = mode.strip().lower()
    if key not in _LIMITER_MODE_PRESETS:
        valid = ", ".join(name.title() for name in _LIMITER_MODE_PRESETS)
        raise ValueError(f"Unknown limiter mode {mode!r}. Expected one of: {valid}")
    return dict(_LIMITER_MODE_PRESETS[key])


def apply_limiter_curve(input_db: float, settings: LimiterSettings) -> float:
    """Compute output dB for an input level under gentle leveling and soft-knee limiting.

    The transfer curve is continuous and smooth with no sudden jumps, making it
    suitable for UI visualization and regression testing.
    """
    level = float(input_db) + float(settings.loudness_db)

    if settings.leveling_enabled and settings.leveling_strength > 0.0:
        strength = _clamp(settings.leveling_strength, STRENGTH_MIN, STRENGTH_MAX)
        delta = _LEVELING_TARGET_DB - level
        if delta > 0.0:
            # Gently lift quieter passages without amplifying silence aggressively.
            lift = min(delta * 0.5, _LEVELING_MAX_LIFT_DB) * strength
            level += lift
        elif delta < 0.0:
            # Gently ease loud passages downward before hitting the limiter knee.
            cut = min((-delta) * 0.35, _LEVELING_MAX_ATTENUATION_DB) * strength
            level -= cut

    if settings.enabled:
        threshold = settings.threshold_db
        half_knee = _SOFT_KNEE_WIDTH_DB / 2.0
        if level <= threshold - half_knee:
            return round(level, 4)
        if level < threshold + half_knee:
            overshoot = level - threshold + half_knee
            limited = level - (overshoot * overshoot) / (2.0 * _SOFT_KNEE_WIDTH_DB)
            return round(limited, 4)
        return round(threshold, 4)

    return round(level, 4)


def format_apo_limiter_directives(settings: LimiterSettings) -> list[str]:
    """Generate Equalizer APO comments/directives describing limiter & leveling behavior.

    Phase 1 uses Equalizer APO's native preamp headroom for glitch-free, zero-dropout
    clipping protection without requiring third-party VST binaries.
    """
    lines: list[str] = [
        "# Loudness & Volume Protection (SoundTune Phase 1)",
        f"# Loudness target adjustment: {settings.loudness_db:+.1f} dB",
    ]

    if settings.leveling_enabled and settings.leveling_strength > 0.0:
        strength_pct = int(round(settings.leveling_strength * 100))
        lines.append(
            f"# Gain leveling: ON (strength {strength_pct}%, 1-3s smoothing window)"
        )
    else:
        lines.append("# Gain leveling: OFF")

    if settings.enabled:
        lines.append(
            f"# Limiter: ON (threshold {settings.threshold_db:.1f} dB, "
            f"release {int(round(settings.release_ms))} ms, soft-knee headroom)"
        )
    else:
        lines.append("# Limiter: OFF (preamp headroom still prevents digital clipping)")

    return lines
