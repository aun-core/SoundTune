# SoundTune Project Log

Running log of all features, fixes, and tests added to `C:\Users\ankur\Downloads\SoundTune`.

---

## 2026-12-25 — Fix: Windows Volume Keys (Fn+F2 / Fn+F3 / Mute) in Direct Engine
- **Updated `soundtune/audio/devices.py`:** Added read-only `get_default_endpoint_volume()` to read Windows' default playback endpoint volume scalar and mute state via `pycaw`.
- **Updated `soundtune/audio/dsp.py` & `soundtune/audio/engine.py`:** Added smooth post-limiter system volume & mute mirroring (`set_system_volume`) polled every 80 ms while Direct Engine is active, so `Fn+F2`, `Fn+F3`, Mute, and the Windows volume slider work even over Virtual Audio Cable (including when EQ is bypassed).
- **Tests:** Added `test_system_volume_and_mute_scale_output_even_in_bypass` in `tests/test_dsp.py`.

---

## 2026-12-25 — Spec v3 Stage 7: Optional Extras
- **Added `soundtune/storage/usage_log.py`:** Local session usage logger (`%APPDATA%\SoundTune\usage_log.json`) with `record_session()`, `summary()`, and `clear()`.
- **Added `soundtune/audio/ambient.py`:** Permission-gated room noise measurement (`measure_ambient_noise`) with immediate raw buffer cleanup.
- **Updated `soundtune/ui/main_window.py`:** Added **A/B** compare toggle (processed vs. original audio), **Room** noise check button with explicit mic approval prompt, and automatic session logging on exit.
- **Tests:** Added `tests/test_stage7.py` (**105 passed**).

---

## 2026-12-25 — Spec v3 Stage 6: Auto Sound
- **Added `soundtune/auto/`:**
  - `classifier.py`: Local audio content classifier (`speech`, `music`, `effects`) using loudness, bass-to-treble ratio, speech-band energy (`300–3500 Hz`), and crest factor (`AS-2`).
  - `target.py`: Reference target selector choosing from enabled imported presets or built-in defaults (`AS-3`).
  - `learning.py`: Optional kept/overridden target preference tracking in `%APPDATA%\SoundTune\auto_learning.json` with `reset()` (`AS-10`).
  - `controller.py`: `target - calibration` EQ computation, `<= 3.0 dB` per-step limit, always-on limiter, steady loudness control, and Manual snapshot save/restore (`AS-4`–`AS-8`).
- **Updated `soundtune/audio/engine.py`:** Added lightweight non-blocking audio buffer tap (`set_tap_enabled`, `get_recent_audio`) for live 1.5 s Auto Sound analysis.
- **Added `soundtune/ui/tab_auto_sound.py` & wired `soundtune/ui/main_window.py`:**
  - Auto Sound tab (off by default; requires device calibration; blocks Calibration while active).
  - Manual tab lock banner (`"Auto Sound is controlling EQ. Turn it off to edit manually."`), 300 ms transition timer, **Use my settings** instant return, and automatic shutoff on output device change (`AS-1`, `AS-8`, `AS-9`, `AS-11`).
- **Tests:** Added `tests/test_auto_sound.py` (**102 passed**).

---

## 2026-12-25 — Spec v3 Stage 5: Presets Library
- **Added `soundtune/presets/`:**
  - `importer.py`: Parses AutoEQ `GraphicEQ:` `.txt`, `ParametricEQ` `.txt`, and `.csv` (`equalization`/`target`/`raw`/`frequency,gain`), resampled onto the 31-band grid (`PR-1`).
  - `library.py`: Persistent `%APPDATA%\SoundTune\presets_library.json` store with metadata, rights confirmation (`PR-6`), enable/disable, and removal — kept separate from Manual profiles (`PR-7`).
- **Added `soundtune/ui/tab_presets.py` & wired `soundtune/ui/main_window.py`:** Import dialog with rights confirmation, curve preview, enable/disable, and remove with confirmation.
- **Tests:** Added `tests/test_presets.py` (**98 passed**), plus verified against real `autoeq.app` `Sennheiser_HD_650_GraphicEq.txt` and `Sennheiser_HD_650_ParametricEq.txt` downloads.

---

## 2026-12-25 — Spec v3 Stage 4: Microphone Calibration
- **Added `soundtune/audio/calibration.py`:** Pink-noise & log-sweep test signals (`CA-3`), quiet-room noise floor check (`CA-2`), 31-band correction curve calculation (`CA-5`), per-device JSON storage in `%APPDATA%\SoundTune\calibrations.json` (`CalibrationStore`), and automatic raw recording cleanup (`CA-6`, `CA-8`).
- **Added `soundtune/ui/tab_calibration.py` & wired `soundtune/ui/main_window.py`:** Approval prompt (`CA-1`), live `"● Microphone in use"` indicator (`CA-4`), progress bar, correction chart review, **Accept & save**, and **Recalibrate** (`CA-7`).
- **Tests:** Added `tests/test_calibration.py` (**93 passed**).

---

## 2026-12-25 — Spec v3 Stage 3: Four-Tab Layout
- **Updated `soundtune/ui/main_window.py`:** Organized main workspace into 4 tabs (`Manual`, `Auto Sound`, `Calibration`, `Presets`) while keeping the top bar and bottom status bar persistent.
- **Tests:** Added `test_four_tabs_navigate_without_changing_manual_settings` in `tests/test_main_window_errors.py` (**87 passed**).

---

## 2026-12-25 — Spec v3 Stage 0: Stability Prerequisite
- **Updated `soundtune/audio/engine.py`:** Wrapped real-time audio callback (`_make_callback`) so any processing error passes `indata` through unchanged and logs once.
- **Tests:** Added `test_100_view_switches_between_10_and_31_bands_during_playback` (`tests/test_dsp.py`) and `test_callback_passes_audio_through_and_logs_once_on_error` (`tests/test_engine.py`) (**86 passed**).

---

## 2026-12-24 — Phase 1 & Phase 2 Baseline (Committed `f02541d`)
- Direct Engine (`sounddevice` + `numpy`/`scipy` `RealtimeDSP`), Equalizer APO config writer, Core Audio playback device picker, 10/31-band precise EQ, bass Low/Mid/High buttons & global hotkeys, system tray, Windows startup, app-based profile switching, per-device memory, Dark/Light/System themes, and 84 unit tests.
