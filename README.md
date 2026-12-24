# SoundTune

SoundTune is a simple Windows desktop app for tuning your speakers or Bluetooth soundbar (like the Nu Republic Soundbar 20). It gives you an easy EQ, one-click profiles, gentler volume changes, and protection against sudden loud jumps — without changing your Windows system volume.

---

## Features

- **One-click profiles:** Flat, Movie, Music, Night, and Voice
- **Live EQ curve:** Visual response graph (20 Hz – 20 kHz) that moves instantly as you drag sliders
- **Simple sound controls:** Bass, Mid, Treble, Loudness, and Voice clarity
- **Volume comfort:** "Even out volume" leveling and "Prevent sudden jumps" limiter (with threshold & recovery inside **Advanced**)
- **Speaker selector:** Pick your playback device and get a gentle warning if it disconnects
- **On/Off switch:** Pause processing at any time while keeping your settings
- **System tray:** Keep SoundTune available in the tray, with profile and processing controls
- **Windows startup:** Optionally launch SoundTune at sign-in, minimized to the tray
- **App profile switching:** Optionally switch profiles when configured apps produce audio
- **Per-device memory:** Remember the active profile and custom settings separately for each playback device
- **Global hotkeys:** Optionally configure shortcuts to toggle processing and cycle profiles
- **Precise graphic EQ:** 10-band and 31-band views with exact dB values and profile reset
- **Bass controls:** Low, Mid, and High presets plus global 1 dB bass-step hotkeys
- **Movie Night preset:** One-click Night profile with -2 dB loudness
- **Auto-save & recovery:** Changes save automatically; corrupted settings recover cleanly
- **Themes:** Dark, Light, or Follow system

Global hotkeys are optional and disabled by default. The default shortcuts are
`Ctrl+Alt+S` to toggle processing and `Ctrl+Alt+Right` to select the next profile.
If Windows reports a shortcut is already in use, choose a different combination in Settings.

App profile rules are edited in **Settings** as semicolon-separated
`process.exe=Profile` entries (for example, `spotify.exe=Music; vlc.exe=Movie`).
The first matching rule wins while that app has an active audio session; when no
configured app is playing, SoundTune restores the profile that was active before switching.
Per-device memory is keyed by Windows playback endpoint ID, so similarly named devices
can keep separate profiles and EQ adjustments.

---

## Setup Guide (Step by Step)

### 1. Install Python 3.11 or newer

1. Download Python from [https://www.python.org/downloads/windows/](https://www.python.org/downloads/windows/).
2. Run the installer and **check "Add Python to PATH"** before clicking Install.

### 2. Install VB-Audio Virtual Cable for Direct Engine

The Direct Engine captures source audio from Line 1 and sends processed sound to the physical output selected in SoundTune.

1. Install [VB-Audio Virtual Cable](https://vb-audio.com/Cable/).
2. Set Windows or the app's playback output to **Line 1 (Virtual Audio Cable)**.
3. In SoundTune, select the physical speaker or headphones as the output. Do not select Line 1 in SoundTune.

### 3. Optional: install Equalizer APO

Equalizer APO is only needed if you choose **Equalizer APO (System-wide)** in SoundTune's settings. Install it from [SourceForge](https://sourceforge.net/projects/equalizerapo/), enable the desired device in its Configurator, and restart Windows if prompted. Direct Engine does not require Equalizer APO.

### 4. Install SoundTune's Python dependencies

Open PowerShell or Command Prompt inside the `SoundTune` folder and run:

```powershell
pip install -r requirements.txt
```

### 5. Run SoundTune

```powershell
python main.py
```

### 6. Run the automated tests

```powershell
pytest
```

---

## Troubleshooting

- **I don't hear any change when moving sliders:**
  1. Make sure SoundTune's top toggle says **ON**.
  2. Confirm the right speaker is selected in the dropdown at the top.
  3. Open Equalizer APO's **Configurator**, verify your speaker is checked, and restart Windows.
- **Optional Equalizer APO mode cannot find its configuration:**
  - If Equalizer APO is installed in a custom folder, open **Settings → Advanced** and browse to its `config.txt` file. Direct Engine mode does not require Equalizer APO.
- **SoundTune cannot update Equalizer APO:**
  - Use **Restart as administrator** in the warning banner and approve the Windows prompt.
  - Alternatively, use **Settings → Advanced** to select a writable Equalizer APO `config.txt`; ensure Equalizer APO is configured to load that file and its `soundtune.txt` include.
- **Direct Engine cannot find the Virtual Audio Cable:**
  - Install [VB-Audio Virtual Cable](https://vb-audio.com/Cable/), then click **Check again** in SoundTune.
- **My Bluetooth soundbar disconnected:**
  - SoundTune keeps your settings and shows a warning banner until the speaker reconnects. Click **Refresh** if needed.
- **Something went wrong and I want to see the log:**
  - Open **Settings → Advanced → Open error log** to view `%APPDATA%\SoundTune\soundtune.log`.
- **I want to start over:**
  - Open **Settings → Reset all settings** to restore factory defaults.
