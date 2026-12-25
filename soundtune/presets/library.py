"""Stage 5: Persistent imported presets library (kept separate from Manual profiles)."""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from soundtune.utils.constants import APP_DATA_DIR
from soundtune.utils.logger import get_logger

PRESETS_LIBRARY_FILE = APP_DATA_DIR / "presets_library.json"
VALID_CONTENT_TYPES = ("general", "speech", "music", "effects")


@dataclass
class PresetEntry:
    id: str
    name: str
    source: str
    license_note: str
    rights_confirmed: bool
    target_device: str
    content_type: str
    format_name: str
    curve_31: dict[float, float]
    enabled: bool = True
    created_at: str = ""

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "PresetEntry":
        raw_curve = raw.get("curve_31") or {}
        curve = {float(k): float(v) for k, v in raw_curve.items()}
        return cls(
            id=str(raw.get("id") or uuid.uuid4().hex[:8]),
            name=str(raw.get("name", "Imported Preset")),
            source=str(raw.get("source", "")),
            license_note=str(raw.get("license_note", "")),
            rights_confirmed=bool(raw.get("rights_confirmed", False)),
            target_device=str(raw.get("target_device", "All devices")),
            content_type=str(raw.get("content_type", "general")),
            format_name=str(raw.get("format_name", "Imported")),
            curve_31=curve,
            enabled=bool(raw.get("enabled", True)),
            created_at=str(raw.get("created_at", "")),
        )


class PresetLibrary:
    """Stores imported reference presets independently of user Manual profiles."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or PRESETS_LIBRARY_FILE
        self._logger = get_logger("soundtune.presets.library")

    def _read_all(self) -> list[PresetEntry]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, list):
                return []
            return [PresetEntry.from_dict(item) for item in data if isinstance(item, dict)]
        except Exception as exc:
            self._logger.error("Could not read presets library %s: %s", self.path, exc)
            return []

    def _write_all(self, entries: list[PresetEntry]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        serialized = []
        for entry in entries:
            item = asdict(entry)
            item["curve_31"] = {str(k): float(v) for k, v in entry.curve_31.items()}
            serialized.append(item)
        payload = json.dumps(serialized, indent=2)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{self.path.stem}.",
            suffix=".tmp",
            dir=str(self.path.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def list_presets(self) -> list[PresetEntry]:
        return self._read_all()

    def add_preset(
        self,
        name: str,
        source: str,
        license_note: str,
        rights_confirmed: bool,
        target_device: str,
        content_type: str,
        format_name: str,
        curve_31: dict[float, float],
        enabled: bool = True,
    ) -> PresetEntry:
        if not rights_confirmed:
            raise ValueError("User must confirm rights to use the imported preset.")
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValueError("Preset name cannot be empty.")
        ctype = content_type.strip().lower()
        if ctype not in VALID_CONTENT_TYPES:
            ctype = "general"

        entry = PresetEntry(
            id=uuid.uuid4().hex[:8],
            name=cleaned_name,
            source=source.strip() or "Local file",
            license_note=license_note.strip() or "User-confirmed",
            rights_confirmed=True,
            target_device=target_device.strip() or "All devices",
            content_type=ctype,
            format_name=format_name,
            curve_31={float(k): float(v) for k, v in curve_31.items()},
            enabled=bool(enabled),
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        entries = self._read_all()
        entries.append(entry)
        self._write_all(entries)
        return entry

    def set_enabled(self, preset_id: str, enabled: bool) -> bool:
        entries = self._read_all()
        for entry in entries:
            if entry.id == preset_id:
                entry.enabled = bool(enabled)
                self._write_all(entries)
                return True
        return False

    def remove_preset(self, preset_id: str) -> bool:
        entries = self._read_all()
        remaining = [e for e in entries if e.id != preset_id]
        if len(remaining) == len(entries):
            return False
        self._write_all(remaining)
        return True

    def get_enabled_for_content(self, content_type: str) -> list[PresetEntry]:
        ctype = content_type.strip().lower()
        entries = [e for e in self._read_all() if e.enabled]
        exact = [e for e in entries if e.content_type == ctype]
        if exact:
            return exact
        return [e for e in entries if e.content_type == "general"] or entries
