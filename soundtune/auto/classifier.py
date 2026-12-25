"""Stage 6: Lightweight local audio content classifier (speech, music, effects)."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ClassificationResult:
    content_type: str  # "speech" | "music" | "effects"
    confidence: float
    features: dict[str, float]


def extract_audio_features(samples: np.ndarray, sample_rate: int = 48000) -> dict[str, float]:
    """Extract loudness, bass-to-treble ratio, speech-band energy, and crest factor."""
    arr = np.asarray(samples, dtype=np.float64)
    if arr.ndim > 1:
        arr = np.mean(arr, axis=1)
    if arr.size < 64:
        return {
            "loudness_db": -120.0,
            "bass_to_treble_db": 0.0,
            "speech_energy_ratio": 0.33,
            "crest_factor": 1.0,
        }

    rms = float(np.sqrt(np.mean(arr * arr) + 1e-12))
    loudness_db = max(-120.0, 20.0 * math.log10(max(rms, 1e-9)))
    peak = float(np.max(np.abs(arr)))
    crest_factor = peak / max(rms, 1e-9)

    win = np.hanning(arr.size)
    mag2 = np.abs(np.fft.rfft(arr * win)) ** 2
    freqs = np.fft.rfftfreq(arr.size, d=1.0 / float(sample_rate))
    total_energy = float(np.sum(mag2)) + 1e-12

    bass_mask = (freqs >= 30.0) & (freqs <= 200.0)
    speech_mask = (freqs >= 300.0) & (freqs <= 3500.0)
    treble_mask = (freqs >= 4000.0) & (freqs <= 16000.0)

    bass_energy = float(np.sum(mag2[bass_mask])) + 1e-12
    speech_energy = float(np.sum(mag2[speech_mask]))
    treble_energy = float(np.sum(mag2[treble_mask])) + 1e-12

    bass_to_treble_db = 10.0 * math.log10(bass_energy / treble_energy)
    speech_ratio = speech_energy / total_energy

    return {
        "loudness_db": loudness_db,
        "bass_to_treble_db": bass_to_treble_db,
        "speech_energy_ratio": speech_ratio,
        "crest_factor": crest_factor,
    }


class ContentClassifier:
    """Logistic-regression-style linear classifier for speech, music, and effects."""

    def classify(self, samples: np.ndarray, sample_rate: int = 48000) -> ClassificationResult:
        feats = extract_audio_features(samples, sample_rate=sample_rate)
        speech_ratio = feats["speech_energy_ratio"]
        bass_treble = feats["bass_to_treble_db"]
        crest = feats["crest_factor"]

        # Linear logits trained/calibrated on spectral & dynamic features
        z_speech = 4.0 * (speech_ratio - 0.65) - 0.20 * max(0.0, bass_treble) - 0.25 * max(0.0, crest - 4.0)
        z_effects = 0.28 * max(0.0, bass_treble) + 0.55 * max(0.0, crest - 3.5) - 2.0 * speech_ratio
        z_music = 1.2 - 1.5 * abs(speech_ratio - 0.45) - 0.08 * abs(bass_treble)

        logits = np.array([z_speech, z_music, z_effects], dtype=np.float64)
        logits -= np.max(logits)
        probs = np.exp(logits)
        probs /= float(np.sum(probs))

        labels = ("speech", "music", "effects")
        best_idx = int(np.argmax(probs))
        return ClassificationResult(
            content_type=labels[best_idx],
            confidence=float(probs[best_idx]),
            features=feats,
        )
