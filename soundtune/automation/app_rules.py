"""Active-audio-session discovery and app-to-profile rules."""

from __future__ import annotations

import re
from dataclasses import dataclass
import psutil

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal

from soundtune.utils.constants import PROFILE_ORDER
from soundtune.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class AppProfileRule:
    process_name: str
    profile_name: str


def parse_app_profile_rules(text: str) -> list[AppProfileRule]:
    """Parse semicolon-separated ``process.exe=Profile`` rules in priority order."""
    profiles = {name.lower(): name for name in PROFILE_ORDER}
    rules: list[AppProfileRule] = []
    seen: set[str] = set()

    for raw_rule in text.split(";"):
        if not raw_rule.strip():
            continue
        if "=" not in raw_rule:
            raise ValueError(f"Rule '{raw_rule.strip()}' must use process.exe=Profile.")

        process_name, profile_name = (part.strip() for part in raw_rule.split("=", 1))
        process_name = re.split(r"[\\/]", process_name)[-1].lower()
        if not process_name or not process_name.endswith(".exe"):
            raise ValueError(f"'{process_name}' is not a valid .exe process name.")
        if process_name in seen:
            raise ValueError(f"Duplicate app rule for '{process_name}'.")
        canonical_profile = profiles.get(profile_name.lower())
        if canonical_profile is None:
            valid_profiles = ", ".join(PROFILE_ORDER)
            raise ValueError(
                f"Unknown profile '{profile_name}'. Choose one of: {valid_profiles}."
            )
        rules.append(AppProfileRule(process_name, canonical_profile))
        seen.add(process_name)
    return rules


def matching_profile(
    active_process_names: set[str],
    rules: list[AppProfileRule],
) -> str | None:
    """Return the first configured profile matching an active audio process."""
    active = {name.lower() for name in active_process_names}
    for rule in rules:
        if rule.process_name.lower() in active:
            return rule.profile_name
    return None


def active_audio_process_names() -> set[str]:
    """Return process names with an active Windows Core Audio session."""
    import comtypes
    from pycaw.pycaw import AudioUtilities

    com_initialized = False
    try:
        comtypes.CoInitialize()
        com_initialized = True
        names: set[str] = set()
        for session in AudioUtilities.GetAllSessions():
            if int(session.State) != 1:
                continue
            process = session.Process
            if process is not None:
                try:
                    names.add(process.name().lower())
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        return names
    finally:
        if com_initialized:
            comtypes.CoUninitialize()


class _ScanSignals(QObject):
    completed = Signal(object, object)


class _AudioSessionScan(QRunnable):
    def __init__(self) -> None:
        super().__init__()
        self.signals = _ScanSignals()

    def run(self) -> None:
        try:
            self.signals.completed.emit(active_audio_process_names(), None)
        except Exception as exc:
            self.signals.completed.emit(set(), exc)


class ActiveAudioAppMonitor(QObject):
    """Poll active audio sessions off the UI thread and emit process names."""

    apps_detected = Signal(object)
    poll_failed = Signal(str)

    def __init__(self, parent: QObject | None = None, interval_ms: int = 2500) -> None:
        super().__init__(parent)
        self._pool = QThreadPool.globalInstance()
        self._timer = QTimer(self)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self._start_scan)
        self._scan_running = False
        self._worker: _AudioSessionScan | None = None

    def start(self) -> None:
        if not self._timer.isActive():
            self._timer.start()
            self._start_scan()

    def stop(self) -> None:
        self._timer.stop()

    def _start_scan(self) -> None:
        if self._scan_running:
            return
        self._scan_running = True
        worker = _AudioSessionScan()
        worker.signals.completed.connect(self._on_scan_completed)
        self._worker = worker
        self._pool.start(worker)

    def _on_scan_completed(self, names: object, error: object) -> None:
        self._scan_running = False
        self._worker = None
        if error is not None:
            logger.error(
                "Could not scan active audio sessions: %s", error
            )
            self.poll_failed.emit(str(error))
            return
        self.apps_detected.emit(names)
