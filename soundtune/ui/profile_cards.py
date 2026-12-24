"""Profile selector card row for one-click preset switching."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

PROFILE_SUBTITLES = {
    "Flat": "Original",
    "Movie": "Clear voices",
    "Music": "Full & rich",
    "Night": "Quiet bass",
    "Voice": "Speech focus",
}

PROFILE_ICONS = {
    "Flat": "━",
    "Movie": "🎬",
    "Music": "♪",
    "Night": "☾",
    "Voice": "◉",
}


class ProfileCard(QFrame):
    """Clickable, touch-friendly profile card."""

    clicked = Signal(str)

    def __init__(
        self,
        name: str,
        subtitle: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.profile_name = name
        self._selected = False

        self.setObjectName("profileCard")
        self.setProperty("selected", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(68)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(2)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._icon_label = QLabel(PROFILE_ICONS.get(name, "•"))
        self._icon_label.setObjectName("profileCardIcon")
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._icon_label)

        self._name_label = QLabel(name)
        self._name_label.setObjectName("profileCardTitle")
        self._name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._name_label)

        sub = subtitle or PROFILE_SUBTITLES.get(name, "")
        self._sub_label = QLabel(sub)
        self._sub_label.setObjectName("profileCardSub")
        self._sub_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._sub_label)

    def is_selected(self) -> bool:
        return self._selected

    def set_selected(self, selected: bool) -> None:
        if self._selected == bool(selected):
            return
        self._selected = bool(selected)
        self.setProperty("selected", self._selected)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.profile_name)
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self.profile_name)
            return
        super().keyPressEvent(event)


class ProfileCardRow(QWidget):
    """Horizontal row of SoundTune profile cards with one-click switching."""

    profile_selected = Signal(str)

    def __init__(
        self,
        profiles: list[dict] | list[str],
        active_profile: str = "Movie",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._cards: dict[str, ProfileCard] = {}

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        for item in profiles:
            if isinstance(item, dict):
                name = item.get("name", "")
                desc = item.get("short_description") or PROFILE_SUBTITLES.get(name, "")
                tooltip = item.get("description", desc)
            else:
                name = str(item)
                desc = PROFILE_SUBTITLES.get(name, "")
                tooltip = desc
            if not name:
                continue
            card = ProfileCard(name=name, subtitle=desc, parent=self)
            card.setToolTip(tooltip)
            card.clicked.connect(self._on_card_clicked)
            self._cards[name] = card
            layout.addWidget(card)

        self.set_active_profile(active_profile)

    def _on_card_clicked(self, name: str) -> None:
        self.set_active_profile(name)
        self.profile_selected.emit(name)

    def set_active_profile(self, name: str) -> None:
        """Highlight the selected profile card."""
        for card_name, card in self._cards.items():
            card.set_selected(card_name.lower() == str(name).lower())

    def add_profile(self, name: str) -> None:
        """Add a custom profile card to the existing row."""
        if name in self._cards:
            return
        card = ProfileCard(name=name, subtitle="Custom", parent=self)
        card.clicked.connect(self._on_card_clicked)
        self._cards[name] = card
        self.layout().addWidget(card)

    def active_profile(self) -> str | None:
        for name, card in self._cards.items():
            if card.is_selected():
                return name
        return None
