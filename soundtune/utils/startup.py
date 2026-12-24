"""Per-user Windows startup registration for SoundTune."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from soundtune.utils.constants import APP_NAME

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def build_startup_command(
    executable: str,
    entrypoint: str,
    start_minimized: bool,
    frozen: bool = False,
) -> str:
    """Build the quoted command stored in the current user's Run registry key."""
    arguments = [executable]
    if not frozen:
        arguments.append(str(Path(entrypoint).resolve()))
    if start_minimized:
        arguments.append("--minimized")
    return subprocess.list2cmdline(arguments)


def set_windows_startup(enabled: bool, start_minimized: bool) -> None:
    """Create or remove SoundTune's opt-in HKCU startup entry."""
    try:
        import winreg
    except ImportError as exc:
        raise OSError("Windows startup registration is only available on Windows.") from exc

    frozen = bool(getattr(sys, "frozen", False))
    executable = sys.executable
    if not frozen:
        windowed_executable = Path(executable).with_name("pythonw.exe")
        if windowed_executable.is_file():
            executable = str(windowed_executable)

    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        _RUN_KEY,
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        if enabled:
            command = build_startup_command(
                executable,
                sys.argv[0],
                start_minimized,
                frozen=frozen,
            )
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
