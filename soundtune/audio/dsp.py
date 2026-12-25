"""Real-time numpy/scipy DSP processor for SoundTune (EQ, gain leveling, limiter)."""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.signal import sosfilt

from soundtune.audio.eq_bands import clamp_gain


def _rbj_low_shelf(freq_hz: float, gain_db: float, q: float, fs: float) -> np.ndarray:
    if abs(gain_db) < 1e-4:
        return np.array([1.0, 0.0, 0.0, 1.0, 0.0, 0.0], dtype=np.float64)
    a = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * freq_hz / fs
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * max(q, 0.1))
    two_sqrt_a_alpha = 2.0 * math.sqrt(a) * alpha

    b0 = a * ((a + 1.0) - (a - 1.0) * cos_w0 + two_sqrt_a_alpha)
    b1 = 2.0 * a * ((a - 1.0) - (a + 1.0) * cos_w0)
    b2 = a * ((a + 1.0) - (a - 1.0) * cos_w0 - two_sqrt_a_alpha)
    a0 = (a + 1.0) + (a - 1.0) * cos_w0 + two_sqrt_a_alpha
    a1 = -2.0 * ((a - 1.0) + (a + 1.0) * cos_w0)
    a2 = (a + 1.0) + (a - 1.0) * cos_w0 - two_sqrt_a_alpha
    return np.array([b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0], dtype=np.float64)


def _rbj_high_shelf(freq_hz: float, gain_db: float, q: float, fs: float) -> np.ndarray:
    if abs(gain_db) < 1e-4:
        return np.array([1.0, 0.0, 0.0, 1.0, 0.0, 0.0], dtype=np.float64)
    a = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * freq_hz / fs
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * max(q, 0.1))
    two_sqrt_a_alpha = 2.0 * math.sqrt(a) * alpha

    b0 = a * ((a + 1.0) + (a - 1.0) * cos_w0 + two_sqrt_a_alpha)
    b1 = -2.0 * a * ((a - 1.0) + (a + 1.0) * cos_w0)
    b2 = a * ((a + 1.0) + (a - 1.0) * cos_w0 - two_sqrt_a_alpha)
    a0 = (a + 1.0) - (a - 1.0) * cos_w0 + two_sqrt_a_alpha
    a1 = 2.0 * ((a - 1.0) - (a + 1.0) * cos_w0)
    a2 = (a + 1.0) - (a - 1.0) * cos_w0 - two_sqrt_a_alpha
    return np.array([b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0], dtype=np.float64)


def _rbj_peaking(freq_hz: float, gain_db: float, q: float, fs: float) -> np.ndarray:
    if abs(gain_db) < 1e-4:
        return np.array([1.0, 0.0, 0.0, 1.0, 0.0, 0.0], dtype=np.float64)
    a = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * freq_hz / fs
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * max(q, 0.1))

    b0 = 1.0 + alpha * a
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * a
    a0 = 1.0 + alpha / a
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / a
    return np.array([b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0], dtype=np.float64)


@dataclass(frozen=True)
class DSPConfig:
    enabled: bool = True
    bass_db: float = 0.0
    mid_db: float = 0.0
    treble_db: float = 0.0
    dialogue_db: float = 0.0
    loudness_db: float = 0.0
    leveling_enabled: bool = False
    leveling_strength: float = 0.5
    limiter_enabled: bool = True
    limiter_threshold_db: float = -3.0
    limiter_release_ms: float = 150.0
    eq_bands: dict[float, float] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DSPConfig":
        return cls(
            enabled=bool(data.get("enabled", True)),
            bass_db=float(data.get("bass_db", 0.0)),
            mid_db=float(data.get("mid_db", 0.0)),
            treble_db=float(data.get("treble_db", 0.0)),
            dialogue_db=float(data.get("dialogue_db", 0.0)),
            loudness_db=float(data.get("loudness_db", 0.0)),
            leveling_enabled=bool(data.get("leveling_enabled", False)),
            leveling_strength=max(0.0, min(1.0, float(data.get("leveling_strength", 0.5)))),
            limiter_enabled=bool(data.get("limiter_enabled", True)),
            limiter_threshold_db=max(-18.0, min(0.0, float(data.get("limiter_threshold_db", -3.0)))),
            limiter_release_ms=max(20.0, min(1000.0, float(data.get("limiter_release_ms", 150.0)))),
            eq_bands=data.get("eq_bands") if isinstance(data.get("eq_bands"), dict) else None,
        )


class RealtimeDSP:
    """Stateful, lock-safe real-time EQ, gain leveler, and peak limiter."""

    def __init__(self, sample_rate: float = 48000.0, channels: int = 2) -> None:
        self.sample_rate = float(sample_rate)
        self.channels = max(1, int(channels))
        self._lock = threading.Lock()
        self._config = DSPConfig()
        self._sos = self._build_sos(self._config)
        # Filter state shape: (n_sections, channels, 2)
        self._zi = np.zeros((len(self._sos), self.channels, 2), dtype=np.float64)
        self._leveler_gain = 1.0
        self._limiter_env = 0.0
        self._target_sys_gain = 1.0
        self._current_sys_gain = 1.0

    def _build_sos(self, cfg: DSPConfig) -> np.ndarray:
        fs = self.sample_rate
        if cfg.eq_bands:
            band_map = {
                float(freq): clamp_gain(float(gain))
                for freq, gain in cfg.eq_bands.items()
            }
            frequencies = sorted(band_map)
            sections = [
                _rbj_peaking(freq, band_map[freq], 1.0, fs)
                for freq in frequencies
            ]
            return np.vstack(sections)
        return np.vstack(
            [
                _rbj_low_shelf(120.0, cfg.bass_db, 0.71, fs),
                _rbj_peaking(1000.0, cfg.mid_db, 1.0, fs),
                _rbj_high_shelf(6000.0, cfg.treble_db, 0.71, fs),
                _rbj_peaking(2500.0, cfg.dialogue_db, 1.4, fs),
            ]
        )

    def update(self, settings: dict[str, Any], enabled: bool = True) -> None:
        """Update EQ/limiter parameters safely from the UI thread."""
        merged = dict(settings)
        merged["enabled"] = enabled
        cfg = DSPConfig.from_dict(merged)
        sos = self._build_sos(cfg)
        with self._lock:
            self._config = cfg
            self._sos = sos
            if len(sos) != self._zi.shape[0] or self.channels != self._zi.shape[1]:
                self._zi = np.zeros((len(sos), self.channels, 2), dtype=np.float64)

    def set_system_volume(self, scalar: float, muted: bool = False) -> None:
        """Mirror Windows default endpoint volume (0..1) and mute state smoothly."""
        if muted:
            target = 0.0
        else:
            clamped = max(0.0, min(1.0, float(scalar)))
            # Quadratic taper feels natural on Windows audio endpoints.
            target = clamped * clamped
        with self._lock:
            self._target_sys_gain = target

    def reset_state(self) -> None:
        with self._lock:
            self._zi.fill(0.0)
            self._leveler_gain = 1.0
            self._limiter_env = 0.0

    def process(self, block: np.ndarray) -> np.ndarray:
        """Process a `(frames, channels)` float32 audio block in real time."""
        if block.size == 0:
            return block

        # Ensure that filter coefficients and filter state are swapped atomically.
        # Without this lock, switching 10/31-band curves can make the callback
        # use an old SOS state shape during a live audio stream.
        with self._lock:
            cfg = self._config
            sos = self._sos
            target_sys = self._target_sys_gain

            if not cfg.enabled:
                if abs(target_sys - 1.0) < 1e-4 and abs(self._current_sys_gain - 1.0) < 1e-4:
                    return block
                y = block.astype(np.float64, copy=True)
                if y.ndim == 1:
                    y = y[:, np.newaxis]
            else:
                if block.ndim == 1:
                    x = block[:, np.newaxis].astype(np.float64, copy=False)
                else:
                    x = block.astype(np.float64, copy=False)

                if x.shape[1] == self._zi.shape[1] and len(sos) == self._zi.shape[0]:
                    y, self._zi = sosfilt(sos, x, axis=0, zi=self._zi)
                else:
                    y = sosfilt(sos, x, axis=0)
                    if x.shape[1] == self.channels:
                        self._zi = np.zeros(
                            (len(sos), self.channels, 2),
                            dtype=np.float64,
                        )

        if cfg.enabled:
            # 2. Loudness makeup gain (dB -> linear)
            if abs(cfg.loudness_db) > 1e-4:
                y *= 10.0 ** (cfg.loudness_db / 20.0)

            # 3. Gentle gain leveling (1.5s RMS window)
            if cfg.leveling_enabled and cfg.leveling_strength > 0.0:
                rms = float(np.sqrt(np.mean(y * y) + 1e-12))
                if rms > 1e-5:  # Ignore pure silence
                    target_rms = 0.14  # ~ -17 dBFS comfortable speech/music target
                    desired = target_rms / rms
                    # Blend by leveling_strength and clamp to sensible bounds [-9 dB, +9 dB]
                    desired = max(0.35, min(2.8, desired))
                    blended = 1.0 + cfg.leveling_strength * (desired - 1.0)
                    dt = y.shape[0] / self.sample_rate
                    alpha = min(1.0, dt / 1.5)
                    self._leveler_gain += alpha * (blended - self._leveler_gain)
                    y *= self._leveler_gain

            # 4. Peak / loudness limiter (fast attack, configurable release)
            if cfg.limiter_enabled:
                thresh_lin = 10.0 ** (cfg.limiter_threshold_db / 20.0)
                peak = float(np.max(np.abs(y)))
                dt = y.shape[0] / self.sample_rate
                release_coeff = math.exp(-dt / max(0.02, cfg.limiter_release_ms / 1000.0))
                if peak > self._limiter_env:
                    self._limiter_env = peak
                else:
                    self._limiter_env = release_coeff * self._limiter_env + (1.0 - release_coeff) * peak

                if self._limiter_env > thresh_lin:
                    gain = thresh_lin / self._limiter_env
                    y *= gain
                # Hard safety ceiling against single-sample spikes
                np.clip(y, -thresh_lin, thresh_lin, out=y)

        # 5. Smooth Windows volume / mute mirroring (for Fn+F2/F3/Mute over Virtual Audio Cable)
        if abs(target_sys - self._current_sys_gain) > 1e-4:
            ramp = np.linspace(self._current_sys_gain, target_sys, y.shape[0], dtype=np.float64)
            y *= ramp[:, np.newaxis]
            self._current_sys_gain = target_sys
        elif abs(target_sys - 1.0) > 1e-4:
            y *= target_sys

        # Final digital safety clip
        np.clip(y, -0.99, 0.99, out=y)

        if block.ndim == 1:
            return y[:, 0].astype(np.float32)
        return y.astype(np.float32)
