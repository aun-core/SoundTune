from __future__ import annotations

import pytest

import soundtune.automation.hotkeys as hotkeys
from soundtune.automation.hotkeys import GlobalHotkeyManager, parse_hotkey_sequence


@pytest.mark.parametrize(
    ("sequence", "expected"),
    [
        ("Ctrl+Alt+S", (0x0003, ord("S"))),
        ("Shift+F12", (0x0004, 0x7B)),
        ("Ctrl+Alt+Right", (0x0003, 0x27)),
    ],
)
def test_parse_hotkey_sequence(sequence: str, expected: tuple[int, int]) -> None:
    assert parse_hotkey_sequence(sequence) == expected


@pytest.mark.parametrize(
    "sequence",
    ["S", "Ctrl+", "Ctrl+Alt+F25", "Ctrl+Ctrl+S", "Ctrl+Alt+S+T"],
)
def test_invalid_hotkey_sequences_are_rejected(sequence: str) -> None:
    with pytest.raises(ValueError):
        parse_hotkey_sequence(sequence)


def test_global_hotkeys_register_and_release_with_windows_api_mock(
    monkeypatch,
) -> None:
    from PySide6.QtWidgets import QApplication

    calls = []

    class MockUser32:
        def RegisterHotKey(self, hwnd, hotkey_id, modifiers, virtual_key):
            calls.append(("register", hotkey_id, modifiers, virtual_key))
            return True

        def UnregisterHotKey(self, hwnd, hotkey_id):
            calls.append(("unregister", hotkey_id))
            return True

    monkeypatch.setattr(hotkeys.sys, "platform", "win32")
    monkeypatch.setattr(hotkeys.ctypes, "WinDLL", lambda *_args, **_kwargs: MockUser32(), raising=False)
    app = QApplication.instance() or QApplication([])
    manager = GlobalHotkeyManager(lambda _action: None)

    assert manager.configure(
        {"toggle processing": "Ctrl+Alt+S", "next profile": "Ctrl+Alt+Right"}
    ) is None
    manager.stop()

    assert calls == [
        ("register", 1, 0x0003, ord("S")),
        ("register", 2, 0x0003, 0x27),
        ("unregister", 1),
        ("unregister", 2),
    ]
