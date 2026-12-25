"""Stage 4: Microphone Calibration tab UI."""

from __future__ import annotations

import threading
from typing import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from soundtune.audio.calibration import (
    CalibrationResult,
    CalibrationSession,
    CalibrationStore,
)
from soundtune.ui.eq_curve import EQCurveWidget


class CalibrationTab(QWidget):
    """Calibration workflow UI: approval, mic indicator, progress, and curve review."""

    _progress_signal = Signal(int, str)
    _mic_signal = Signal(bool)
    _finished_signal = Signal(object)
    _error_signal = Signal(str)

    def __init__(
        self,
        get_device_name: Callable[[], str],
        is_auto_sound_on: Callable[[], bool],
        store: CalibrationStore | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._get_device_name = get_device_name
        self._is_auto_sound_on = is_auto_sound_on
        self._store = store or CalibrationStore()
        self._session: CalibrationSession | None = None
        self._pending_result: CalibrationResult | None = None

        self._progress_signal.connect(self._on_progress)
        self._mic_signal.connect(self._on_mic_state)
        self._finished_signal.connect(self._on_finished)
        self._error_signal.connect(self._on_error)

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

        header = QHBoxLayout()
        title = QLabel("Speaker Calibration")
        title.setObjectName("sectionTitle")
        header.addWidget(title)
        header.addStretch(1)

        self._mic_badge = QLabel("● Microphone in use")
        self._mic_badge.setObjectName("bannerWarning")
        self._mic_badge.setVisible(False)
        self._mic_badge.setAccessibleName("Microphone in use indicator")
        header.addWidget(self._mic_badge)
        layout.addLayout(header)

        desc = QLabel(
            "Plays test tones through your selected speaker and measures with your laptop "
            "microphone to build a correction curve. Raw recordings are deleted right away."
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)

        controls = QHBoxLayout()
        controls.setSpacing(10)

        sig_label = QLabel("Test signal:")
        sig_label.setObjectName("mutedLabel")
        controls.addWidget(sig_label)

        self._signal_combo = QComboBox()
        self._signal_combo.addItem("Pink noise", "pink_noise")
        self._signal_combo.addItem("Logarithmic sweep", "sweep")
        self._signal_combo.setAccessibleName("Calibration test signal")
        controls.addWidget(self._signal_combo)

        controls.addStretch(1)

        self._start_btn = QPushButton("Start calibration")
        self._start_btn.setObjectName("primaryButton")
        self._start_btn.setAccessibleName("Start calibration")
        self._start_btn.clicked.connect(self._on_start_clicked)
        controls.addWidget(self._start_btn)

        self._stop_btn = QPushButton("Stop")
        self._stop_btn.setObjectName("dangerButton")
        self._stop_btn.setAccessibleName("Stop calibration")
        self._stop_btn.setVisible(False)
        self._stop_btn.clicked.connect(self._on_stop_clicked)
        controls.addWidget(self._stop_btn)

        layout.addLayout(controls)

        self._progress = QProgressBar()
        self._progress.setValue(0)
        self._progress.setAccessibleName("Calibration progress")
        layout.addWidget(self._progress)

        self._status_label = QLabel("Ready to calibrate.")
        self._status_label.setObjectName("mutedLabel")
        self._status_label.setWordWrap(True)
        layout.addWidget(self._status_label)

        root.addWidget(card)

        self._chart = EQCurveWidget()
        root.addWidget(self._chart)

        review_row = QHBoxLayout()
        self._summary_label = QLabel("No calibration saved for this device yet.")
        self._summary_label.setObjectName("mutedLabel")
        self._summary_label.setWordWrap(True)
        review_row.addWidget(self._summary_label, 1)

        self._accept_btn = QPushButton("Accept & save")
        self._accept_btn.setObjectName("primaryButton")
        self._accept_btn.setVisible(False)
        self._accept_btn.clicked.connect(self._on_accept_clicked)
        review_row.addWidget(self._accept_btn)

        self._recalibrate_btn = QPushButton("Recalibrate")
        self._recalibrate_btn.setVisible(False)
        self._recalibrate_btn.clicked.connect(self._on_start_clicked)
        review_row.addWidget(self._recalibrate_btn)

        root.addLayout(review_row)
        root.addStretch(1)

    def set_dark_theme(self, dark: bool) -> None:
        self._chart.set_dark_theme(dark)

    def refresh_for_device(self, device_name: str) -> None:
        saved = self._store.get_calibration(device_name)
        if saved is None:
            self._chart.set_band_gains({})
            self._summary_label.setText(f"No calibration saved for {device_name} yet.")
            self._recalibrate_btn.setVisible(False)
        else:
            self._chart.set_band_gains(saved.curve_31)
            self._summary_label.setText(saved.summary)
            self._recalibrate_btn.setVisible(True)
        self._accept_btn.setVisible(False)
        self._pending_result = None

    def _on_start_clicked(self) -> None:
        if self._is_auto_sound_on():
            self._status_label.setText(
                "Turn Auto Sound off before running calibration."
            )
            return

        device = self._get_device_name() or "default speaker"
        answer = QMessageBox.question(
            self,
            "Start calibration?",
            f"Calibration will play test tones through {device} and record with "
            "your microphone. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        signal_type = str(self._signal_combo.currentData() or "pink_noise")
        self._start_btn.setEnabled(False)
        self._recalibrate_btn.setVisible(False)
        self._accept_btn.setVisible(False)
        self._stop_btn.setVisible(True)
        self._progress.setValue(0)

        self._session = CalibrationSession()

        def _worker() -> None:
            assert self._session is not None
            try:
                result = self._session.run(
                    device_name=device,
                    signal_type=signal_type,
                    on_progress=lambda p, msg: self._progress_signal.emit(p, msg),
                    on_mic_state=lambda active: self._mic_signal.emit(active),
                )
                self._finished_signal.emit(result)
            except InterruptedError:
                self._error_signal.emit("Calibration stopped. Raw recordings deleted.")
            except Exception as exc:
                self._error_signal.emit(str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_stop_clicked(self) -> None:
        if self._session is not None:
            self._session.stop()

    def _on_progress(self, value: int, message: str) -> None:
        self._progress.setValue(value)
        self._status_label.setText(message)

    def _on_mic_state(self, active: bool) -> None:
        self._mic_badge.setVisible(active)

    def _on_finished(self, result: CalibrationResult) -> None:
        self._start_btn.setEnabled(True)
        self._stop_btn.setVisible(False)
        self._pending_result = result
        self._chart.set_band_gains(result.curve_31)
        self._summary_label.setText(result.summary)
        self._accept_btn.setVisible(True)
        self._recalibrate_btn.setVisible(True)

    def _on_error(self, message: str) -> None:
        self._start_btn.setEnabled(True)
        self._stop_btn.setVisible(False)
        self._mic_badge.setVisible(False)
        self._status_label.setText(message)

    def _on_accept_clicked(self) -> None:
        if self._pending_result is None:
            return
        self._store.save_calibration(self._pending_result)
        self._accept_btn.setVisible(False)
        self._status_label.setText(
            f"Saved correction curve for {self._pending_result.device_name}."
        )
        self._pending_result = None
