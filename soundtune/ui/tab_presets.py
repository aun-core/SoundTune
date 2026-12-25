"""Stage 5: Presets Library tab UI."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from soundtune.presets.importer import import_preset_file
from soundtune.presets.library import PresetEntry, PresetLibrary
from soundtune.ui.eq_curve import EQCurveWidget


class _ImportMetadataDialog(QDialog):
    """Collects preset metadata and rights confirmation before importing."""

    def __init__(self, default_name: str, default_device: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Import Preset Details")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)

        self.name_edit = QLineEdit(default_name)
        self.source_edit = QLineEdit("AutoEq / Local file")
        self.license_edit = QLineEdit("Personal use")
        self.device_edit = QLineEdit(default_device)
        self.content_combo = QComboBox()
        self.content_combo.addItem("General", "general")
        self.content_combo.addItem("Speech", "speech")
        self.content_combo.addItem("Music", "music")
        self.content_combo.addItem("Effects", "effects")

        form.addRow("Preset name:", self.name_edit)
        form.addRow("Source:", self.source_edit)
        form.addRow("License note:", self.license_edit)
        form.addRow("Target device:", self.device_edit)
        form.addRow("Content type:", self.content_combo)
        layout.addLayout(form)

        self.rights_cb = QCheckBox("I confirm I have rights to use this preset.")
        layout.addWidget(self.rights_cb)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok_btn.setEnabled(False)
        self.rights_cb.toggled.connect(ok_btn.setEnabled)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class PresetsTab(QWidget):
    """Presets library tab: import, preview, enable for Auto Sound, and remove."""

    def __init__(
        self,
        get_device_name: Callable[[], str],
        library: PresetLibrary | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._get_device_name = get_device_name
        self._library = library or PresetLibrary()
        self._entries: list[PresetEntry] = []
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 4)
        root.setSpacing(14)

        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("Presets Library")
        title.setObjectName("sectionTitle")
        header.addWidget(title)
        header.addStretch(1)

        self._import_btn = QPushButton("Import preset")
        self._import_btn.setObjectName("primaryButton")
        self._import_btn.setAccessibleName("Import preset")
        self._import_btn.clicked.connect(self._on_import_clicked)
        header.addWidget(self._import_btn)
        layout.addLayout(header)

        desc = QLabel(
            "Import Equalizer APO (.txt) or AutoEQ (.csv) target curves for Auto Sound. "
            "Imported presets never overwrite your saved Manual profiles."
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)

        self._list = QListWidget()
        self._list.setMinimumHeight(140)
        self._list.setAccessibleName("Imported presets list")
        self._list.currentRowChanged.connect(self._on_selection_changed)
        layout.addWidget(self._list)

        actions = QHBoxLayout()
        self._preview_btn = QPushButton("Preview curve")
        self._preview_btn.setAccessibleName("Preview preset curve")
        self._preview_btn.clicked.connect(self._on_preview_clicked)
        actions.addWidget(self._preview_btn)

        self._toggle_btn = QPushButton("Enable / Disable")
        self._toggle_btn.setAccessibleName("Toggle preset enabled for Auto Sound")
        self._toggle_btn.clicked.connect(self._on_toggle_clicked)
        actions.addWidget(self._toggle_btn)

        actions.addStretch(1)

        self._remove_btn = QPushButton("Remove")
        self._remove_btn.setObjectName("dangerButton")
        self._remove_btn.setAccessibleName("Remove preset")
        self._remove_btn.clicked.connect(self._on_remove_clicked)
        actions.addWidget(self._remove_btn)
        layout.addLayout(actions)

        self._status_label = QLabel("")
        self._status_label.setObjectName("mutedLabel")
        self._status_label.setWordWrap(True)
        layout.addWidget(self._status_label)

        root.addWidget(card)

        self._preview_chart = EQCurveWidget()
        root.addWidget(self._preview_chart)
        root.addStretch(1)

    def set_dark_theme(self, dark: bool) -> None:
        self._preview_chart.set_dark_theme(dark)

    def refresh(self) -> None:
        self._entries = self._library.list_presets()
        self._list.clear()
        for entry in self._entries:
            state = "Enabled" if entry.enabled else "Disabled"
            label = (
                f"{entry.name}  [{entry.content_type}]  —  {state}\n"
                f"Source: {entry.source} | License: {entry.license_note} | "
                f"Device: {entry.target_device} | {entry.format_name}"
            )
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, entry.id)
            self._list.addItem(item)

        has_items = bool(self._entries)
        self._preview_btn.setEnabled(has_items)
        self._toggle_btn.setEnabled(has_items)
        self._remove_btn.setEnabled(has_items)
        if has_items:
            self._list.setCurrentRow(0)
        else:
            self._preview_chart.set_band_gains({})
            self._status_label.setText("No presets imported yet.")

    def _selected_entry(self) -> PresetEntry | None:
        row = self._list.currentRow()
        if 0 <= row < len(self._entries):
            return self._entries[row]
        return None

    def _on_selection_changed(self, _row: int) -> None:
        entry = self._selected_entry()
        if entry is not None:
            self._preview_chart.set_band_gains(entry.curve_31)
            self._status_label.setText(
                f"Previewing '{entry.name}' ({entry.format_name}). Manual settings unchanged."
            )

    def _on_preview_clicked(self) -> None:
        self._on_selection_changed(self._list.currentRow())

    def _on_toggle_clicked(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        self._library.set_enabled(entry.id, not entry.enabled)
        self.refresh()

    def _on_remove_clicked(self) -> None:
        entry = self._selected_entry()
        if entry is None:
            return
        answer = QMessageBox.question(
            self,
            "Remove preset?",
            f"Remove imported preset '{entry.name}' from SoundTune?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._library.remove_preset(entry.id)
            self.refresh()

    def _on_import_clicked(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Import Preset",
            str(Path.home() / "Downloads"),
            "Preset files (*.txt *.csv);;All files (*.*)",
        )
        if not selected:
            return
        try:
            parsed = import_preset_file(selected)
        except Exception as exc:
            QMessageBox.warning(self, "Import failed", f"Could not parse preset:\n{exc}")
            return

        dlg = _ImportMetadataDialog(
            default_name=Path(selected).stem,
            default_device=self._get_device_name() or "All devices",
            parent=self,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        try:
            self._library.add_preset(
                name=dlg.name_edit.text(),
                source=dlg.source_edit.text(),
                license_note=dlg.license_edit.text(),
                rights_confirmed=dlg.rights_cb.isChecked(),
                target_device=dlg.device_edit.text(),
                content_type=str(dlg.content_combo.currentData() or "general"),
                format_name=parsed.format_name,
                curve_31=parsed.curve_31,
            )
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Import failed", str(exc))
