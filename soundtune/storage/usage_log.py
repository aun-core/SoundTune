"""Stage 7: Lightweight local usage log for SoundTune sessions."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from soundtune.utils.constants import APP_DATA_DIR
from soundtune.utils.logger import get_logger

USAGE_LOG_FILE = APP_DATA_DIR / "usage_log.json"
MAX_USAGE_ENTRIES = 200


@dataclass
class UsageEntry:
    timestamp: str
    mode: str  # "Manual" | "Auto Sound"
    profile: str
    device: str
    duration_s: float


class UsageLogger:
    """Stores listening session summaries locally in JSON (never leaves the laptop)."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or USAGE_LOG_FILE
        self._logger = get_logger("soundtune.storage.usage_log")

    def _read_all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return [x for x in data if isinstance(x, dict)] if isinstance(data, list) else []
        except Exception as exc:
            self._logger.error("Could not read usage log %s: %s", self.path, exc)
            return []

    def _write_all(self, entries: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(entries[-MAX_USAGE_ENTRIES:], indent=2)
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

    def record_session(self, mode: str, profile: str, device: str, duration_s: float) -> None:
        if duration_s < 1.0:
            return
        entries = self._read_all()
        entry = UsageEntry(
            timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            mode=mode,
            profile=profile,
            device=device,
            duration_s=round(float(duration_s), 1),
        )
        entries.append(asdict(entry))
        self._write_all(entries)

    def list_entries(self) -> list[UsageEntry]:
        return [
            UsageEntry(
                timestamp=str(e.get("timestamp", "")),
                mode=str(e.get("mode", "Manual")),
                profile=str(e.get("profile", "")),
                device=str(e.get("device", "")),
                duration_s=float(e.get("duration_s", 0.0)),
            )
            for e in self._read_all()
        ]

    def summary(self) -> dict[str, Any]:
        entries = self.list_entries()
        total_s = sum(e.duration_s for e in entries)
        by_profile: dict[str, float] = {}
        for e in entries:
            by_profile[e.profile] = by_profile.get(e.profile, 0.0) + e.duration_s
        top_profile = max(by_profile, key=by_profile.get) if by_profile else "—"
        return {
            "sessions": len(entries),
            "total_minutes": round(total_s / 60.0, 1),
            "top_profile": top_profile,
        }

    def clear(self) -> None:
        if self.path.exists():
            try:
                self.path.unlink()
            except OSError:
                pass
