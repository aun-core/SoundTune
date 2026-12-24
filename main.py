"""SoundTune desktop application entry point."""

from __future__ import annotations

import sys
import traceback

from PySide6.QtWidgets import QApplication

from soundtune.storage.settings import SettingsManager
from soundtune.ui.main_window import MainWindow
from soundtune.utils.constants import APP_NAME, APP_VERSION
from soundtune.utils.logger import get_logger, log_error


def _install_exception_hook() -> None:
    """Log uncaught exceptions to soundtune.log instead of crashing silently."""

    def _handle_exception(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        formatted = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        log_error(f"Uncaught exception:\n{formatted}", exc_value)
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _handle_exception


def main() -> int:
    logger = get_logger("soundtune")
    logger.info("Starting %s v%s", APP_NAME, APP_VERSION)
    _install_exception_hook()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)

    settings = SettingsManager()
    window = MainWindow(settings_manager=settings)
    window.show()
    if "--minimized" in sys.argv or settings.get("start_minimized"):
        if not window.start_minimized_to_tray():
            logger.warning("Start minimized was requested, but no system tray is available.")
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
