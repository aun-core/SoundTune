"""Real-time audio bridge using sounddevice (WASAPI) + RealtimeDSP."""

from __future__ import annotations

import logging
from collections import deque
import threading
from typing import Any, Callable

import numpy as np

from soundtune.audio.devices import get_default_endpoint_volume
from soundtune.audio.dsp import RealtimeDSP


def _get_logger() -> logging.Logger:
    try:
        from soundtune.utils.logger import get_logger

        return get_logger("soundtune.audio.engine")
    except Exception:
        return logging.getLogger("soundtune.audio.engine")


DEFAULT_BRIDGE_INPUT = "Line 1 (Virtual Audio Cable)"
DEFAULT_BLOCK_SIZE = 512


def _is_virtual_cable_name(name: str) -> bool:
    lowered = name.strip().lower()
    return "virtual audio cable" in lowered or "cable output" in lowered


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
    look_for_virtual_cable = _is_virtual_cable_name(input_name)

    for idx, dev in enumerate(devices):
        name_lower = str(dev.get("name", "")).strip().lower()
        api_name = str(apis[dev["hostapi"]].get("name", ""))
        prio = api_priority.get(api_name, 9)
        sr = float(dev.get("default_samplerate", 48000.0))

        has_input = int(dev.get("max_input_channels", 0)) >= 1
        if look_for_virtual_cable:
            matches_input = _is_virtual_cable_name(name_lower)
        else:
            matches_input = name_lower == in_target or in_target in name_lower
        if has_input and matches_input:
            in_candidates.append((prio, idx, sr))

        if int(dev.get("max_output_channels", 0)) >= 1 and (
            name_lower == out_target or out_target in name_lower
        ):
            out_candidates.append((prio, idx, sr))

    in_candidates.sort(key=lambda item: item[0])
    out_candidates.sort(key=lambda item: item[0])

    if not in_candidates:
        return None, (out_candidates[0][1] if out_candidates else None), 48000.0
    if not out_candidates:
        available_outputs = [
            f"{str(dev.get('name', '')).strip()} "
            f"[{apis[dev['hostapi']].get('name', 'unknown API')}, "
            f"{int(dev.get('max_output_channels', 0))} channel(s)]"
            for dev in devices
            if int(dev.get("max_output_channels", 0)) >= 1
        ]
        _get_logger().error(
            "PortAudio found no output matching %r. Available output endpoints: %s",
            output_name,
            "; ".join(available_outputs) or "(none)",
        )
        return in_candidates[0][1], None, in_candidates[0][2]

    for in_prio, in_idx, in_sr in in_candidates:
        for out_prio, out_idx, out_sr in out_candidates:
            if in_prio == out_prio:
                return in_idx, out_idx, out_sr

    return in_candidates[0][1], out_candidates[0][1], out_candidates[0][2]


def refresh_sounddevice_devices(sd_module: Any) -> bool:
    """Ask PortAudio to rescan Windows endpoints after a Bluetooth reconnect."""
    reinitialized = False
    try:
        terminate = getattr(sd_module, "_terminate", None)
        initialize = getattr(sd_module, "_initialize", None)
        if callable(terminate) and callable(initialize):
            terminate()
            initialize()
            reinitialized = True
    except Exception:
        reinitialized = False
    return reinitialized


def has_virtual_cable(sd_module: Any = None) -> bool:
    """Return True if a Virtual Audio Cable capture endpoint is available."""
    if sd_module is None:
        import sounddevice as sd_module  # type: ignore[import-untyped]
    return any(
        int(dev.get("max_input_channels", 0)) >= 1
        and _is_virtual_cable_name(str(dev.get("name", "")))
        for dev in sd_module.query_devices()
    )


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
        self._callback_error_logged: bool = False
        self._tap_enabled: bool = False
        self._tap_lock = threading.Lock()
        self._tap_chunks: deque[np.ndarray] = deque(maxlen=150)
        self._sample_rate: float = 48000.0
        self._vol_stop = threading.Event()
        self._vol_thread: threading.Thread | None = None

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
                f"{self.input_device_name} is the Direct Engine input, not an output speaker. "
                "Choose your physical speaker or soundbar to avoid an audio loop."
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

        try:
            in_idx, out_idx, default_sr = find_sounddevice_indices(
                self.input_device_name, target, sd_module=sd
            )
        except Exception as exc:
            self._notify_error(f"Could not query Direct Engine audio devices: {exc}")
            return False
        if in_idx is None:
            input_names = [
                str(dev.get("name", ""))
                for dev in sd.query_devices()
                if int(dev.get("max_input_channels", 0)) >= 1
            ]
            self._logger.error(
                "Virtual Audio Cable input was not found. Available input devices: %s",
                input_names,
            )
            self._notify_error(
                f"Virtual Audio Cable input '{self.input_device_name}' was not found."
            )
            return False
        if out_idx is None:
            refresh_sounddevice_devices(sd)
            try:
                in_idx, out_idx, default_sr = find_sounddevice_indices(
                    self.input_device_name, target, sd_module=sd
                )
            except Exception as exc:
                self._notify_error(
                    f"Could not refresh Direct Engine audio devices: {exc}"
                )
                return False
            if out_idx is None:
                self._notify_error(
                    f"Output device '{target}' is not currently available for Direct Engine."
                )
                return False

        try:
            input_info = sd.query_devices(in_idx)
            output_info = sd.query_devices(out_idx)
        except Exception as exc:
            self._notify_error(f"Could not inspect Direct Engine audio devices: {exc}")
            return False
        channels = min(
            2,
            int(input_info.get("max_input_channels", 2)),
            int(output_info.get("max_output_channels", 2)),
        )
        default_sr = float(output_info.get("default_samplerate", default_sr))
        if channels < 1:
            self._notify_error(f"Output device '{target}' has no usable audio channels.")
            return False

        extra_settings = None
        try:
            hostapis = sd.query_hostapis()
            input_api = str(hostapis[int(input_info["hostapi"])].get("name", ""))
            output_api = str(hostapis[int(output_info["hostapi"])].get("name", ""))
            if input_api == output_api == "Windows WASAPI":
                extra_settings = (
                    sd.WasapiSettings(auto_convert=True),
                    sd.WasapiSettings(auto_convert=True),
                )
        except Exception as exc:
            self._notify_error(f"Could not configure Direct Engine audio conversion: {exc}")
            return False

        candidate_rates: list[float] = []
        for rate in (48000.0, 44100.0, default_sr):
            if rate not in candidate_rates:
                candidate_rates.append(rate)

        last_exc: Exception | None = None
        for sr in candidate_rates:
            try:
                dsp = RealtimeDSP(sample_rate=sr, channels=channels)
                dsp.update(self._last_settings, enabled=self._last_enabled)
                self._callback_error_logged = False
                callback = self._make_callback(dsp)

                stream = sd.Stream(
                    device=(in_idx, out_idx),
                    samplerate=sr,
                    blocksize=DEFAULT_BLOCK_SIZE,
                    channels=channels,
                    dtype="float32",
                    latency="low",
                    callback=callback,
                    extra_settings=extra_settings,
                )
                stream.start()
                self._dsp = dsp
                self._stream = stream
                self._current_output = target
                self._sample_rate = float(sr)
                self._start_volume_watcher(dsp)
                self._logger.info(
                    "Direct Engine started: '%s' -> '%s' at %.0f Hz, %d channel(s), "
                    "WASAPI auto-conversion %s",
                    self.input_device_name,
                    target,
                    sr,
                    channels,
                    "enabled" if extra_settings is not None else "disabled",
                )
                return True
            except Exception as exc:
                last_exc = exc

        details = f"Could not start Direct Engine on '{target}': {last_exc}"
        if channels == 1 and default_sr <= 16000:
            details += (
                " Your output device appears to be in call mode. Play audio through it normally, "
                "or turn off microphone use for this device in Windows Sound settings."
            )
        self._notify_error(details)
        return False

    def stop(self) -> None:
        self._vol_stop.set()
        if self._vol_thread is not None:
            self._vol_thread.join(timeout=0.3)
            self._vol_thread = None
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self._current_output = None

    def _start_volume_watcher(self, dsp: RealtimeDSP) -> None:
        self._vol_stop.clear()

        def _poll() -> None:
            while not self._vol_stop.is_set():
                vol = get_default_endpoint_volume()
                if vol is not None:
                    dsp.set_system_volume(vol[0], vol[1])
                self._vol_stop.wait(0.08)

        self._vol_thread = threading.Thread(target=_poll, daemon=True)
        self._vol_thread.start()

    def set_tap_enabled(self, enabled: bool) -> None:
        self._tap_enabled = bool(enabled)
        if not enabled:
            with self._tap_lock:
                self._tap_chunks.clear()

    def get_recent_audio(self, max_seconds: float = 1.5) -> tuple[np.ndarray | None, int]:
        """Return concatenated recent mono/stereo audio for Auto Sound analysis."""
        with self._tap_lock:
            if not self._tap_chunks:
                return None, int(self._sample_rate)
            chunks = list(self._tap_chunks)
        joined = np.concatenate(chunks, axis=0)
        max_samples = max(1, int(round(max_seconds * self._sample_rate)))
        if joined.shape[0] > max_samples:
            joined = joined[-max_samples:]
        return joined, int(self._sample_rate)

    def _make_callback(self, dsp: Any):
        """Build a real-time audio callback that never raises an exception."""

        def _callback(indata, outdata, frames, time_info, status) -> None:
            try:
                if self._tap_enabled:
                    with self._tap_lock:
                        self._tap_chunks.append(np.array(indata, dtype=np.float32, copy=True))
                outdata[:] = dsp.process(indata)
            except Exception as exc:
                outdata[:] = indata
                if not self._callback_error_logged:
                    self._callback_error_logged = True
                    self._logger.error(
                        "Audio processing error; passing input through unchanged: %s",
                        exc,
                    )

        return _callback

    def _notify_error(self, message: str) -> None:
        self._logger.error(message)
        if self.on_error is not None:
            try:
                self.on_error(message)
            except Exception:
                pass
