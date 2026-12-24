from __future__ import annotations

import pytest

from soundtune.automation.app_rules import matching_profile, parse_app_profile_rules


def test_parse_app_profile_rules_normalizes_names_and_preserves_priority() -> None:
    rules = parse_app_profile_rules(
        r"C:\Apps\Spotify.exe=Music; vlc.exe=movie; chrome.exe=Movie"
    )

    assert [(rule.process_name, rule.profile_name) for rule in rules] == [
        ("spotify.exe", "Music"),
        ("vlc.exe", "Movie"),
        ("chrome.exe", "Movie"),
    ]


def test_matching_profile_uses_first_configured_active_rule() -> None:
    rules = parse_app_profile_rules("spotify.exe=Music; chrome.exe=Movie")

    assert matching_profile({"chrome.exe", "SPOTIFY.EXE"}, rules) == "Music"
    assert matching_profile({"firefox.exe"}, rules) is None


@pytest.mark.parametrize(
    "text",
    [
        "spotify=Music",
        "spotify.exe=Unknown",
        "spotify.exe=Music; spotify.exe=Movie",
        "missing separator",
    ],
)
def test_invalid_app_profile_rules_are_rejected(text: str) -> None:
    with pytest.raises(ValueError):
        parse_app_profile_rules(text)
