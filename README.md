🚀 DeskPilot
A Windows AI desktop agent you can talk to — in Tamil or English
Offline wake word · Screen vision · PowerShell automation · Headless browsing

[Release](https://github.com/Asiasiva/Deskpilot/releases)
[License](LICENSE)
[Platform](#-download)
[Python](#-run-from-source)

⬇️ Download DeskPilot · Features · Quick Start · Configuration · Build from Source


DeskPilot is a lightweight, Windows-focused AI desktop agent built with Python (PyQt6) and the Gemini API. Say "Hey DeskPilot", speak in Tamil or English, and let it see your screen, run PowerShell in the background, and browse the web headlessly — all from one easy-to-install Windows app.

A free, open-source alternative in the spirit of Freefall / Skydive, built for Tamil and English voice control.

✨ Features
Feature	What it does
🎙️ Offline wake word	Hands-free activation with "Hey DeskPilot" using Vosk — works offline, zero API usage
🗣️ Tamil & English voice	Switch between English (en-IN) and Tamil (ta-IN) with one click
👁️ Screen vision	Sees your screen and highlights target clicks with a transparent, always-on-top overlay
⚡ Background PowerShell	Fast file and folder management without touching the mouse
🌐 Headless browser	Silent web search and page reading in the background with Playwright
🔊 Offline voice replies	Speaks status updates with pyttsx3 — no internet needed
📋 Clipboard Q&A	Instant explanation, debugging, or Tamil translation of copied text
🖥️ System tray	Minimize to tray, toggle with Ctrl + Space, optional Windows auto-start
💾 Persistent settings	Config and history saved in %APPDATA%\DeskPilot\
🛡️ Safety first
DeskPilot can control your desktop, so it is built to stay under your control:

Action confirmation — prompts before running potentially risky PowerShell commands
Window focus guard — pauses if you switch to a different window during an active task
3-way emergency stop — stop anytime with the 🛑 button, the Esc key, or by saying "stop"
📥 Download
Download the latest Windows installer from Releases:

DeskPilot_Setup.exe — run it, then launch DeskPilot from the Start Menu or Desktop shortcut.

🚀 Quick start
Download and run DeskPilot_Setup.exe from Releases.
Launch DeskPilot from the Start Menu or Desktop shortcut.
On first launch, enter your Gemini API key — get a free key from Google AI Studio.
Start typing commands, press 🎤 பேசு, or just say "Hey DeskPilot".
⚙️ Configuration
Right-click the DeskPilot system tray icon and open config.json to customize settings. The file lives at %APPDATA%\DeskPilot\config.json.

{
  "api_key": "YOUR_GEMINI_API_KEY",
  "model_name": "gemini-3.5-flash-lite",
  "max_steps": 20,
  "voice_lang": "en-IN",
  "wake_word_enabled": true,
  "wake_words": ["desk pilot", "deskpilot", "hey desk pilot", "hey deskpilot"],
  "tts_enabled": true,
  "tts_rate": 165,
  "stop_hotkey": "esc",
  "toggle_hotkey": "ctrl+space",
  "confirm_dangerous_actions": true,
  "start_minimized": false,
  "high_res_keywords": ["photoshop", "indesign", "illustrator", "corel", "premiere", "blender", "figma", "autocad", "excel"]
}
Key	Description
api_key	Your Gemini API key
model_name	Gemini model to use
max_steps	Maximum steps per task
voice_lang	en-IN for English, ta-IN for Tamil
wake_word_enabled	Turn the offline wake word on or off
wake_words	Phrases that activate DeskPilot
tts_enabled / tts_rate	Voice replies on/off and speaking speed
stop_hotkey	Emergency stop key
toggle_hotkey	Show/hide DeskPilot
confirm_dangerous_actions	Ask before risky PowerShell commands
start_minimized	Start minimized to the system tray
high_res_keywords	Apps that trigger high-resolution screen capture
🔒 Security note: Never commit your config.json or Gemini API key to a public repository. DeskPilot stores credentials locally in %APPDATA%\DeskPilot\config.json.

🛠️ Run from source
git clone https://github.com/Asiasiva/DeskPilot.git
cd DeskPilot
python -m pip install -r requirements.txt
playwright install chromium
For offline wake word support, download vosk-model-small-en-us-0.15, extract it, rename the folder to model, and place it in the project root. Then run:

python deskpilot.py
📦 Build Windows .exe
python -m PyInstaller --onefile --noconsole --collect-all playwright --collect-all vosk --hidden-import numpy --hidden-import speech_recognition --hidden-import pyaudio --hidden-import keyboard --hidden-import pyttsx3 --exclude-module torch --exclude-module torchvision --exclude-module torchaudio --exclude-module tensorflow --exclude-module tensorboard --exclude-module scipy --exclude-module matplotlib --exclude-module pandas --name "DeskPilot" deskpilot.py
To create the single-file installer, compile skydive_setup.iss with the Inno Setup Compiler.

🤝 Contributing
Issues and pull requests are welcome. If you find a bug or have a feature idea, please open an issue.

📄 License
Released under the Apache License 2.0.

👤 Author
Created by Thangaraj Sivakumar (Siva) — @asiasiva

☕ Buy me a coffee
