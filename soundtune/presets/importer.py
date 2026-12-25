"""Stage 5: Equalizer APO (.txt) and AutoEQ (.csv) preset importers."""

from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass
from pathlib import Path

from soundtune.audio.eq_bands import STANDARD_31_FREQS, clamp_gain, interpolate_bands


@dataclass(frozen=True)
class ImportedPresetData:
    curve_31: dict[float, float]
    format_name: str
    preamp_db: float = 0.0


def _resample_to_31(points: list[tuple[float, float]]) -> dict[float, float]:
    if not points:
        raise ValueError("Preset file contains no frequency/gain points.")
    points_sorted = sorted(points, key=lambda pair: pair[0])
    freqs = [p[0] for p in points_sorted]
    gains = [p[1] for p in points_sorted]
    raw = interpolate_bands(freqs, gains, STANDARD_31_FREQS)
    return {float(f): clamp_gain(g) for f, g in raw.items()}


def parse_apo_graphiceq(text: str) -> ImportedPresetData:
    """Parse Equalizer APO ``GraphicEQ: f1 g1; f2 g2; ...`` text."""
    match = re.search(r"GraphicEQ\s*:\s*(.+)", text, flags=re.IGNORECASE)
    if not match:
        raise ValueError("No GraphicEQ directive found.")

    raw_pairs = match.group(1).strip()
    points: list[tuple[float, float]] = []
    for chunk in raw_pairs.split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = chunk.split()
        if len(parts) < 2:
            continue
        try:
            freq = float(parts[0])
            gain = float(parts[1])
        except ValueError:
            continue
        if freq > 0:
            points.append((freq, gain))

    return ImportedPresetData(
        curve_31=_resample_to_31(points),
        format_name="Equalizer APO GraphicEQ (.txt)",
    )


def _eval_biquad_mag_db(
    filter_type: str,
    fc: float,
    gain_db: float,
    q: float,
    eval_freq: float,
    fs: float = 48000.0,
) -> float:
    if abs(gain_db) < 1e-4 or fc <= 0 or eval_freq <= 0:
        return 0.0
    a = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * fc / fs
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)
    alpha = sin_w0 / (2.0 * max(q, 0.1))
    ftype = filter_type.upper()

    if ftype == "LSC":
        s = 2.0 * math.sqrt(a) * alpha
        b0 = a * ((a + 1.0) - (a - 1.0) * cos_w0 + s)
        b1 = 2.0 * a * ((a - 1.0) - (a + 1.0) * cos_w0)
        b2 = a * ((a + 1.0) - (a - 1.0) * cos_w0 - s)
        a0 = (a + 1.0) + (a - 1.0) * cos_w0 + s
        a1 = -2.0 * ((a - 1.0) + (a + 1.0) * cos_w0)
        a2 = (a + 1.0) + (a - 1.0) * cos_w0 - s
    elif ftype == "HSC":
        s = 2.0 * math.sqrt(a) * alpha
        b0 = a * ((a + 1.0) + (a - 1.0) * cos_w0 + s)
        b1 = -2.0 * a * ((a - 1.0) + (a + 1.0) * cos_w0)
        b2 = a * ((a + 1.0) + (a - 1.0) * cos_w0 - s)
        a0 = (a + 1.0) - (a - 1.0) * cos_w0 + s
        a1 = 2.0 * ((a - 1.0) - (a + 1.0) * cos_w0)
        a2 = (a + 1.0) - (a - 1.0) * cos_w0 - s
    else:  # PK
        b0 = 1.0 + alpha * a
        b1 = -2.0 * cos_w0
        b2 = 1.0 - alpha * a
        a0 = 1.0 + alpha / a
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha / a

    w = 2.0 * math.pi * eval_freq / fs
    z1_r, z1_i = math.cos(-w), math.sin(-w)
    z2_r, z2_i = math.cos(-2.0 * w), math.sin(-2.0 * w)

    num_r = b0 + b1 * z1_r + b2 * z2_r
    num_i = b1 * z1_i + b2 * z2_i
    den_r = a0 + a1 * z1_r + a2 * z2_r
    den_i = a1 * z1_i + a2 * z2_i

    num_mag2 = num_r * num_r + num_i * num_i
    den_mag2 = max(1e-18, den_r * den_r + den_i * den_i)
    return 10.0 * math.log10(max(1e-18, num_mag2 / den_mag2))


def parse_apo_parametric(text: str) -> ImportedPresetData:
    """Parse Equalizer APO ``Preamp:`` + ``Filter N: ON PK/LSC/HSC ...`` text."""
    preamp_db = 0.0
    preamp_match = re.search(r"Preamp\s*:\s*([+-]?\d+(?:\.\d+)?)\s*dB", text, re.IGNORECASE)
    if preamp_match:
        preamp_db = float(preamp_match.group(1))

    filter_re = re.compile(
        r"Filter\s+\d+\s*:\s*ON\s+(PK|LSC|HSC)\s+Fc\s+(\d+(?:\.\d+)?)\s*Hz\s+"
        r"Gain\s+([+-]?\d+(?:\.\d+)?)\s*dB(?:\s+Q\s+(\d+(?:\.\d+)?))?",
        re.IGNORECASE,
    )
    filters: list[tuple[str, float, float, float]] = []
    for m in filter_re.finditer(text):
        ftype = m.group(1).upper()
        fc = float(m.group(2))
        gain = float(m.group(3))
        q = float(m.group(4)) if m.group(4) else 0.71
        filters.append((ftype, fc, gain, q))

    if not filters:
        raise ValueError("No active Equalizer APO Filter lines found.")

    curve: dict[float, float] = {}
    for f in STANDARD_31_FREQS:
        total_db = sum(_eval_biquad_mag_db(ft, fc, g, q, float(f)) for ft, fc, g, q in filters)
        curve[float(f)] = clamp_gain(total_db)

    return ImportedPresetData(
        curve_31=curve,
        format_name="Equalizer APO Parametric (.txt)",
        preamp_db=preamp_db,
    )


def parse_csv_preset(text: str) -> ImportedPresetData:
    """Parse AutoEQ full result CSV, ``frequency,raw``, or ``freq,gain`` CSV."""
    reader = csv.reader(io.StringIO(text.strip()))
    rows = [row for row in reader if row and any(cell.strip() for cell in row)]
    if not rows:
        raise ValueError("CSV file is empty.")

    header = [c.strip().lower() for c in rows[0]]
    has_header = False
    try:
        float(header[0])
    except ValueError:
        has_header = True

    freq_idx = 0
    gain_idx = 1
    if has_header:
        if "frequency" in header:
            freq_idx = header.index("frequency")
        elif "freq" in header:
            freq_idx = header.index("freq")

        for preferred in ("equalization", "gain", "target", "raw"):
            if preferred in header:
                gain_idx = header.index(preferred)
                break
        data_rows = rows[1:]
    else:
        data_rows = rows

    points: list[tuple[float, float]] = []
    for row in data_rows:
        if len(row) <= max(freq_idx, gain_idx):
            continue
        try:
            freq = float(row[freq_idx].strip())
            gain = float(row[gain_idx].strip())
        except ValueError:
            continue
        if freq > 0:
            points.append((freq, gain))

    return ImportedPresetData(
        curve_31=_resample_to_31(points),
        format_name="AutoEQ / CSV (.csv)",
    )


def import_preset_file(path: Path | str) -> ImportedPresetData:
    """Load and parse an Equalizer APO ``.txt`` or AutoEQ ``.csv`` preset file."""
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8", errors="replace")
    suffix = file_path.suffix.lower()

    if suffix == ".csv":
        return parse_csv_preset(text)
    if "graphiceq" in text.lower():
        return parse_apo_graphiceq(text)
    if "filter " in text.lower():
        return parse_apo_parametric(text)
    # Fallback: try CSV
    return parse_csv_preset(text)
