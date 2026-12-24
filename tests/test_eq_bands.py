from __future__ import annotations

import pytest

from soundtune.audio.eq_bands import (
    BAND_10_FREQS,
    EQ_MAX_DB,
    EQ_MIN_DB,
    STANDARD_31_FREQS,
    derive_profile_bands,
    normalize_band_gains,
)


def test_profile_bands_create_complete_10_and_31_curves() -> None:
    curves = derive_profile_bands(
        bass_db=2.0,
        mid_db=0.0,
        treble_db=1.0,
        dialogue_db=3.0,
    )

    assert set(curves["10"]) == set(BAND_10_FREQS)
    assert set(curves["31"]) == set(STANDARD_31_FREQS)
    assert curves["10"][125] == 2.0
    assert curves["10"][4000] == pytest.approx(2.7)
    assert all(EQ_MIN_DB <= gain <= EQ_MAX_DB for gain in curves["31"].values())


def test_normalize_band_gains_accepts_json_string_keys_and_clamps() -> None:
    bands = normalize_band_gains(
        {"31": -99.0, "1000": 4.25},
        (31, 1000),
    )

    assert bands[31] == EQ_MIN_DB
    assert bands[1000] == 4.2
