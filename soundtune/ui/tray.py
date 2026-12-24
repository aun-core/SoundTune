"""System tray menu and actions for SoundTune."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon, QWidget


class SystemTrayController(QObject):
    """Keep SoundTune available in the system tray while its window is hidden."""

    def __init__(
        self,
        parent: QWidget,
        profiles: list[str],
        active_profile: Callable[[], str],
        processing_enabled: Callable[[], bool],
        on_show: Callable[[], None],
        on_quit: Callable[[], None],
        on_toggle_processing: Callable[[bool], None],
        on_select_profile: Callable[[str], None],
    ) -> None:
        super().__init__(parent)
        self._active_profile = active_profile
        self._processing_enabled = processing_enabled
        self._on_show = on_show
        self._on_quit = on_quit
        self._on_toggle_processing = on_toggle_processing
        self._on_select_profile = on_select_profile
        self._available = QSystemTrayIcon.isSystemTrayAvailable()

        app = QApplication.instance()
        icon = (
            app.style().standardIcon(QStyle.StandardPixmap.SP_MediaVolume)
            if app is not None
            else parent.style().standardIcon(QStyle.StandardPixmap.SP_MediaVolume)
        )
        self._icon = QSystemTrayIcon(icon, parent)
        self._icon.setToolTip("SoundTune")

        menu = QMenu(parent)
        self._processing_action = QAction("Processing enabled", menu)
        self._processing_action.setCheckable(True)
        self._processing_action.triggered.connect(self._on_toggle_processing)
        menu.addAction(self._processing_action)

        profile_menu = menu.addMenu("Sound profile")
        self._profile_group = QActionGroup(profile_menu)
        self._profile_group.setExclusive(True)
        self._profile_actions: dict[str, QAction] = {}
        for name in profiles:
            action = QAction(name, profile_menu)
            action.setCheckable(True)
            action.triggered.connect(
                lambda _checked=False, profile=name: self._on_select_profile(profile)
            )
            self._profile_group.addAction(action)
            profile_menu.addAction(action)
            self._profile_actions[name] = action

        menu.addSeparator()
        open_action = QAction("Open SoundTune", menu)
        open_action.triggered.connect(self._on_show)
        menu.addAction(open_action)

        quit_action = QAction("Quit", menu)
        quit_action.triggered.connect(self._on_quit)
        menu.addAction(quit_action)

        menu.aboutToShow.connect(self.refresh_state)
        self._icon.setContextMenu(menu)
        self._icon.activated.connect(self._on_activated)
        if self._available:
            self._icon.show()
        self.refresh_state()

    @property
    def is_available(self) -> bool:
        return self._available

    def refresh_state(self) -> None:
        self._processing_action.setChecked(self._processing_enabled())
        active = self._active_profile().lower()
        for name, action in self._profile_actions.items():
            action.setChecked(name.lower() == active)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._on_show()

    def hide(self) -> None:
        self._icon.hide()
