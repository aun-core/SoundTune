from __future__ import annotations

import sys

from soundtune.utils import startup


def test_build_startup_command_quotes_paths_and_minimized_flag() -> None:
    command = startup.build_startup_command(
        r"C:\Program Files\Python\python.exe",
        r"C:\Users\Test User\Sound Tune\main.py",
        start_minimized=True,
    )

    assert '"C:\\Program Files\\Python\\python.exe"' in command
    assert '"C:\\Users\\Test User\\Sound Tune\\main.py"' in command
    assert command.endswith("--minimized")


def test_build_frozen_startup_command_does_not_add_python_entrypoint() -> None:
    command = startup.build_startup_command(
        r"C:\SoundTune\SoundTune.exe",
        r"C:\SoundTune\main.py",
        start_minimized=False,
        frozen=True,
    )

    assert command == r"C:\SoundTune\SoundTune.exe"


def test_set_windows_startup_adds_and_removes_current_user_entry(monkeypatch) -> None:
    class FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    class FakeWinreg:
        HKEY_CURRENT_USER = object()
        KEY_SET_VALUE = 2
        REG_SZ = 1

        def __init__(self) -> None:
            self.values: dict[str, str] = {}

        def CreateKeyEx(self, *_args):
            return FakeKey()

        def SetValueEx(self, _key, name, _reserved, _value_type, value) -> None:
            self.values[name] = value

        def DeleteValue(self, _key, name) -> None:
            if name not in self.values:
                raise FileNotFoundError(name)
            del self.values[name]

    winreg = FakeWinreg()
    monkeypatch.setitem(sys.modules, "winreg", winreg)
    monkeypatch.setattr(startup.sys, "executable", r"C:\Python\python.exe")
    monkeypatch.setattr(startup.sys, "argv", [r"C:\SoundTune\main.py"])
    monkeypatch.setattr(startup.sys, "frozen", False, raising=False)

    startup.set_windows_startup(True, start_minimized=True)
    assert "SoundTune" in winreg.values
    assert winreg.values["SoundTune"].endswith("--minimized")

    startup.set_windows_startup(False, start_minimized=False)
    assert "SoundTune" not in winreg.values
