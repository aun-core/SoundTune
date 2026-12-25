from pathlib import Path


def test_permission_error_is_shown_without_crashing(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.storage.settings import SettingsManager

    monkeypatch.setattr(main_window, "list_playback_devices", lambda: [])
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: None)
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)

    class DeniedAPOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, *_args, **_kwargs):
            raise PermissionError("access denied")

    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(
        settings_manager=SettingsManager(path=tmp_path / "settings.json"),
        apo_manager=DeniedAPOManager(),
    )
    window._apply_timer.stop()
    window._apply_to_apo()

    assert "administrator permission" in window._apo_write_label.text().lower()
    assert not window._apo_write_banner.isHidden()
    assert not window._apo_admin_btn.isHidden()

    window.close()
    app.processEvents()


def test_app_profile_switch_returns_to_previous_profile(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.storage.settings import SettingsManager

    monkeypatch.setattr(main_window, "list_playback_devices", lambda: [])
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: None)
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)
    monkeypatch.setattr(
        main_window.ActiveAudioAppMonitor,
        "start",
        lambda _self: None,
    )

    class APOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, *_args, **_kwargs):
            pass

    settings = SettingsManager(path=tmp_path / "settings.json")
    settings.update(
        {
            "active_profile": "Movie",
            "app_profile_switching": True,
            "app_profile_rules": "spotify.exe=Music",
        }
    )
    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(settings_manager=settings, apo_manager=APOManager())
    window._apply_timer.stop()

    window._on_active_audio_apps({"spotify.exe"})
    assert window._active_profile == "Music"
    window._on_active_audio_apps(set())
    assert window._active_profile == "Movie"

    window._apply_timer.stop()
    window._allow_close = True
    window.close()
    app.processEvents()


def test_four_tabs_navigate_without_changing_manual_settings(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.storage.settings import SettingsManager

    monkeypatch.setattr(main_window, "list_playback_devices", lambda: [])
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: None)
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)

    class APOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, *_args, **_kwargs):
            pass

    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(
        settings_manager=SettingsManager(path=tmp_path / "settings.json"),
        apo_manager=APOManager(),
    )
    window._apply_timer.stop()

    tab_names = [window._tabs.tabText(i) for i in range(window._tabs.count())]
    assert tab_names == ["Manual", "Auto Sound", "Calibration", "Presets"]

    before = window._current_audio_settings()
    for idx in (1, 2, 3, 0):
        window._tabs.setCurrentIndex(idx)
        app.processEvents()
    after = window._current_audio_settings()
    assert after == before

    window._allow_close = True
    window.close()
    app.processEvents()


def test_profiles_and_eq_values_are_remembered_per_device(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.audio.devices import AudioDevice
    from soundtune.storage.settings import SettingsManager

    devices = [
        AudioDevice(id="device-a", name="Speaker A"),
        AudioDevice(id="device-b", name="Speaker B"),
    ]
    monkeypatch.setattr(main_window, "list_playback_devices", lambda: devices)
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: None)
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)
    monkeypatch.setattr(main_window.ActiveAudioAppMonitor, "start", lambda _self: None)

    class APOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, *_args, **_kwargs):
            pass

    settings = SettingsManager(path=tmp_path / "settings.json")
    settings.update(
        {
            "selected_device": "Speaker A",
            "selected_device_id": "device-a",
            "device_profiles": {
                "device-a": {
                    "active_profile": "Music",
                    "profiles": {"Music": {"bass_db": 5.5}},
                },
                "device-b": {
                    "active_profile": "Movie",
                    "profiles": {"Movie": {"bass_db": -4.0}},
                },
            },
        }
    )
    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(settings_manager=settings, apo_manager=APOManager())
    window._apply_timer.stop()

    assert window._active_profile == "Music"
    assert window._bass_row.value() == 5.5
    window._device_combo.setCurrentIndex(window._device_combo.findData("device-b"))
    assert window._active_profile == "Movie"
    assert window._bass_row.value() == -4.0
    window._device_combo.setCurrentIndex(window._device_combo.findData("device-a"))
    assert window._active_profile == "Music"
    assert window._bass_row.value() == 5.5

    window._apply_timer.stop()
    window._allow_close = True
    window.close()
    app.processEvents()


def test_four_tabs_navigate_without_changing_manual_settings(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.storage.settings import SettingsManager

    monkeypatch.setattr(main_window, "list_playback_devices", lambda: [])
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: None)
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)

    class APOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, *_args, **_kwargs):
            pass

    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(
        settings_manager=SettingsManager(path=tmp_path / "settings.json"),
        apo_manager=APOManager(),
    )
    window._apply_timer.stop()

    tab_names = [window._tabs.tabText(i) for i in range(window._tabs.count())]
    assert tab_names == ["Manual", "Auto Sound", "Calibration", "Presets"]

    before = window._current_audio_settings()
    for idx in (1, 2, 3, 0):
        window._tabs.setCurrentIndex(idx)
        app.processEvents()
    after = window._current_audio_settings()
    assert after == before

    window._allow_close = True
    window.close()
    app.processEvents()


def test_direct_engine_keeps_retrying_a_temporarily_missing_output(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.storage.settings import SettingsManager

    monkeypatch.setattr(main_window, "list_playback_devices", lambda: [])
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: None)
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)

    class APOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, *_args, **_kwargs):
            pass

    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(
        settings_manager=SettingsManager(path=tmp_path / "settings.json"),
        apo_manager=APOManager(),
    )
    window._apply_timer.stop()
    window._direct_retry_attempts = 4
    window._on_direct_engine_error(
        "Output device 'Headphones (NuR_Soundbar20)' is not currently available."
    )

    assert window._engine_retry_timer.isActive()
    assert window._engine_retry_timer.interval() == 30000
    assert "retrying" in window._direct_error.lower()

    window._engine_retry_timer.stop()
    window._allow_close = True
    window.close()
    app.processEvents()


def test_four_tabs_navigate_without_changing_manual_settings(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.storage.settings import SettingsManager

    monkeypatch.setattr(main_window, "list_playback_devices", lambda: [])
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: None)
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)

    class APOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, *_args, **_kwargs):
            pass

    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(
        settings_manager=SettingsManager(path=tmp_path / "settings.json"),
        apo_manager=APOManager(),
    )
    window._apply_timer.stop()

    tab_names = [window._tabs.tabText(i) for i in range(window._tabs.count())]
    assert tab_names == ["Manual", "Auto Sound", "Calibration", "Presets"]

    before = window._current_audio_settings()
    for idx in (1, 2, 3, 0):
        window._tabs.setCurrentIndex(idx)
        app.processEvents()
    after = window._current_audio_settings()
    assert after == before

    window._allow_close = True
    window.close()
    app.processEvents()


def test_apo_mode_shows_eq_only_notice(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.storage.settings import SettingsManager

    monkeypatch.setattr(main_window, "list_playback_devices", lambda: [])
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: None)
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)

    class APOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, *_args, **_kwargs):
            pass

    settings = SettingsManager(path=tmp_path / "settings.json")
    settings.set("audio_engine", "apo")
    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(
        settings_manager=settings,
        apo_manager=APOManager(),
    )
    window._apply_timer.stop()

    assert window._active_engine_mode() == "apo"
    assert not window._apo_mode_notice.isHidden()
    assert "EQ only" in window._apo_mode_label.text()

    window._allow_close = True
    window.close()
    app.processEvents()


def test_four_tabs_navigate_without_changing_manual_settings(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.storage.settings import SettingsManager

    monkeypatch.setattr(main_window, "list_playback_devices", lambda: [])
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: None)
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)

    class APOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, *_args, **_kwargs):
            pass

    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(
        settings_manager=SettingsManager(path=tmp_path / "settings.json"),
        apo_manager=APOManager(),
    )
    window._apply_timer.stop()

    tab_names = [window._tabs.tabText(i) for i in range(window._tabs.count())]
    assert tab_names == ["Manual", "Auto Sound", "Calibration", "Presets"]

    before = window._current_audio_settings()
    for idx in (1, 2, 3, 0):
        window._tabs.setCurrentIndex(idx)
        app.processEvents()
    after = window._current_audio_settings()
    assert after == before

    window._allow_close = True
    window.close()
    app.processEvents()


def test_headroom_label_explains_preamp_reduction(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.storage.settings import SettingsManager

    monkeypatch.setattr(main_window, "list_playback_devices", lambda: [])
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: None)
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)

    class APOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, *_args, **_kwargs):
            pass

    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(
        settings_manager=SettingsManager(path=tmp_path / "settings.json"),
        apo_manager=APOManager(),
    )
    window._apply_timer.stop()
    window._bass_row.set_value(6.0)
    window._mid_row.set_value(6.0)
    window._treble_row.set_value(6.0)
    window._dialogue_row.set_value(6.0)
    window._loudness_row.set_value(9.0)
    window._sync_eq_curve()

    tooltip = window._preamp_label.toolTip()
    assert "preamp/headroom" in tooltip.lower()
    assert "reduced by" in tooltip.lower()
    assert "clipping" in tooltip.lower()
    assert window._preamp_label.text().startswith("Headroom")

    window._allow_close = True
    window.close()
    app.processEvents()


def test_four_tabs_navigate_without_changing_manual_settings(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    import soundtune.ui.main_window as main_window
    from soundtune.storage.settings import SettingsManager

    monkeypatch.setattr(main_window, "list_playback_devices", lambda: [])
    monkeypatch.setattr(main_window, "get_default_playback_device", lambda: None)
    monkeypatch.setattr(main_window, "has_virtual_cable", lambda: False)

    class APOManager:
        main_config_path = tmp_path / "config.txt"
        managed_config_path = tmp_path / "soundtune.txt"

        def apply_settings(self, *_args, **_kwargs):
            pass

    app = QApplication.instance() or QApplication([])
    window = main_window.MainWindow(
        settings_manager=SettingsManager(path=tmp_path / "settings.json"),
        apo_manager=APOManager(),
    )
    window._apply_timer.stop()

    tab_names = [window._tabs.tabText(i) for i in range(window._tabs.count())]
    assert tab_names == ["Manual", "Auto Sound", "Calibration", "Presets"]

    before = window._current_audio_settings()
    for idx in (1, 2, 3, 0):
        window._tabs.setCurrentIndex(idx)
        app.processEvents()
    after = window._current_audio_settings()
    assert after == before

    window._allow_close = True
    window.close()
    app.processEvents()
