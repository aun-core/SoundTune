from __future__ import annotations

import pytest

from soundtune.ui.eq_curve import EQCurveWidget


@pytest.mark.parametrize(
    ("band_freq", "known_gain"),
    [(63.0, 4.0), (125.0, -3.5), (250.0, 7.25)],
)
def test_eq_chart_returns_exact_band_value(
    monkeypatch,
    band_freq: float,
    known_gain: float,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    chart = EQCurveWidget()
    chart.set_band_gains(
        {
            31.0: 0.0,
            band_freq: known_gain,
            500.0: 0.0,
            1000.0: 0.0,
        }
    )

    assert chart.response_at(band_freq) == known_gain
