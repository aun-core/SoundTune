"""Audio backend package for SoundTune."""

from soundtune.audio.apo_config import (
    APOConfigManager,
    get_apo_config_path,
    is_apo_installed,
)
from soundtune.audio.devices import (
    AudioDevice,
    get_default_playback_device,
    is_device_connected,
    list_playback_devices,
)
from soundtune.audio.limiter import (
    LimiterSettings,
    apply_limiter_curve,
    calculate_safe_preamp,
    format_apo_limiter_directives,
    limiter_preset_from_mode,
)

__all__ = [
    "APOConfigManager",
    "AudioDevice",
    "LimiterSettings",
    "apply_limiter_curve",
    "calculate_safe_preamp",
    "format_apo_limiter_directives",
    "get_apo_config_path",
    "get_default_playback_device",
    "is_apo_installed",
    "is_device_connected",
    "limiter_preset_from_mode",
    "list_playback_devices",
]
