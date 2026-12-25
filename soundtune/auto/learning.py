"""Stage 6: Optional target-preference learning (never overrides Auto Sound silently)."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from soundtune.utils.constants import APP_DATA_DIR
from soundtune.utils.logger import get_logger

LEARNING_FILE = APP_DATA_DIR / "auto_learning.json"


class TargetLearning:
    """Tracks which enabled reference presets the user keeps vs. overrides."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or LEARNING_FILE
        self._logger = get_logger("soundtune.auto.learning")

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception as exc:
            self._logger.error("Could not read auto learning file %s: %s", self.path, exc)
            return {}

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, indent=2)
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

    def record_outcome(self, content_type: str, preset_id: str, kept: bool) -> None:
        """Record whether the user kept or overrode a selected preset."""
        data = self._read()
        bucket = data.setdefault(content_type, {})
        stats = bucket.setdefault(preset_id, {"kept": 0, "overridden": 0})
        if kept:
            stats["kept"] = int(stats.get("kept", 0)) + 1
        else:
            stats["overridden"] = int(stats.get("overridden", 0)) + 1
        self._write(data)

    def score_preset(self, content_type: str, preset_id: str) -> int:
        data = self._read()
        stats = data.get(content_type, {}).get(preset_id)
        if not isinstance(stats, dict):
            return 0
        return int(stats.get("kept", 0)) - int(stats.get("overridden", 0))

    def reset(self) -> None:
        """Clear all target preference learning data (AS-10)."""
        if self.path.exists():
            try:
                self.path.unlink()
            except OSError as exc:
                self._logger.error("Could not delete learning file %s: %s", self.path, exc)
