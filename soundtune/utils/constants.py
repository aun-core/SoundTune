"""Shared constants and configuration limits for SoundTune."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

APP_NAME: str = "SoundTune"
APP_VERSION: str = "0.1.0"

_appdata_env = os.environ.get("APPDATA")
APP_DATA_DIR: Path = (
    Path(_appdata_env) / APP_NAME
    if _appdata_env
    else Path.home() / "AppData" / "Roaming" / APP_NAME
)

SETTINGS_FILE: Path = APP_DATA_DIR / "settings.json"
LOG_FILE: Path = APP_DATA_DIR / "soundtune.log"

APO_DOWNLOAD_URL: str = "https://sourceforge.net/projects/equalizerapo/"
VIRTUAL_CABLE_DOWNLOAD_URL: str = "https://vb-audio.com/Cable/"

# EQ band definitions matching Equalizer APO filter layout
EQ_BANDS: list[dict[str, Any]] = [
    {
        "id": "bass",
        "label": "Bass",
        "min_hz": 60,
        "max_hz": 250,
        "center_hz": 120,
        "filter_type": "LS",
        "min_db": -6.0,
        "max_db": 6.0,
    },
    {
        "id": "mid",
        "label": "Mid",
        "min_hz": 250,
        "max_hz": 2000,
        "center_hz": 1000,
        "filter_type": "PK",
        "min_db": -6.0,
        "max_db": 6.0,
    },
    {
        "id": "treble",
        "label": "Treble",
        "min_hz": 2000,
        "max_hz": 12000,
        "center_hz": 6000,
        "filter_type": "HS",
        "min_db": -6.0,
        "max_db": 6.0,
    },
    {
        "id": "dialogue",
        "label": "Dialogue",
        "min_hz": 1000,
        "max_hz": 4000,
        "center_hz": 2500,
        "filter_type": "PK",
        "min_db": -6.0,
        "max_db": 6.0,
    },
]

BASS_MIN_DB: float = -6.0
BASS_MAX_DB: float = 6.0
MID_MIN_DB: float = -6.0
MID_MAX_DB: float = 6.0
TREBLE_MIN_DB: float = -6.0
TREBLE_MAX_DB: float = 6.0
DIALOGUE_MIN_DB: float = -6.0
DIALOGUE_MAX_DB: float = 6.0

# Range allows Night preset (-2.0 dB makeup) as well as positive loudness boost
LOUDNESS_MIN_DB: float = -3.0
LOUDNESS_MAX_DB: float = 9.0

DEFAULT_PROFILE: str = "Flat"
PROFILE_ORDER: list[str] = ["Flat", "Movie", "Music", "Night", "Voice"]
DEFAULT_APP_PROFILE_RULES: str = (
    "spotify.exe=Music; vlc.exe=Movie; netflix.exe=Movie; "
    "chrome.exe=Movie; msedge.exe=Movie; firefox.exe=Movie"
)

LIMITER_MODES: list[str] = ["Off", "Light", "Moderate", "Strong"]
