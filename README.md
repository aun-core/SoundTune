# SoundTune

SoundTune is a simple Windows desktop app for tuning your speakers or Bluetooth soundbar (like the Nu Republic Soundbar 20). It gives you an easy EQ, one-click profiles, gentler volume changes, and protection against sudden loud jumps — without changing your Windows system volume.

---

## Features (Phase 1)

- **One-click profiles:** Flat, Movie, Music, Night, and Voice
- **Live EQ curve:** Visual response graph (20 Hz – 20 kHz) that moves instantly as you drag sliders
- **Simple sound controls:** Bass, Mid, Treble, Loudness, and Voice clarity
- **Volume comfort:** "Even out volume" leveling and "Prevent sudden jumps" limiter (with threshold & recovery inside **Advanced**)
- **Speaker selector:** Pick your playback device and get a gentle warning if it disconnects
- **On/Off switch:** Pause processing at any time while keeping your settings
- **Auto-save & recovery:** Changes save automatically; corrupted settings recover cleanly
- **Themes:** Dark, Light, or Follow system

---

## Setup Guide (Step by Step)

### 1. Install Python 3.11 or newer

1. Download Python from [https://www.python.org/downloads/windows/](https://www.python.org/downloads/windows/).
2. Run the installer and **check "Add Python to PATH"** before clicking Install.

### 2. Install Equalizer APO

SoundTune uses **Equalizer APO** behind the scenes to apply your sound changes smoothly with low delay.

1. Download Equalizer APO from [https://sourceforge.net/projects/equalizerapo/](https://sourceforge.net/projects/equalizerapo/).
2. Run the installer.
3. When the **Configurator** window opens, check the box next to your **Bluetooth soundbar / speakers** (for example, *Nu Republic Soundbar 20*).
4. Click **OK** and **restart your computer** once so Windows loads the audio driver.

> If you open SoundTune before installing Equalizer APO, it will show a helpful banner with a download link and a **Check again** button.

### 3. Install SoundTune's Python dependencies

Open PowerShell or Command Prompt inside the `SoundTune` folder and run:

```powershell
pip install -r requirements.txt
```

### 4. Run SoundTune

```powershell
python main.py
```

### 5. Run the automated tests

```powershell
pytest
```

---

## Troubleshooting

- **I don't hear any change when moving sliders:**
  1. Make sure SoundTune's top toggle says **ON**.
  2. Confirm the right speaker is selected in the dropdown at the top.
  3. Open Equalizer APO's **Configurator**, verify your speaker is checked, and restart Windows.
- **"Equalizer APO is needed" banner stays visible:**
  - If Equalizer APO is installed in a custom folder, open **Settings → Advanced** and browse to your `config.txt` file.
- **My Bluetooth soundbar disconnected:**
  - SoundTune keeps your settings and shows a warning banner until the speaker reconnects. Click **Refresh** if needed.
- **Something went wrong and I want to see the log:**
  - Open **Settings → Advanced → Open error log** to view `%APPDATA%\SoundTune\soundtune.log`.
- **I want to start over:**
  - Open **Settings → Reset all settings** to restore factory defaults.
