"""Stage 5 unit tests for soundtune.presets (importer, library, PresetsTab)."""

from pathlib import Path

import pytest

from soundtune.presets.importer import (
    import_preset_file,
    parse_apo_graphiceq,
    parse_apo_parametric,
    parse_csv_preset,
)
from soundtune.presets.library import PresetLibrary


def test_parse_autoeq_graphiceq_txt(tmp_path: Path) -> None:
    sample = tmp_path / "NuR_GraphicEQ.txt"
    sample.write_text(
        "GraphicEQ: 20 -3.0; 100 2.0; 1000 0.0; 4000 3.5; 16000 1.0\n",
        encoding="utf-8",
    )
    parsed = import_preset_file(sample)
    assert len(parsed.curve_31) == 31
    assert parsed.curve_31[100.0] == pytest.approx(2.0, abs=0.1)
    assert parsed.curve_31[4000.0] == pytest.approx(3.5, abs=0.1)


def test_parse_autoeq_parametric_txt(tmp_path: Path) -> None:
    sample = tmp_path / "NuR_ParametricEQ.txt"
    sample.write_text(
        "Preamp: -4.2 dB\n"
        "Filter 1: ON LSC Fc 105 Hz Gain 4.0 dB Q 0.70\n"
        "Filter 2: ON PK Fc 2500 Hz Gain 3.0 dB Q 1.40\n",
        encoding="utf-8",
    )
    parsed = import_preset_file(sample)
    assert parsed.preamp_db == pytest.approx(-4.2)
    assert parsed.curve_31[63.0] > 2.5
    assert parsed.curve_31[2500.0] > 2.0


def test_parse_autoeq_full_and_minimal_csv(tmp_path: Path) -> None:
    full_csv = tmp_path / "autoeq_full.csv"
    full_csv.write_text(
        "frequency,raw,smoothed,error,error_smoothed,equalization,target\n"
        "20.0,1.0,1.0,0.0,0.0,-2.5,0.0\n"
        "1000.0,2.0,2.0,0.0,0.0,1.5,0.0\n"
        "16000.0,0.0,0.0,0.0,0.0,3.0,0.0\n",
        encoding="utf-8",
    )
    parsed_full = import_preset_file(full_csv)
    assert parsed_full.curve_31[1000.0] == pytest.approx(1.5, abs=0.1)

    min_csv = tmp_path / "minimal.csv"
    min_csv.write_text("frequency,raw\n20,4.0\n1000,0.0\n20000,-2.0\n", encoding="utf-8")
    parsed_min = parse_csv_preset(min_csv.read_text(encoding="utf-8"))
    assert parsed_min.curve_31[1000.0] == pytest.approx(0.0, abs=0.1)


def test_library_requires_rights_confirmation_and_stays_separate(tmp_path: Path) -> None:
    lib = PresetLibrary(path=tmp_path / "presets_library.json")
    with pytest.raises(ValueError, match="confirm rights"):
        lib.add_preset(
            name="Unauthorized",
            source="Web",
            license_note="Unknown",
            rights_confirmed=False,
            target_device="NuR_Soundbar20",
            content_type="music",
            format_name="GraphicEQ",
            curve_31={1000.0: 1.0},
        )

    entry = lib.add_preset(
        name="Harman Target",
        source="AutoEq",
        license_note="MIT",
        rights_confirmed=True,
        target_device="NuR_Soundbar20",
        content_type="music",
        format_name="Equalizer APO GraphicEQ (.txt)",
        curve_31={100.0: 2.0, 1000.0: 0.0},
    )
    assert len(lib.list_presets()) == 1
    assert lib.get_enabled_for_content("music")[0].name == "Harman Target"
    assert lib.set_enabled(entry.id, False) is True
    assert lib.get_enabled_for_content("music") == []
    assert lib.remove_preset(entry.id) is True
    assert lib.list_presets() == []


def test_presets_tab_preview_does_not_change_manual_settings(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from soundtune.ui.tab_presets import PresetsTab

    app = QApplication.instance() or QApplication([])
    lib = PresetLibrary(path=tmp_path / "presets_library.json")
    lib.add_preset(
        name="Dialogue Boost",
        source="AutoEq",
        license_note="MIT",
        rights_confirmed=True,
        target_device="NuR_Soundbar20",
        content_type="speech",
        format_name="GraphicEQ",
        curve_31={1000.0: 3.0, 2500.0: 4.0},
    )

    tab = PresetsTab(get_device_name=lambda: "NuR_Soundbar20", library=lib)
    tab._on_preview_clicked()
    assert "Dialogue Boost" in tab._status_label.text()
    assert "Manual settings unchanged" in tab._status_label.text()
    app.processEvents()
