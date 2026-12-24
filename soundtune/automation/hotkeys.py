"""Windows global hotkey parsing and registration."""

from __future__ import annotations

import ctypes
import re
import sys
from ctypes import wintypes
from typing import Callable

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication

from soundtune.utils.logger import get_logger

logger = get_logger(__name__)

_MODIFIERS = {
    "alt": 0x0001,
    "ctrl": 0x0002,
    "shift": 0x0004,
    "win": 0x0008,
    "meta": 0x0008,
}
_NAMED_KEYS = {
    "space": 0x20,
    "tab": 0x09,
    "enter": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
}


def parse_hotkey_sequence(sequence: str) -> tuple[int, int]:
    """Convert a portable key sequence (for example Ctrl+Alt+S) to Win32 values."""
    parts = [part.strip().lower() for part in sequence.split("+") if part.strip()]
    if len(parts) < 2:
        raise ValueError("A hotkey needs at least one modifier and one key.")

    modifiers = 0
    key_name: str | None = None
    for part in parts:
        modifier = _MODIFIERS.get(part)
        if modifier is not None:
            if modifiers & modifier:
                raise ValueError(f"Duplicate hotkey modifier '{part}'.")
            modifiers |= modifier
        elif key_name is None:
            key_name = part
        else:
            raise ValueError("Use one key with optional Ctrl, Alt, Shift, or Win modifiers.")

    if not modifiers:
        raise ValueError("A hotkey needs at least one modifier.")
    if key_name is None:
        raise ValueError("Choose a key for the hotkey.")

    if len(key_name) == 1 and key_name.isascii() and key_name.isalnum():
        virtual_key = ord(key_name.upper())
    elif re.fullmatch(r"f(?:[1-9]|1[0-9]|2[0-4])", key_name):
        virtual_key = 0x6F + int(key_name[1:])
    else:
        virtual_key = _NAMED_KEYS.get(key_name, 0)
    if not virtual_key:
        raise ValueError(f"'{key_name}' is not a supported hotkey key.")
    return modifiers, virtual_key


class _Point(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _NativeMessage(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", _Point),
    ]


class GlobalHotkeyManager(QAbstractNativeEventFilter):
    """Register process-wide Windows hotkeys and dispatch their named actions."""

    def __init__(self, on_pressed: Callable[[str], None]) -> None:
        super().__init__()
        self._on_pressed = on_pressed
        self._registered: dict[int, str] = {}
        self._app: QCoreApplication | None = None
        self._user32 = None

    def configure(self, hotkeys: dict[str, str]) -> str | None:
        self.stop()
        if sys.platform != "win32":
            return "Global hotkeys are available only on Windows."

        parsed: list[tuple[int, str, int, int]] = []
        used: set[tuple[int, int]] = set()
        for hotkey_id, (action, sequence) in enumerate(hotkeys.items(), start=1):
            try:
                modifiers, virtual_key = parse_hotkey_sequence(sequence)
            except ValueError as exc:
                return f"{action}: {exc}"
            chord = (modifiers, virtual_key)
            if chord in used:
                return "Each global hotkey must use a different key combination."
            used.add(chord)
            parsed.append((hotkey_id, action, modifiers, virtual_key))

        app = QCoreApplication.instance()
        if app is None:
            return "Cannot register global hotkeys before the application starts."
        try:
            self._user32 = ctypes.WinDLL("user32", use_last_error=True)
            app.installNativeEventFilter(self)
            self._app = app
            for hotkey_id, action, modifiers, virtual_key in parsed:
                if not self._user32.RegisterHotKey(
                    None, hotkey_id, modifiers, virtual_key
                ):
                    error_code = ctypes.get_last_error()
                    self.stop()
                    return (
                        f"Could not register {action} ({hotkeys[action]}). "
                        f"It may already be in use (Windows error {error_code})."
                    )
                self._registered[hotkey_id] = action
        except (AttributeError, OSError) as exc:
            self.stop()
            return f"Could not initialize Windows global hotkeys: {exc}"
        return None

    def stop(self) -> None:
        if self._user32 is not None:
            for hotkey_id in self._registered:
                if not self._user32.UnregisterHotKey(None, hotkey_id):
                    logger.warning("Could not unregister global hotkey ID %s", hotkey_id)
        self._registered.clear()
        if self._app is not None:
            self._app.removeNativeEventFilter(self)
            self._app = None
        self._user32 = None

    def nativeEventFilter(self, event_type, message):  # noqa: N802
        if event_type not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            return False
        try:
            native_message = ctypes.cast(
                int(message), ctypes.POINTER(_NativeMessage)
            ).contents
            if native_message.message == 0x0312:
                action = self._registered.get(int(native_message.wParam))
                if action is not None:
                    self._on_pressed(action)
                    return True
        except (TypeError, ValueError, OSError) as exc:
            logger.error("Could not handle a Windows hotkey event: %s", exc)
        return False
