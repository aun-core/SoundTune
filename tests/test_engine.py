"""Unit tests for soundtune.audio.engine."""

from soundtune.audio.engine import (
    DEFAULT_BRIDGE_INPUT,
    RealtimeAudioEngine,
    find_sounddevice_indices,
)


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
