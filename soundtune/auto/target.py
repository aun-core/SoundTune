"""Stage 6: Reference target selection from enabled presets or built-in baselines."""

from __future__ import annotations

from dataclasses import dataclass

from soundtune.audio.eq_bands import STANDARD_31_FREQS, clamp_gain, interpolate_bands
from soundtune.auto.learning import TargetLearning
from soundtune.presets.library import PresetLibrary


@dataclass(frozen=True)
class SelectedTarget:
    name: str
    preset_id: str | None
    content_type: str
    curve_31: dict[float, float]


def _default_target_curve(content_type: str) -> dict[float, float]:
    """Built-in clean reference curves when no custom preset is enabled."""
    if content_type == "speech":
        anchors = [(31, -2.0), (125, -1.0), (500, 0.5), (2000, 3.0), (4000, 2.5), (16000, 0.0)]
    elif content_type == "effects":
        anchors = [(31, 1.5), (125, 1.0), (500, 0.0), (2000, 1.5), (8000, 1.5), (16000, 0.5)]
    else:  # music
        anchors = [(31, 1.5), (125, 1.0), (1000, 0.0), (6000, 1.5), (16000, 1.0)]

    freqs = [a[0] for a in anchors]
    gains = [a[1] for a in anchors]
    interp = interpolate_bands(freqs, gains, STANDARD_31_FREQS)
    return {float(f): clamp_gain(g) for f, g in interp.items()}


class TargetSelector:
    """Selects the best enabled reference preset for a detected content type."""

    def __init__(
        self,
        library: PresetLibrary | None = None,
        learning: TargetLearning | None = None,
    ) -> None:
        self.library = library or PresetLibrary()
        self.learning = learning or TargetLearning()

    def select_target(self, content_type: str) -> SelectedTarget:
        ctype = content_type.strip().lower()
        candidates = self.library.get_enabled_for_content(ctype)
        if not candidates:
            return SelectedTarget(
                name=f"Built-in {ctype.title()} Target",
                preset_id=None,
                content_type=ctype,
                curve_31=_default_target_curve(ctype),
            )

        best = max(
            candidates,
            key=lambda entry: self.learning.score_preset(ctype, entry.id),
        )
        return SelectedTarget(
            name=best.name,
            preset_id=best.id,
            content_type=ctype,
            curve_31={float(f): float(g) for f, g in best.curve_31.items()},
        )
