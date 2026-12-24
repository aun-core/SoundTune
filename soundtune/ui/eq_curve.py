"""Live EQ frequency response curve widget rendered with QPainter."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QWidget

# Filter center/corner frequencies matching SoundTune's EQ engine (48 kHz ref).
SAMPLE_RATE = 48000.0
BASS_FREQ = 120.0
MID_FREQ = 1000.0
DIALOGUE_FREQ = 2500.0
TREBLE_FREQ = 6000.0

BASS_Q = 0.707
MID_Q = 0.9
DIALOGUE_Q = 1.2
TREBLE_Q = 0.707

FREQ_MIN = 20.0
FREQ_MAX = 20000.0
DB_MIN = -9.0
DB_MAX = 9.0

FREQ_LABELS = [
    (60.0, "60 Hz"),
    (250.0, "250 Hz"),
    (1000.0, "1 kHz"),
    (4000.0, "4 kHz"),
    (12000.0, "12 kHz"),
]
DB_GRID_LINES = [-9, -6, -3, 0, 3, 6, 9]


def _biquad_mag_db(
    b0: float,
    b1: float,
    b2: float,
    a0: float,
    a1: float,
    a2: float,
    freq: float,
    sample_rate: float = SAMPLE_RATE,
) -> float:
    """Compute magnitude response in dB of a normalized biquad filter at `freq`."""
    w = 2.0 * math.pi * freq / sample_rate
    cos_w = math.cos(w)
    cos_2w = math.cos(2.0 * w)
    sin_w = math.sin(w)
    sin_2w = math.sin(2.0 * w)

    num_re = b0 + b1 * cos_w + b2 * cos_2w
    num_im = -(b1 * sin_w + b2 * sin_2w)
    den_re = a0 + a1 * cos_w + a2 * cos_2w
    den_im = -(a1 * sin_w + a2 * sin_2w)

    num_sq = num_re * num_re + num_im * num_im
    den_sq = den_re * den_re + den_im * den_im
    if den_sq <= 1e-18 or num_sq <= 1e-18:
        return 0.0
    return 10.0 * math.log10(num_sq / den_sq)


def _low_shelf_coeffs(
    freq: float, gain_db: float, q: float = 0.707, sample_rate: float = SAMPLE_RATE
) -> tuple[float, float, float, float, float, float]:
    """RBJ low-shelf biquad filter coefficients."""
    a = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * freq / sample_rate
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * q)
    two_sqrt_a_alpha = 2.0 * math.sqrt(a) * alpha

    b0 = a * ((a + 1.0) - (a - 1.0) * cos_w0 + two_sqrt_a_alpha)
    b1 = 2.0 * a * ((a - 1.0) - (a + 1.0) * cos_w0)
    b2 = a * ((a + 1.0) - (a - 1.0) * cos_w0 - two_sqrt_a_alpha)
    a0 = (a + 1.0) + (a - 1.0) * cos_w0 + two_sqrt_a_alpha
    a1 = -2.0 * ((a - 1.0) + (a + 1.0) * cos_w0)
    a2 = (a + 1.0) + (a - 1.0) * cos_w0 - two_sqrt_a_alpha
    return b0, b1, b2, a0, a1, a2


def _high_shelf_coeffs(
    freq: float, gain_db: float, q: float = 0.707, sample_rate: float = SAMPLE_RATE
) -> tuple[float, float, float, float, float, float]:
    """RBJ high-shelf biquad filter coefficients."""
    a = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * freq / sample_rate
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * q)
    two_sqrt_a_alpha = 2.0 * math.sqrt(a) * alpha

    b0 = a * ((a + 1.0) + (a - 1.0) * cos_w0 + two_sqrt_a_alpha)
    b1 = -2.0 * a * ((a - 1.0) + (a + 1.0) * cos_w0)
    b2 = a * ((a + 1.0) + (a - 1.0) * cos_w0 - two_sqrt_a_alpha)
    a0 = (a + 1.0) - (a - 1.0) * cos_w0 + two_sqrt_a_alpha
    a1 = 2.0 * ((a - 1.0) - (a + 1.0) * cos_w0)
    a2 = (a + 1.0) - (a - 1.0) * cos_w0 - two_sqrt_a_alpha
    return b0, b1, b2, a0, a1, a2


def _peaking_coeffs(
    freq: float, gain_db: float, q: float = 1.0, sample_rate: float = SAMPLE_RATE
) -> tuple[float, float, float, float, float, float]:
    """RBJ peaking EQ biquad filter coefficients."""
    a = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * freq / sample_rate
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * q)

    b0 = 1.0 + alpha * a
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * a
    a0 = 1.0 + alpha / a
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / a
    return b0, b1, b2, a0, a1, a2


class EQCurveWidget(QWidget):
    """Smooth live EQ frequency response curve from 20 Hz to 20 kHz."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._bass_db = 0.0
        self._mid_db = 0.0
        self._treble_db = 0.0
        self._dialogue_db = 0.0
        self._band_gains: dict[float, float] = {}
        self._enabled = True
        self._dark_theme = True

        self.setMinimumHeight(180)
        self.setMaximumHeight(240)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        rect = self.rect()
        left_pad = 40.0
        right_pad = 18.0
        plot_w = max(10.0, rect.width() - left_pad - right_pad)
        x = min(max(float(event.position().x()), left_pad),
                left_pad + plot_w)
        ratio = (x - left_pad) / plot_w
        freq = 10.0 ** (
            math.log10(FREQ_MIN)
            + ratio * (math.log10(FREQ_MAX) - math.log10(FREQ_MIN))
        )
        db = self.response_at(freq)
        sign = "+" if db > 0 else ""
        self.setToolTip(f"{freq:.0f} Hz: {sign}{db:.1f} dB")
        super().mouseMoveEvent(event)

    def set_gains(
        self,
        bass_db: float,
        mid_db: float,
        treble_db: float,
        dialogue_db: float = 0.0,
    ) -> None:
        """Update EQ band gains and repaint immediately."""
        self._bass_db = float(bass_db)
        self._mid_db = float(mid_db)
        self._treble_db = float(treble_db)
        self._dialogue_db = float(dialogue_db)
        self.update()

    def set_band_gains(self, gains: dict[float, float]) -> None:
        """Replace legacy anchors with the selected 10/31-band curve."""
        self._band_gains = {
            float(freq): float(gain)
            for freq, gain in gains.items()
        }
        self.update()

    def set_enabled_state(self, enabled: bool) -> None:
        """Show dimmed flat/bypass styling when processing is paused."""
        self._enabled = bool(enabled)
        self.update()

    def set_dark_theme(self, dark: bool) -> None:
        """Switch graph colors between dark and light themes."""
        self._dark_theme = bool(dark)
        self.update()

    def response_at(self, freq: float) -> float:
        """Return the exact graphic-EQ value at a frequency."""
        total = 0.0
        if self._band_gains:
            points = sorted(
                (float(band_freq), float(gain))
                for band_freq, gain in self._band_gains.items()
            )
            if freq <= points[0][0]:
                return max(DB_MIN, min(DB_MAX, points[0][1]))
            if freq >= points[-1][0]:
                return max(DB_MIN, min(DB_MAX, points[-1][1]))

            for (left_freq, left_gain), (right_freq, right_gain) in zip(points, points[1:]):
                if left_freq <= freq <= right_freq:
                    if right_freq == left_freq:
                        gain = left_gain
                    else:
                        fraction = (
                            math.log10(freq) - math.log10(left_freq)
                        ) / (
                            math.log10(right_freq) - math.log10(left_freq)
                        )
                        gain = left_gain + (right_gain - left_gain) * fraction
                    return max(DB_MIN, min(DB_MAX, gain))
            return 0.0
        if abs(self._bass_db) > 1e-4:
            coeffs = _low_shelf_coeffs(BASS_FREQ, self._bass_db, BASS_Q)
            total += _biquad_mag_db(*coeffs, freq)
        if abs(self._mid_db) > 1e-4:
            coeffs = _peaking_coeffs(MID_FREQ, self._mid_db, MID_Q)
            total += _biquad_mag_db(*coeffs, freq)
        if abs(self._dialogue_db) > 1e-4:
            coeffs = _peaking_coeffs(DIALOGUE_FREQ, self._dialogue_db, DIALOGUE_Q)
            total += _biquad_mag_db(*coeffs, freq)
        if abs(self._treble_db) > 1e-4:
            coeffs = _high_shelf_coeffs(TREBLE_FREQ, self._treble_db, TREBLE_Q)
            total += _biquad_mag_db(*coeffs, freq)
        return max(DB_MIN, min(DB_MAX, total))

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = self.rect()
        bg_color = QColor("#151922") if self._dark_theme else QColor("#f4f6fa")
        border_color = QColor("#2a3242") if self._dark_theme else QColor("#d5dce6")
        grid_color = QColor("#252d3d") if self._dark_theme else QColor("#e1e6ee")
        zero_color = QColor("#3d4a63") if self._dark_theme else QColor("#b8c2d1")
        label_color = QColor("#8f9cb3") if self._dark_theme else QColor("#5d6a7e")

        if self._enabled:
            accent = QColor("#4da3ff") if self._dark_theme else QColor("#1e73e8")
            fill_top = QColor(77, 163, 255, 110) if self._dark_theme else QColor(30, 115, 232, 70)
            fill_bottom = QColor(77, 163, 255, 8) if self._dark_theme else QColor(30, 115, 232, 6)
        else:
            accent = QColor("#5a657a") if self._dark_theme else QColor("#98a4b5")
            fill_top = QColor(120, 130, 150, 45)
            fill_bottom = QColor(120, 130, 150, 5)

        # Card background
        painter.setPen(QPen(border_color, 1))
        painter.setBrush(bg_color)
        painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 14, 14)

        left_pad = 40.0
        right_pad = 18.0
        top_pad = 16.0
        bottom_pad = 28.0
        plot_w = max(10.0, rect.width() - left_pad - right_pad)
        plot_h = max(10.0, rect.height() - top_pad - bottom_pad)

        log_min = math.log10(FREQ_MIN)
        log_max = math.log10(FREQ_MAX)

        def freq_to_x(freq: float) -> float:
            ratio = (math.log10(freq) - log_min) / (log_max - log_min)
            return left_pad + ratio * plot_w

        def db_to_y(db: float) -> float:
            ratio = (db - DB_MIN) / (DB_MAX - DB_MIN)
            return top_pad + (1.0 - ratio) * plot_h

        # Subtle font for labels
        font = QFont(self.font())
        font.setPointSize(9)
        painter.setFont(font)

        # Horizontal dB gridlines
        for db in DB_GRID_LINES:
            y = db_to_y(float(db))
            pen_color = zero_color if db == 0 else grid_color
            pen_style = Qt.PenStyle.SolidLine if db == 0 else Qt.PenStyle.DashLine
            painter.setPen(QPen(pen_color, 1, pen_style))
            painter.drawLine(QPointF(left_pad, y), QPointF(left_pad + plot_w, y))

            if db in (-9, -6, -3, 0, 3, 6, 9):
                painter.setPen(label_color)
                txt = f"+{db}" if db > 0 else str(db)
                painter.drawText(
                    4,
                    int(y - 7),
                    int(left_pad - 10),
                    14,
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    txt,
                )

        # Vertical frequency gridlines & labels
        for freq, label in FREQ_LABELS:
            x = freq_to_x(freq)
            painter.setPen(QPen(grid_color, 1, Qt.PenStyle.DotLine))
            painter.drawLine(QPointF(x, top_pad), QPointF(x, top_pad + plot_h))

            painter.setPen(label_color)
            painter.drawText(
                int(x - 28),
                int(top_pad + plot_h + 6),
                56,
                16,
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

        # Build smooth curve path
        steps = max(120, int(plot_w / 2))
        points: list[QPointF] = []
        for i in range(steps + 1):
            t = i / steps
            freq = 10.0 ** (log_min + t * (log_max - log_min))
            db = self.response_at(freq) if self._enabled else 0.0
            points.append(QPointF(freq_to_x(freq), db_to_y(db)))

        curve_path = QPainterPath(points[0])
        for pt in points[1:]:
            curve_path.lineTo(pt)

        # Filled gradient under curve down to 0 dB line
        zero_y = db_to_y(0.0)
        fill_path = QPainterPath(curve_path)
        fill_path.lineTo(QPointF(points[-1].x(), zero_y))
        fill_path.lineTo(QPointF(points[0].x(), zero_y))
        fill_path.closeSubpath()

        gradient = QLinearGradient(0, top_pad, 0, top_pad + plot_h)
        gradient.setColorAt(0.0, fill_top)
        gradient.setColorAt(0.5, fill_bottom)
        gradient.setColorAt(1.0, fill_top)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawPath(fill_path)

        # Glow / stroke
        painter.setBrush(Qt.BrushStyle.NoBrush)
        glow_color = QColor(accent)
        glow_color.setAlpha(65 if self._enabled else 25)
        painter.setPen(QPen(glow_color, 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(curve_path)

        painter.setPen(QPen(accent, 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(curve_path)

        # Band anchor dots when enabled
        if self._enabled:
            if self._band_gains:
                anchors = [
                    (freq, gain)
                    for freq, gain in self._band_gains.items()
                    if freq >= FREQ_MIN and freq <= FREQ_MAX
                ]
            else:
                anchors = [
                    (BASS_FREQ, self.response_at(BASS_FREQ)),
                    (MID_FREQ, self.response_at(MID_FREQ)),
                    (DIALOGUE_FREQ, self.response_at(DIALOGUE_FREQ)),
                    (TREBLE_FREQ, self.response_at(TREBLE_FREQ)),
                ]
            painter.setBrush(accent)
            painter.setPen(QPen(bg_color, 2))
            for freq, db in anchors:
                painter.drawEllipse(QPointF(freq_to_x(freq), db_to_y(db)), 4.5, 4.5)

        painter.end()
