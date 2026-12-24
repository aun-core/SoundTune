"""Unit tests for soundtune.audio.devices."""

import sys
import types
from types import SimpleNamespace

from soundtune.audio.devices import (
    AudioDevice,
    get_default_playback_device,
    is_device_connected,
    list_playback_devices,
)


def _install_fake_pycaw(monkeypatch, devices, default_speaker=None, raise_on_list=False):
    class FakeAudioUtilities:
        @staticmethod
        def GetSpeakers():
            return default_speaker

        @staticmethod
        def GetAllDevices():
            if raise_on_list:
                raise RuntimeError("Core Audio error")
            return devices

    pycaw_pkg = types.ModuleType("pycaw")
    pycaw_mod = types.ModuleType("pycaw.pycaw")
    pycaw_mod.AudioUtilities = FakeAudioUtilities

    monkeypatch.setitem(sys.modules, "pycaw", pycaw_pkg)
    monkeypatch.setitem(sys.modules, "pycaw.pycaw", pycaw_mod)


def test_list_playback_devices_detects_default_and_bluetooth(monkeypatch) -> None:
    active = SimpleNamespace(name="Active")
    unplugged = SimpleNamespace(name="Unplugged")
    render = SimpleNamespace(name="eRender")
    capture = SimpleNamespace(name="eCapture")

    raw_devices = [
        SimpleNamespace(
            id="{id-soundbar}",
            FriendlyName="Nu Republic Soundbar 20",
            state=active,
            data_flow=render,
        ),
        SimpleNamespace(
            id="{id-speakers}",
            FriendlyName="Realtek Speakers",
            state=active,
            data_flow=render,
        ),
        SimpleNamespace(
            id="{id-mic}",
            FriendlyName="USB Microphone",
            state=active,
            data_flow=capture,
        ),
        SimpleNamespace(
            id="{id-old}",
            FriendlyName="Disconnected Headset",
            state=unplugged,
            data_flow=render,
        ),
    ]
    default_speaker = SimpleNamespace(id="{id-soundbar}", FriendlyName="Nu Republic Soundbar 20")
    _install_fake_pycaw(monkeypatch, raw_devices, default_speaker=default_speaker)

    devices = list_playback_devices()
    assert len(devices) == 2

    soundbar = devices[0]
    assert soundbar.id == "{id-soundbar}"
    assert soundbar.name == "Nu Republic Soundbar 20"
    assert soundbar.is_default is True
    assert soundbar.is_bluetooth is True
    assert soundbar.connected is True

    speakers = devices[1]
    assert speakers.is_default is False
    assert speakers.is_bluetooth is False

    default = get_default_playback_device()
    assert default is not None
    assert default.id == "{id-soundbar}"


def test_list_playback_devices_handles_pycaw_failure(monkeypatch) -> None:
    _install_fake_pycaw(monkeypatch, [], raise_on_list=True)
    assert list_playback_devices() == []
    assert get_default_playback_device() is None


def test_list_playback_devices_handles_missing_pycaw(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "pycaw", None)
    monkeypatch.setitem(sys.modules, "pycaw.pycaw", None)
    assert list_playback_devices() == []


def test_is_device_connected_by_id_and_name() -> None:
    devices = [
        AudioDevice(
            id="{id-1}",
            name="Nu Republic Soundbar 20",
            is_default=True,
            is_bluetooth=True,
            connected=True,
        ),
        AudioDevice(
            id="{id-2}",
            name="Old Earbuds",
            is_default=False,
            is_bluetooth=True,
            connected=False,
        ),
    ]
    assert is_device_connected("{id-1}", devices=devices) is True
    assert is_device_connected("nu republic soundbar 20", devices=devices) is True
    assert is_device_connected("{id-2}", devices=devices) is False
    assert is_device_connected("Missing Device", devices=devices) is False
    assert is_device_connected("", devices=devices) is False
