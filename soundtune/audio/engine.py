"""Real-time audio bridge using sounddevice (WASAPI) + RealtimeDSP."""

from __future__ import annotations

import logging
from typing import Any, Callable

from soundtune.audio.dsp import RealtimeDSP


def _get_logger() -> logging.Logger:
    try:
        from soundtune.utils.logger import get_logger

        return get_logger("soundtune.audio.engine")
    except Exception:
        return logging.getLogger("soundtune.audio.engine")


DEFAULT_BRIDGE_INPUT = "Line 1 (Virtual Audio Cable)"
DEFAULT_BLOCK_SIZE = 512


def find_sounddevice_indices(
    input_name: str,
    output_name: str,
    sd_module: Any = None,
) -> tuple[int | None, int | None, float]:
    """Find matching PortAudio (input_idx, output_idx, sample_rate) preferring WASAPI."""
    if sd_module is None:
        import sounddevice as sd_module  # type: ignore[import-untyped]

    apis = sd_module.query_hostapis()
    devices = sd_module.query_devices()

    api_priority = {
        "Windows WASAPI": 0,
        "Windows DirectSound": 1,
        "MME": 2,
        "Windows WDM-KS": 3,
    }

    in_candidates: list[tuple[int, int, float]] = []
    out_candidates: list[tuple[int, int, float]] = []

    in_target = input_name.strip().lower()
    out_target = output_name.strip().lower()

    for idx, dev in enumerate(devices):
        name_lower = str(dev.get("name", "")).strip().lower()
        api_name = str(apis[dev["hostapi"]].get("name", ""))
        prio = api_priority.get(api_name, 9)
        sr = float(dev.get("default_samplerate", 48000.0))

        if int(dev.get("max_input_channels", 0)) >= 2 and (
            name_lower == in_target or in_target in name_lower
        ):
            in_candidates.append((prio, idx, sr))

        if int(dev.get("max_output_channels", 0)) >= 2 and (
            name_lower == out_target or out_target in name_lower
        ):
            out_candidates.append((prio, idx, sr))

    in_candidates.sort(key=lambda item: item[0])
    out_candidates.sort(key=lambda item: item[0])

    if not in_candidates:
        return None, (out_candidates[0][1] if out_candidates else None), 48000.0
    if not out_candidates:
        return in_candidates[0][1], None, in_candidates[0][2]

    for in_prio, in_idx, in_sr in in_candidates:
        for out_prio, out_idx, _out_sr in out_candidates:
            if in_prio == out_prio:
                return in_idx, out_idx, in_sr

    return in_candidates[0][1], out_candidates[0][1], in_candidates[0][2]


def has_virtual_cable(sd_module: Any = None) -> bool:
    """Return True if a Virtual Audio Cable capture endpoint is available."""
    try:
        if sd_module is None:
            import sounddevice as sd_module  # type: ignore[import-untyped]
        for dev in sd_module.query_devices():
            if (
                int(dev.get("max_input_channels", 0)) >= 2
                and "line 1" in str(dev.get("name", "")).lower()
            ):
                return True
    except Exception:
        pass
    return False


class RealtimeAudioEngine:
    """Captures from Virtual Audio Cable and plays processed audio to output device."""

    def __init__(
        self,
        input_device_name: str = DEFAULT_BRIDGE_INPUT,
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        self.input_device_name = input_device_name
        self.on_error = on_error
        self._logger = _get_logger()
        self._stream: Any = None
        self._dsp: RealtimeDSP | None = None
        self._current_output: str | None = None
        self._last_settings: dict[str, Any] = {}
        self._last_enabled: bool = True

    @property
    def is_running(self) -> bool:
        return self._stream is not None and bool(getattr(self._stream, "active", False))

    @property
    def current_output_device(self) -> str | None:
        return self._current_output

    def update_settings(self, settings: dict[str, Any], enabled: bool = True) -> None:
        self._last_settings = dict(settings)
        self._last_enabled = bool(enabled)
        if self._dsp is not None:
            self._dsp.update(self._last_settings, enabled=self._last_enabled)

    def start(self, output_device_name: str) -> bool:
        """Start real-time audio processing to ``output_device_name``."""
        target = (output_device_name or "").strip()
        if not target:
            self._notify_error("No output device selected for Direct Engine.")
            return False

        # Loop-prevention guard: never capture and output on the same device.
        if target.lower() == self.input_device_name.strip().lower():
            self._notify_error(
                f"Select your speaker or soundbar (not {self.input_device_name}) to avoid an audio loop."
            )
            return False

        if self.is_running and self._current_output == target:
            return True

        self.stop()

        try:
            import sounddevice as sd  # type: ignore[import-untyped]
        except Exception as exc:
            self._notify_error(f"sounddevice is not installed: {exc}")
            return False

        in_idx, out_idx, default_sr = find_sounddevice_indices(
            self.input_device_name, target, sd_module=sd
        )
        if in_idx is None:
            self._notify_error(
                f"Virtual Audio Cable input '{self.input_device_name}' was not found."
            )
            return False
        if out_idx is None:
            self._notify_error(
                f"Output device '{target}' is not currently available for Direct Engine."
            )
            return False

        # Try device default rate first, then standard rates.
        candidate_rates: list[float] = []
        for rate in (default_sr, 48000.0, 44100.0):
            if rate not in candidate_rates:
                candidate_rates.append(rate)

        last_exc: Exception | None = None
        for sr in candidate_rates:
            try:
                dsp = RealtimeDSP(sample_rate=sr, channels=2)
                dsp.update(self._last_settings, enabled=self._last_enabled)

                def _callback(indata, outdata, frames, time_info, status) -> None:
                    # Never log or allocate heavily inside the audio callback.
                    outdata[:] = dsp.process(indata)

                stream = sd.Stream(
                    device=(in_idx, out_idx),
                    samplerate=sr,
                    blocksize=DEFAULT_BLOCK_SIZE,
                    channels=2,
                    dtype="float32",
                    latency="low",
                    callback=_callback,
                )
                stream.start()
                self._dsp = dsp
                self._stream = stream
                self._current_output = target
                self._logger.info(
                    "Direct Engine started: '%s' -> '%s' at %.0f Hz",
                    self.input_device_name,
                    target,
                    sr,
                )
                return True
            except Exception as exc:
                last_exc = exc

        self._notify_error(f"Could not start Direct Engine on '{target}': {last_exc}")
        return False

    def stop(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self._current_output = None

    def _notify_error(self, message: str) -> None:
        self._logger.error(message)
        if self.on_error is not None:
            try:
                self.on_error(message)
            except Exception:
                pass
