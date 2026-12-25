"""Windows playback device enumeration using Core Audio (pycaw) with fallback."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any


def _get_logger() -> logging.Logger:
    try:
        from soundtune.utils.logger import get_logger

        return get_logger("soundtune.audio.devices")
    except Exception:
        return logging.getLogger("soundtune.audio.devices")


_BLUETOOTH_KEYWORDS = (
    "bluetooth",
    "soundbar",
    "nu republic",
    "headset",
    "airpods",
    "buds",
    "earbuds",
    "wireless",
    "hands-free",
    "bose",
    "jbl",
    "sony wh",
    "sony wf",
    "beats",
)


@dataclass(slots=True)
class AudioDevice:
    """Represents a Windows audio playback endpoint."""

    id: str
    name: str
    is_default: bool = False
    is_bluetooth: bool = False
    connected: bool = True


def _is_bluetooth_device_name(name: str) -> bool:
    lowered = name.lower()
    return any(keyword in lowered for keyword in _BLUETOOTH_KEYWORDS)


def _get_default_device_id(audio_utilities: Any) -> str | None:
    try:
        speakers = audio_utilities.GetSpeakers()
        if speakers is not None:
            dev_id = getattr(speakers, "id", None)
            if dev_id:
                return str(dev_id)
    except Exception:
        pass
    return None


def _is_active_render_device(raw_device: Any) -> bool:
    """Return True if a pycaw device represents an active playback endpoint."""
    state = getattr(raw_device, "state", None)
    if state is not None:
        state_name = getattr(state, "name", None)
        if isinstance(state_name, str) and state_name.lower() != "active":
            return False
        if isinstance(state, int) and state != 1:
            return False

    # If the object exposes a data flow indicator, keep only render (output) devices.
    data_flow = getattr(raw_device, "data_flow", None)
    if data_flow is not None:
        flow_name = getattr(data_flow, "name", None)
        if isinstance(flow_name, str) and flow_name.lower() not in ("erender", "render", "output"):
            return False

    return True


def list_playback_devices() -> list[AudioDevice]:
    """List active Windows playback devices without modifying system volume.

    Gracefully returns an empty list if ``pycaw`` / ``comtypes`` are missing or
    if Core Audio enumeration fails.
    """
    logger = _get_logger()
    try:
        from pycaw.pycaw import AudioUtilities  # type: ignore[import-untyped]
    except Exception as exc:
        logger.warning("pycaw is not available for audio device listing: %s", exc)
        return []

    com_initialized = False
    comtypes_mod: Any = None
    try:
        import comtypes  # type: ignore[import-untyped]

        comtypes_mod = comtypes
        comtypes.CoInitialize()
        com_initialized = True
    except Exception:
        # COM may already be initialized in a different apartment mode, or comtypes
        # may be absent during mocked unit tests.
        com_initialized = False

    try:
        default_id = _get_default_device_id(AudioUtilities)
        raw_devices: list[Any] = []
        try:
            from pycaw.pycaw import DEVICE_STATE, EDataFlow  # type: ignore[import-untyped]

            enumerator = AudioUtilities.GetDeviceEnumerator()
            collection = enumerator.EnumAudioEndpoints(
                EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value
            )
            raw_devices = [
                AudioUtilities.CreateDevice(collection.Item(i))
                for i in range(collection.GetCount())
            ]
        except Exception:
            raw_devices = AudioUtilities.GetAllDevices() or []

        devices: list[AudioDevice] = []
        seen_ids: set[str] = set()

        for raw in raw_devices:
            if not _is_active_render_device(raw):
                continue

            name = str(getattr(raw, "FriendlyName", "") or "").strip()
            dev_id = str(getattr(raw, "id", "") or "").strip()
            if not name or not dev_id:
                continue
            if dev_id in seen_ids:
                continue
            seen_ids.add(dev_id)

            devices.append(
                AudioDevice(
                    id=dev_id,
                    name=name,
                    is_default=(default_id is not None and dev_id == default_id),
                    is_bluetooth=_is_bluetooth_device_name(name),
                    connected=True,
                )
            )

        # If GetAllDevices returned nothing, fall back to the default speakers endpoint.
        if not devices and default_id:
            try:
                speakers = AudioUtilities.GetSpeakers()
                friendly = str(getattr(speakers, "FriendlyName", "") or "Default Playback Device").strip()
                devices.append(
                    AudioDevice(
                        id=default_id,
                        name=friendly,
                        is_default=True,
                        is_bluetooth=_is_bluetooth_device_name(friendly),
                        connected=True,
                    )
                )
            except Exception:
                pass

        return devices
    except Exception as exc:
        logger.error("Failed to list Windows playback devices: %s", exc)
        return []
    finally:
        if com_initialized and comtypes_mod is not None:
            try:
                comtypes_mod.CoUninitialize()
            except Exception:
                pass


def get_default_playback_device() -> AudioDevice | None:
    """Return the current default Windows playback device, or None if unavailable."""
    devices = list_playback_devices()
    for device in devices:
        if device.is_default:
            return device
    return devices[0] if devices else None


def get_default_endpoint_volume() -> tuple[float, bool] | None:
    """Read (scalar_0_to_1, is_muted) of the Windows default playback device.

    Read-only; never modifies Windows system volume. Returns None if unavailable.
    """
    try:
        from pycaw.pycaw import AudioUtilities  # type: ignore[import-untyped]
    except Exception:
        return None

    com_initialized = False
    comtypes_mod: Any = None
    try:
        import comtypes  # type: ignore[import-untyped]

        comtypes_mod = comtypes
        comtypes.CoInitialize()
        com_initialized = True
    except Exception:
        com_initialized = False

    try:
        speakers = AudioUtilities.GetSpeakers()
        if speakers is None:
            return None
        endpoint = getattr(speakers, "EndpointVolume", None)
        if endpoint is None:
            return None
        scalar = float(endpoint.GetMasterVolumeLevelScalar())
        muted = bool(endpoint.GetMute())
        return max(0.0, min(1.0, scalar)), muted
    except Exception:
        return None
    finally:
        if com_initialized and comtypes_mod is not None:
            try:
                comtypes_mod.CoUninitialize()
            except Exception:
                pass


def is_device_connected(
    device_name_or_id: str,
    devices: list[AudioDevice] | None = None,
) -> bool:
    """Return True if the named or ID'd playback device is currently connected."""
    target = (device_name_or_id or "").strip()
    if not target:
        return False

    available = list_playback_devices() if devices is None else devices
    target_lower = target.lower()
    for device in available:
        if not device.connected:
            continue
        if device.id == target or device.name.lower() == target_lower:
            return True
    return False
