1. README.md
Markdown
# DeskPilot 🚀

**DeskPilot** is a lightweight, Windows-focused AI desktop agent built with Python (PyQt6) and the Gemini API. It combines screen vision, UI automation, background PowerShell execution, headless web browsing, **Tamil & English voice control**, and an **offline wake word (Vosk)** into a single easy-to-install Windows application.

---

## 📥 Download

Download the latest Windows installer from the **Releases** section:
* **[Download DeskPilot v1.0.0 (`DeskPilot_Setup.exe`)](https://github.com/asiasiva/DeskPilot/releases)**

---

## ✨ Key Features

* **Offline Wake Word (`Vosk`)**: Hands-free activation with `"Hey DeskPilot"` — works offline with zero API usage.
* **Dual-Language Voice Control (`EN / தமிழ்`)**: Switch between English (`en-IN`) and Tamil (`ta-IN`) with one click.
* **Hybrid Automation**:
  * **Screen Vision + Visual Highlight**: Transparent always-on-top overlay highlights target clicks.
  * **Background PowerShell**: Fast file/folder management without touching the mouse.
  * **Headless Browser (`Playwright`)**: Silent web search and page reading in the background.
* **Offline Voice Replies (`pyttsx3`)**: Speaks status updates without needing an internet connection.
* **Safety First**:
  * **Action Confirmation**: Prompts before running potentially risky PowerShell commands.
  * **Window Focus Guard**: Pauses if you switch to a different window during an active task.
  * **3-Way Emergency Stop**: Stop anytime via the `🛑` button, `Esc` key, or `"stop"` voice command.
* **Clipboard Q&A (`📋`)**: Instant explanation, debugging, or Tamil translation of copied text.
* **Persistent Settings & History**: Saved safely in `%APPDATA%\DeskPilot\` (`config.json` & `history.json`).
* **System Tray & Auto-Start**: Minimize to tray, toggle with `Ctrl + Space`, and optional Windows startup.

---

## 🚀 Quick Start (Using Installer)

1. Download and run **`DeskPilot_Setup.exe`** from Releases.
2. Launch **DeskPilot** from the Start Menu or Desktop shortcut.
3. On first launch, enter your **Gemini API Key** (get a free key from [Google AI Studio](https://aistudio.google.com/)).
4. Start typing commands, press **🎤 பேசு**, or say **"Hey DeskPilot"**.

---

## ⚙️ Configuration (`config.json`)

Right-click the **DeskPilot** System Tray icon → **`config.json தி`** to customize settings:

``json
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


🛠️ Run From Source (For Developers)
DOS
git clone [https://github.com/asiasiva/DeskPilot.git](https://github.com/asiasiva/DeskPilot.git)
cd DeskPilot
python -m pip install -r requirements.txt
playwright install chromium
For offline wake word support, download vosk-model-small-en-us-0.15, extract it, rename the folder to model, and place it in the project root directory. Then run:

DOS
python deskpilot.py
📦 Build Windows .exe
DOS
python -m PyInstaller --onefile --noconsole --collect-all playwright --collect-all vosk --hidden-import numpy --hidden-import speech_recognition --hidden-import pyaudio --hidden-import keyboard --hidden-import pyttsx3 --exclude-module torch --exclude-module torchvision --exclude-module torchaudio --exclude-module tensorflow --exclude-module tensorboard --exclude-module scipy --exclude-module matplotlib --exclude-module pandas --name "DeskPilot" deskpilot.py
To create the single installer, compile deskpilot_setup.iss using Inno Setup Compiler.

🔒 Security Note
Never commit your config.json or Gemini API key to a public repository. DeskPilot stores user credentials locally inside %APPDATA%\DeskPilot\config.json.

👤 Author
Created by Thangaraj Sivakumar (Siva) — @asiasiva


---

### 2. `requirements.txt`

```text
PyQt6
google-genai
numpy
sounddevice
mss
pyautogui
pyperclip
uiautomation
Pillow
playwright
SpeechRecognition
pyaudio
keyboard
pyttsx3
vosk
pyinstaller
