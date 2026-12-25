"""Stage 4: Microphone calibration signal generation, analysis, and per-device storage."""

from __future__ import annotations

import json
import math
import os
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np

from soundtune.audio.eq_bands import EQ_MAX_DB, EQ_MIN_DB, STANDARD_31_FREQS, clamp_gain
from soundtune.utils.constants import APP_DATA_DIR
from soundtune.utils.logger import get_logger

CALIBRATION_FILE = APP_DATA_DIR / "calibrations.json"
DEFAULT_MAX_NOISE_DB = -32.0


def generate_pink_noise(
    duration_s: float = 3.0,
    sample_rate: int = 48000,
    amplitude: float = 0.20,
    seed: int = 42,
) -> np.ndarray:
    """Generate a deterministic, comfortable-level pink-noise test signal."""
    n = max(1, int(round(duration_s * sample_rate)))
    rng = np.random.default_rng(seed)
    white = rng.standard_normal(n)
    spectrum = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, d=1.0 / sample_rate)
    scale = np.ones_like(freqs)
    nonzero = freqs > 0
    scale[nonzero] = 1.0 / np.sqrt(freqs[nonzero])
    pink = np.fft.irfft(spectrum * scale, n=n)
    peak = float(np.max(np.abs(pink)) or 1.0)
    pink = (pink / peak) * float(amplitude)
    return pink.astype(np.float32)


def generate_log_sweep(
    duration_s: float = 3.0,
    sample_rate: int = 48000,
    f_start: float = 20.0,
    f_end: float = 20000.0,
    amplitude: float = 0.20,
) -> np.ndarray:
    """Generate a logarithmic sine sweep from ``f_start`` to ``f_end`` Hz."""
    n = max(1, int(round(duration_s * sample_rate)))
    t = np.arange(n, dtype=np.float64) / float(sample_rate)
    k = math.log(f_end / f_start) / max(duration_s, 1e-3)
    phase = (2.0 * math.pi * f_start / k) * (np.exp(k * t) - 1.0)
    sweep = float(amplitude) * np.sin(phase)
    fade_len = min(n // 10, int(0.03 * sample_rate))
    if fade_len > 1:
        win = np.linspace(0.0, 1.0, fade_len)
        sweep[:fade_len] *= win
        sweep[-fade_len:] *= win[::-1]
    return sweep.astype(np.float32)


def measure_noise_floor_db(recording: np.ndarray) -> float:
    """Return RMS level of a recording in dBFS."""
    arr = np.asarray(recording, dtype=np.float64)
    if arr.size == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(arr * arr)))
    if rms <= 1e-9:
        return -120.0
    return max(-120.0, 20.0 * math.log10(rms))


def is_room_too_noisy(noise_db: float, max_db: float = DEFAULT_MAX_NOISE_DB) -> bool:
    """Return True when ambient noise exceeds the quiet-room threshold."""
    return float(noise_db) > float(max_db)


def compute_correction_curve(
    recorded: np.ndarray,
    reference: np.ndarray,
    sample_rate: int = 48000,
    band_freqs: tuple[float, ...] = STANDARD_31_FREQS,
) -> dict[float, float]:
    """Compute per-band EQ correction (in dB) so recorded response approaches flat.

    Positive values boost recessed frequencies; negative values tame peaks.
    """
    rec = np.asarray(recorded, dtype=np.float64)
    ref = np.asarray(reference, dtype=np.float64)
    if rec.ndim > 1:
        rec = np.mean(rec, axis=1)
    if ref.ndim > 1:
        ref = np.mean(ref, axis=1)

    n = min(rec.size, ref.size)
    if n < 64:
        return {float(f): 0.0 for f in band_freqs}

    rec = rec[:n]
    ref = ref[:n]
    window = np.hanning(n)
    rec_mag = np.abs(np.fft.rfft(rec * window)) + 1e-9
    ref_mag = np.abs(np.fft.rfft(ref * window)) + 1e-9
    freqs = np.fft.rfftfreq(n, d=1.0 / float(sample_rate))

    raw_diffs: list[float] = []
    for fc in band_freqs:
        low = fc / (2.0 ** (1.0 / 6.0))
        high = fc * (2.0 ** (1.0 / 6.0))
        mask = (freqs >= low) & (freqs <= high)
        if not np.any(mask):
            nearest_idx = int(np.argmin(np.abs(freqs - fc)))
            rec_energy = float(rec_mag[nearest_idx])
            ref_energy = float(ref_mag[nearest_idx])
        else:
            rec_energy = float(np.sqrt(np.mean(rec_mag[mask] ** 2)))
            ref_energy = float(np.sqrt(np.mean(ref_mag[mask] ** 2)))
        diff_db = 20.0 * math.log10(ref_energy / max(rec_energy, 1e-9))
        raw_diffs.append(diff_db)

    median_offset = float(np.median(raw_diffs))
    curve: dict[float, float] = {}
    for fc, diff in zip(band_freqs, raw_diffs):
        centered = max(EQ_MIN_DB, min(EQ_MAX_DB, diff - median_offset))
        curve[float(fc)] = clamp_gain(centered)
    return curve


def cleanup_raw_recording(
    buffer: np.ndarray | None = None,
    temp_paths: list[Path] | None = None,
) -> None:
    """Delete any temporary recording files and clear in-memory audio buffers."""
    if buffer is not None and isinstance(buffer, np.ndarray) and buffer.flags.writeable:
        buffer.fill(0.0)
    for path in temp_paths or []:
        try:
            if path.exists():
                path.unlink()
        except OSError:
            pass


@dataclass
class CalibrationResult:
    device_name: str
    curve_31: dict[float, float]
    noise_floor_db: float
    signal_type: str
    measured_at: str
    summary: str


class CalibrationStore:
    """Persists per-device calibration correction curves in JSON."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or CALIBRATION_FILE
        self._logger = get_logger("soundtune.audio.calibration")

    def _read_all(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception as exc:
            self._logger.error("Could not read calibrations file %s: %s", self.path, exc)
            return {}

    def _write_all(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, indent=2)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{self.path.stem}.",
            suffix=".tmp",
            dir=str(self.path.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def save_calibration(self, result: CalibrationResult) -> None:
        data = self._read_all()
        data[result.device_name] = {
            "device_name": result.device_name,
            "curve_31": {str(k): float(v) for k, v in result.curve_31.items()},
            "noise_floor_db": float(result.noise_floor_db),
            "signal_type": result.signal_type,
            "measured_at": result.measured_at,
            "summary": result.summary,
        }
        self._write_all(data)

    def get_calibration(self, device_name: str) -> CalibrationResult | None:
        data = self._read_all()
        entry = data.get(device_name)
        if not isinstance(entry, dict):
            return None
        raw_curve = entry.get("curve_31") or {}
        curve = {float(k): float(v) for k, v in raw_curve.items()}
        return CalibrationResult(
            device_name=str(entry.get("device_name", device_name)),
            curve_31=curve,
            noise_floor_db=float(entry.get("noise_floor_db", -60.0)),
            signal_type=str(entry.get("signal_type", "pink_noise")),
            measured_at=str(entry.get("measured_at", "")),
            summary=str(entry.get("summary", "")),
        )

    def delete_calibration(self, device_name: str) -> bool:
        data = self._read_all()
        if device_name in data:
            del data[device_name]
            self._write_all(data)
            return True
        return False


class CalibrationSession:
    """Runs microphone calibration with stop/cancel support and automatic cleanup."""

    def __init__(self, sd_module: Any = None, max_noise_db: float = DEFAULT_MAX_NOISE_DB) -> None:
        self._sd = sd_module
        self.max_noise_db = float(max_noise_db)
        self._stop_event = threading.Event()
        self._logger = get_logger("soundtune.audio.calibration")

    def stop(self) -> None:
        self._stop_event.set()

    @property
    def is_stopped(self) -> bool:
        return self._stop_event.is_set()

    def run(
        self,
        device_name: str,
        signal_type: str = "pink_noise",
        sample_rate: int = 48000,
        duration_s: float = 3.0,
        on_progress: Callable[[int, str], None] | None = None,
        on_mic_state: Callable[[bool], None] | None = None,
    ) -> CalibrationResult:
        """Execute quiet-room check, play+record test signal, and compute curve."""
        self._stop_event.clear()
        sd = self._sd
        if sd is None:
            import sounddevice as sd  # type: ignore[import-untyped]

        raw_noise: np.ndarray | None = None
        raw_rec: np.ndarray | None = None

        try:
            if on_progress:
                on_progress(10, "Checking room noise...")
            if on_mic_state:
                on_mic_state(True)

            noise_frames = max(1, int(round(0.8 * sample_rate)))
            raw_noise = sd.rec(noise_frames, samplerate=sample_rate, channels=1, dtype="float32")
            sd.wait()

            if on_mic_state:
                on_mic_state(False)

            if self._stop_event.is_set():
                raise InterruptedError("Calibration stopped by user.")

            noise_db = measure_noise_floor_db(raw_noise)
            if is_room_too_noisy(noise_db, self.max_noise_db):
                raise RuntimeError(
                    f"Room is too noisy ({noise_db:.1f} dBFS). "
                    "Please quiet the room and try again."
                )

            if on_progress:
                on_progress(40, "Playing test signal and recording...")

            if signal_type == "sweep":
                signal = generate_log_sweep(duration_s=duration_s, sample_rate=sample_rate)
            else:
                signal = generate_pink_noise(duration_s=duration_s, sample_rate=sample_rate)

            stereo_sig = np.column_stack([signal, signal])
            if on_mic_state:
                on_mic_state(True)

            raw_rec = sd.playrec(stereo_sig, samplerate=sample_rate, channels=1, dtype="float32")
            sd.wait()

            if on_mic_state:
                on_mic_state(False)

            if self._stop_event.is_set():
                raise InterruptedError("Calibration stopped by user.")

            if on_progress:
                on_progress(85, "Calculating correction curve...")

            curve = compute_correction_curve(raw_rec, signal, sample_rate=sample_rate)
            max_adj = max((abs(v) for v in curve.values()), default=0.0)
            summary = (
                f"Measured {device_name} ({signal_type.replace('_', ' ')}), "
                f"room noise {noise_db:.1f} dBFS, max correction {max_adj:.1f} dB."
            )
            if on_progress:
                on_progress(100, "Calibration complete.")

            return CalibrationResult(
                device_name=device_name,
                curve_31=curve,
                noise_floor_db=noise_db,
                signal_type=signal_type,
                measured_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                summary=summary,
            )
        finally:
            if on_mic_state:
                on_mic_state(False)
            if self._stop_event.is_set():
                try:
                    sd.stop()
                except Exception:
                    pass
            cleanup_raw_recording(raw_noise)
            cleanup_raw_recording(raw_rec)
