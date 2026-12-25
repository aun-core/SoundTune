"""Stage 6: Auto Sound tab UI."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class AutoSoundTab(QWidget):
    """Auto Sound tab: toggle, detected content, active preset, and manual return."""

    toggled_requested = Signal(bool)
    use_manual_requested = Signal()
    reset_learning_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 4)
        root.setSpacing(14)

        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        title = QLabel("Auto Sound")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)

        desc = QLabel(
            "Automatically adjusts EQ and loudness for speech, music, and effects "
            "using your speaker calibration and enabled presets. "
            "Turning it off restores your last Manual settings."
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)

        self._toggle_btn = QPushButton("Auto Sound: OFF")
        self._toggle_btn.setObjectName("powerButton")
        self._toggle_btn.setCheckable(True)
        self._toggle_btn.setChecked(False)
        self._toggle_btn.setAccessibleName("Auto Sound toggle")
        self._toggle_btn.toggled.connect(self._on_toggle_clicked)
        layout.addWidget(self._toggle_btn)

        self._message_label = QLabel("")
        self._message_label.setObjectName("mutedLabel")
        self._message_label.setWordWrap(True)
        self._message_label.setVisible(False)
        layout.addWidget(self._message_label)

        # Status readout (AS-9)
        status_card = QFrame()
        status_card.setObjectName("card")
        status_layout = QVBoxLayout(status_card)
        status_layout.setContentsMargins(14, 12, 14, 12)
        status_layout.setSpacing(6)

        self._content_label = QLabel("Detected content: —")
        self._preset_label = QLabel("Active preset: —")
        self._correction_label = QLabel("Device correction: —")
        self._eq_summary_label = QLabel("EQ summary: —")
        self._eq_summary_label.setObjectName("mutedLabel")
        self._eq_summary_label.setWordWrap(True)

        status_layout.addWidget(self._content_label)
        status_layout.addWidget(self._preset_label)
        status_layout.addWidget(self._correction_label)
        status_layout.addWidget(self._eq_summary_label)
        layout.addWidget(status_card)

        actions = QHBoxLayout()
        self._use_manual_btn = QPushButton("Use my settings")
        self._use_manual_btn.setObjectName("primaryButton")
        self._use_manual_btn.setAccessibleName("Use my settings")
        self._use_manual_btn.clicked.connect(self.use_manual_requested.emit)
        actions.addWidget(self._use_manual_btn)

        actions.addStretch(1)

        self._reset_learning_btn = QPushButton("Reset learning")
        self._reset_learning_btn.setAccessibleName("Reset Auto Sound learning")
        self._reset_learning_btn.clicked.connect(self._confirm_reset_learning)
        actions.addWidget(self._reset_learning_btn)

        layout.addLayout(actions)
        root.addWidget(card)
        root.addStretch(1)

    def _on_toggle_clicked(self, checked: bool) -> None:
        self._toggle_btn.setText("Auto Sound: ON" if checked else "Auto Sound: OFF")
        self.toggled_requested.emit(checked)

    def set_active_state(self, active: bool) -> None:
        prev = self._toggle_btn.blockSignals(True)
        self._toggle_btn.setChecked(active)
        self._toggle_btn.setText("Auto Sound: ON" if active else "Auto Sound: OFF")
        self._toggle_btn.blockSignals(prev)

    def set_message(self, message: str | None) -> None:
        text = (message or "").strip()
        self._message_label.setText(text)
        self._message_label.setVisible(bool(text))

    def update_status(
        self,
        content_type: str,
        preset_name: str,
        device_name: str,
        eq_summary: str,
    ) -> None:
        self._content_label.setText(f"Detected content: {content_type.title()}")
        self._preset_label.setText(f"Active preset: {preset_name}")
        self._correction_label.setText(f"Device correction: {device_name}")
        self._eq_summary_label.setText(f"EQ summary: {eq_summary}")

    def clear_status(self) -> None:
        self._content_label.setText("Detected content: —")
        self._preset_label.setText("Active preset: —")
        self._correction_label.setText("Device correction: —")
        self._eq_summary_label.setText("EQ summary: —")

    def _confirm_reset_learning(self) -> None:
        answer = QMessageBox.question(
            self,
            "Reset learning?",
            "Clear Auto Sound target preference history? Your saved profiles and "
            "presets will not be changed.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.reset_learning_requested.emit()
