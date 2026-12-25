"""Unit tests for soundtune.audio.engine."""

import sys

from soundtune.audio.engine import (
    DEFAULT_BRIDGE_INPUT,
    RealtimeAudioEngine,
    find_sounddevice_indices,
    has_virtual_cable,
)


class _FakeWasapiSettings:
    def __init__(self, auto_convert: bool = False) -> None:
        self.auto_convert = auto_convert


class _FakeSD:
    def query_hostapis(self):
        return [
            {"name": "MME"},
            {"name": "Windows WASAPI"},
        ]

    def query_devices(self):
        return [
            {
                "name": "Line 1 (Virtual Audio Cable)",
                "hostapi": 0,
                "max_input_channels": 2,
                "max_output_channels": 0,
                "default_samplerate": 44100.0,
            },
            {
                "name": "Line 1 (Virtual Audio Cable)",
                "hostapi": 1,
                "max_input_channels": 2,
                "max_output_channels": 0,
                "default_samplerate": 48000.0,
            },
            {
                "name": "Headphones (NuR_Soundbar20)",
                "hostapi": 1,
                "max_input_channels": 0,
                "max_output_channels": 2,
                "default_samplerate": 48000.0,
            },
        ]


def test_find_sounddevice_indices_prefers_wasapi_pair() -> None:
    in_idx, out_idx, sr = find_sounddevice_indices(
        DEFAULT_BRIDGE_INPUT,
        "Headphones (NuR_Soundbar20)",
        sd_module=_FakeSD(),
    )
    assert in_idx == 1
    assert out_idx == 2
    assert sr == 48000.0


def test_engine_blocks_loopback_to_same_device() -> None:
    errors: list[str] = []
    engine = RealtimeAudioEngine(
        input_device_name=DEFAULT_BRIDGE_INPUT,
        on_error=errors.append,
    )
    started = engine.start(DEFAULT_BRIDGE_INPUT)
    assert started is False
    assert errors and "loop" in errors[0].lower()


def test_engine_handles_empty_output_device() -> None:
    errors: list[str] = []
    engine = RealtimeAudioEngine(on_error=errors.append)
    assert engine.start("") is False
    assert errors


def test_virtual_cable_matches_alternate_device_name() -> None:
    class CableSD:
        def query_devices(self):
            return [
                {
                    "name": "CABLE Output (VB-Audio Virtual Cable)",
                    "max_input_channels": 2,
                }
            ]

    assert has_virtual_cable(sd_module=CableSD()) is True
    in_idx, _, _ = find_sounddevice_indices(
        DEFAULT_BRIDGE_INPUT,
        "Soundbar",
        sd_module=type(
            "CableAndOutputSD",
            (),
            {
                "query_hostapis": lambda self: [{"name": "Windows WASAPI"}],
                "query_devices": lambda self: [
                    {
                        "name": "CABLE Output (VB-Audio Virtual Cable)",
                        "hostapi": 0,
                        "max_input_channels": 2,
                        "max_output_channels": 0,
                        "default_samplerate": 48000.0,
                    },
                    {
                        "name": "USB DAC",
                        "hostapi": 0,
                        "max_input_channels": 0,
                        "max_output_channels": 2,
                        "default_samplerate": 44100.0,
                    },
                ],
            },
        )(),
    )
    assert in_idx == 0


def test_engine_tries_standard_rates_before_device_default(monkeypatch) -> None:
    rates: list[float] = []
    stream_channels: list[int] = []
    conversion_settings: list[tuple[_FakeWasapiSettings, _FakeWasapiSettings]] = []

    class FakeStream:
        def __init__(self, **kwargs):
            rates.append(kwargs["samplerate"])
            stream_channels.append(kwargs["channels"])
            conversion_settings.append(kwargs["extra_settings"])
            if kwargs["samplerate"] != 16000:
                raise ValueError("Invalid sample rate")
            self.active = False

        def start(self):
            self.active = True

        def stop(self):
            self.active = False

        def close(self):
            pass

    devices = [
        {
            "name": "Line 1 (Virtual Audio Cable)",
            "hostapi": 0,
            "max_input_channels": 2,
            "max_output_channels": 0,
            "default_samplerate": 48000,
        },
        {
            "name": "USB DAC",
            "hostapi": 0,
            "max_input_channels": 0,
            "max_output_channels": 1,
            "default_samplerate": 16000,
        },
    ]

    class FakeSD:
        Stream = FakeStream
        WasapiSettings = _FakeWasapiSettings

        def query_hostapis(self):
            return [{"name": "Windows WASAPI"}]

        def query_devices(self, device=None):
            return devices if device is None else devices[device]

    monkeypatch.setitem(sys.modules, "sounddevice", FakeSD())
    engine = RealtimeAudioEngine()
    assert engine.start("USB DAC") is True
    assert rates == [48000, 44100, 16000]
    assert stream_channels == [1, 1, 1]
    assert all(
        input_settings.auto_convert and output_settings.auto_convert
        for input_settings, output_settings in conversion_settings
    )
    engine.stop()


def test_engine_explains_mono_call_mode_failure(monkeypatch) -> None:
    errors: list[str] = []
    devices = [
        {
            "name": "Line 1 (Virtual Audio Cable)",
            "hostapi": 0,
            "max_input_channels": 2,
            "max_output_channels": 0,
            "default_samplerate": 48000,
        },
        {
            "name": "Bluetooth Headset Hands-Free",
            "hostapi": 0,
            "max_input_channels": 0,
            "max_output_channels": 1,
            "default_samplerate": 16000,
        },
    ]

    class FakeSD:
        WasapiSettings = _FakeWasapiSettings

        def query_hostapis(self):
            return [{"name": "Windows WASAPI"}]

        def query_devices(self, device=None):
            return devices if device is None else devices[device]

        def Stream(self, **_kwargs):
            raise ValueError("Invalid sample rate")

    monkeypatch.setitem(sys.modules, "sounddevice", FakeSD())
    engine = RealtimeAudioEngine(on_error=errors.append)
    assert engine.start("Bluetooth Headset Hands-Free") is False
    assert len(errors) == 1
    assert "output device appears to be in call mode" in errors[0].lower()


def test_engine_refreshes_portaudio_before_reporting_missing_output(monkeypatch) -> None:
    refreshes = []
    devices = [
        {
            "name": "Line 1 (Virtual Audio Cable)",
            "hostapi": 0,
            "max_input_channels": 2,
            "max_output_channels": 0,
            "default_samplerate": 48000,
        },
    ]

    class FakeStream:
        def __init__(self, **_kwargs):
            pass

        def start(self):
            pass

        def stop(self):
            pass

        def close(self):
            pass

    class FakeSD:
        WasapiSettings = _FakeWasapiSettings
        Stream = FakeStream

        def query_hostapis(self):
            return [{"name": "Windows WASAPI"}]

        def query_devices(self, device=None):
            return devices if device is None else devices[device]

        def _terminate(self):
            refreshes.append("terminate")

        def _initialize(self):
            refreshes.append("initialize")
            devices.append(
                {
                    "name": "Headphones (NuR_Soundbar20)",
                    "hostapi": 0,
                    "max_input_channels": 0,
                    "max_output_channels": 2,
                    "default_samplerate": 48000,
                }
            )

    monkeypatch.setitem(sys.modules, "sounddevice", FakeSD())
    engine = RealtimeAudioEngine()
    assert engine.start("Headphones (NuR_Soundbar20)") is True
    assert refreshes == ["terminate", "initialize"]


def test_callback_passes_audio_through_and_logs_once_on_error(caplog) -> None:
    import numpy as np

    class FailingDSP:
        def process(self, _indata):
            raise RuntimeError("boom")

    engine = RealtimeAudioEngine()
    callback = engine._make_callback(FailingDSP())

    indata = np.array([[0.25, -0.25], [0.5, -0.5]], dtype=np.float32)
    outdata = np.zeros_like(indata)

    with caplog.at_level("ERROR", logger="soundtune.audio.engine"):
        callback(indata, outdata, 2, None, None)
        callback(indata, outdata, 2, None, None)

    assert np.allclose(outdata, indata)
    error_records = [r for r in caplog.records if "passing input through unchanged" in r.message]
    assert len(error_records) == 1
