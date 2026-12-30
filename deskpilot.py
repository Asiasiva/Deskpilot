import sys
import io
import os
import time
import glob
import json
import winreg
import threading
import subprocess
import webbrowser
import urllib.parse
import numpy as np
import sounddevice as sd
import wave
import mss
import pyautogui
import pyperclip
import uiautomation as auto
from PIL import Image
from PyQt6.QtWidgets import (
    QApplication, QWidget, QLineEdit, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QInputDialog, QMessageBox, QSystemTrayIcon,
    QMenu, QDialog, QTextEdit, QCheckBox
)
from PyQt6.QtCore import Qt, pyqtSignal, QObject, QTimer
from PyQt6.QtGui import QPainter, QPen, QColor, QFont, QIcon, QPixmap, QAction
from google import genai
from google.genai import types

# Zero API Limit Free Voice Recognition
try:
    import speech_recognition as sr
except ImportError:
    sr = None

# Optional Offline Wake Word (Vosk)
try:
    from vosk import Model as VoskModel, KaldiRecognizer
except ImportError:
    VoskModel = None
    KaldiRecognizer = None

# Optional Global Hotkey (Esc & Ctrl+Space)
try:
    import keyboard
except ImportError:
    keyboard = None

# Optional Offline Text-to-Speech (TTS)
try:
    import pyttsx3
except ImportError:
    pyttsx3 = None

# ==========================================
# 1. Config (%APPDATA%\DeskPilot), History & Defaults
# ==========================================
APP_NAME = "DeskPilot"
APP_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
USER_DATA_DIR = os.path.join(os.environ.get("APPDATA", APP_DIR), APP_NAME)
os.makedirs(USER_DATA_DIR, exist_ok=True)

CONFIG_FILE = os.path.join(USER_DATA_DIR, "config.json")
HISTORY_FILE = os.path.join(USER_DATA_DIR, "history.json")
VOSK_MODEL_DIR = os.path.join(APP_DIR, "model")

DEFAULT_CONFIG = {
    "api_key": "",
    "model_name": "gemini-3.5-flash-lite",
    "max_steps": 20,
    "voice_lang": "en-IN",
    "wake_word_enabled": True,
    "wake_words": ["desk pilot", "deskpilot", "hey desk pilot", "hey deskpilot"],
    "tts_enabled": True,
    "tts_rate": 165,
    "stop_hotkey": "esc",
    "toggle_hotkey": "ctrl+space",
    "confirm_dangerous_actions": True,
    "start_minimized": False,
    "high_res_keywords": ["photoshop", "indesign", "illustrator", "corel", "premiere", "blender", "figma", "autocad", "excel"],
}

def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    cfg.update(data)
        except Exception:
            pass
    return cfg

def save_config(cfg: dict):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[Config சேமிப்பு பிழை]: {e}", flush=True)

CONFIG = load_config()
MODEL_NAME = CONFIG.get("model_name", "gemini-3.5-flash-lite")
MAX_STEPS = int(CONFIG.get("max_steps", 20))
VOICE_LANG = CONFIG.get("voice_lang", "en-IN")
WAKE_ENABLED = bool(CONFIG.get("wake_word_enabled", True))
WAKE_WORDS = [w.lower().strip() for w in CONFIG.get("wake_words", DEFAULT_CONFIG["wake_words"]) if w.strip()]
TTS_ENABLED = bool(CONFIG.get("tts_enabled", True))
TTS_RATE = int(CONFIG.get("tts_rate", 165))
STOP_HOTKEY = CONFIG.get("stop_hotkey", "esc")
TOGGLE_HOTKEY = CONFIG.get("toggle_hotkey", "ctrl+space")
CONFIRM_DANGEROUS = bool(CONFIG.get("confirm_dangerous_actions", True))
START_MINIMIZED = bool(CONFIG.get("start_minimized", False))
HIGH_RES_KEYWORDS = [k.lower().strip() for k in CONFIG.get("high_res_keywords", DEFAULT_CONFIG["high_res_keywords"])]

client = None
STOP_EVENT = threading.Event()
DANGEROUS_KEYWORDS = ["remove-item", "del ", "rmdir", "format ", "shutdown", "restart-computer", "taskkill"]

def is_autostart_enabled():
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ)
        winreg.QueryValueEx(key, APP_NAME)
        winreg.CloseKey(key)
        return True
    except Exception:
        return False

def set_autostart(enable: bool):
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
        if enable:
            exe_path = sys.executable if getattr(sys, 'frozen', False) else f'"{sys.executable}" "{os.path.abspath(__file__)}"'
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, exe_path)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
        return True
    except Exception as e:
        print(f"[Auto-Start பிழை]: {e}", flush=True)
        return False

def speak_async(text: str):
    if not TTS_ENABLED or pyttsx3 is None or not text:
        return
    def _run():
        try:
            engine = pyttsx3.init()
            engine.setProperty("rate", TTS_RATE)
            engine.say(text)
            engine.runAndWait()
        except Exception:
            pass
    threading.Thread(target=_run, daemon=True).start()

def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []

def save_history(cmd: str):
    hist = load_history()
    if cmd and (not hist or hist[-1] != cmd):
        hist.append(cmd)
        hist = hist[-50:]
        try:
            with open(HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump(hist, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

def trigger_stop(reason="பயனரால் நிறுத்தப்பட்டது"):
    STOP_EVENT.set()
    bus.update_status.emit(f"🛑 {reason}")
    speak_async("Stopped")

def validate_api_key(key: str):
    try:
        test_client = genai.Client(api_key=key)
        test_client.models.generate_content(model=MODEL_NAME, contents="hi")
        return True, test_client, ""
    except Exception as e:
        return False, None, str(e)

def load_or_ask_api_key(parent=None, force_ask=False):
    global client, CONFIG
    api_key = CONFIG.get("api_key", "").strip()

    if api_key and not force_ask:
        client = genai.Client(api_key=api_key)
        return api_key

    while True:
        dlg = QInputDialog(parent)
        dlg.setWindowTitle(f"{APP_NAME} - Gemini API Key அமைப்பு")
        dlg.setLabelText(
            "உங்கள் Gemini API Key-ஐ உள்ளிடவும் (Google AI Studio):\n"
            f"(சரிபார்க்கப்பட்டு %APPDATA%\\{APP_NAME}\\config.json கோப்பில் சேமிக்கப்படும்)"
        )
        dlg.setTextEchoMode(QLineEdit.EchoMode.Normal)
        dlg.setWindowFlags(dlg.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        dlg.resize(480, 145)
        dlg.raise_()
        dlg.activateWindow()

        if dlg.exec() != QInputDialog.DialogCode.Accepted:
            if force_ask and client is not None:
                return None
            QMessageBox.warning(parent, "API Key தேவை", "API Key இல்லாமல் ஆப்பை இயக்க முடியாது. ஆப் மூடப்படுகிறது.")
            sys.exit(0)

        entered_key = dlg.textValue().strip().replace(" ", "").replace("\n", "").replace("\r", "")
        if not entered_key:
            QMessageBox.warning(parent, "காலியான Key", "தயவுசெய்து சரியான Gemini API Key-ஐ உள்ளிடவும்.")
            continue

        ok, new_client, err = validate_api_key(entered_key)
        if ok:
            CONFIG["api_key"] = entered_key
            save_config(CONFIG)
            client = new_client
            if force_ask:
                bus.update_status.emit("✅ புதிய API Key சரிபார்க்கப்பட்டு சேமிக்கப்பட்டது!")
                speak_async("API key saved")
            return entered_key
        else:
            QMessageBox.critical(
                parent,
                "தவறான API Key (401)",
                f"இந்த API Key வேலை செய்யவில்லை:\n{err[:160]}\n\nசரியான Key-ஐ மீண்டும் உள்ளிடவும்."
            )

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.04

class SignalBus(QObject):
    draw_highlight = pyqtSignal(int, int, str)
    clear_highlight = pyqtSignal()
    update_status = pyqtSignal(str)
    set_mic_state = pyqtSignal(bool)
    show_popup = pyqtSignal(str, str)
    toggle_bar = pyqtSignal()
    wake_triggered = pyqtSignal()
    confirm_action = pyqtSignal(str, object, list)

bus = SignalBus()

# ==========================================
# 2. Universal App Auto-Discovery & Session Lock
# ==========================================
INSTALLED_APPS = {}
CURRENT_APP = None

def scan_installed_apps():
    global INSTALLED_APPS
    paths = [
        os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs"),
        os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
    ]
    apps = {}
    for base in paths:
        if not os.path.exists(base):
            continue
        for lnk in glob.glob(os.path.join(base, "**", "*.lnk"), recursive=True):
            name = os.path.splitext(os.path.basename(lnk))[0].lower()
            if name not in apps:
                apps[name] = lnk
    INSTALLED_APPS = apps
    print(f"[*] {len(INSTALLED_APPS)} software-கள் தானாகக் கண்டறியப்பட்டன.", flush=True)

def launch_any_app(app_query):
    q = app_query.lower().strip()
    for name, lnk_path in INSTALLED_APPS.items():
        if q == name or q in name:
            os.startfile(lnk_path)
            return True
    try:
        subprocess.Popen(["cmd", "/c", "start", "", q], shell=True)
        return True
    except Exception:
        return False

def is_target_window_active():
    if not CURRENT_APP:
        return True
    try:
        win = auto.GetForegroundControl()
        if not win:
            return True
        active_title = (win.Name or "").lower()
        if APP_NAME.lower() in active_title:
            return True
        return CURRENT_APP.lower() in active_title
    except Exception:
        return True

def ask_user_confirmation_sync(message: str) -> bool:
    ev = threading.Event()
    res_holder = [False]
    bus.confirm_action.emit(message, ev, res_holder)
    ev.wait(timeout=30)
    return res_holder[0]

# ==========================================
# 3. Background File / Folder / PowerShell Tool
# ==========================================
RUN_LOCAL_COMMAND_DECL = types.FunctionDeclaration(
    name="run_local_command",
    description=(
        "Execute a Windows PowerShell command in the background for fast file/folder search, "
        "creating directories, copying/moving files, renaming, or reading text without clicking UI. "
        "Prefer Copy-Item over destructive commands. Avoid permanent deletion unless explicitly asked."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "command": types.Schema(
                type=types.Type.STRING,
                description="The Windows PowerShell command to run."
            )
        },
        required=["command"],
    ),
)

def execute_local_command(command):
    low_cmd = command.lower()
    blocked = ["format ", "remove-item -recurse -force c:\\", "del /s /q c:\\"]
    if any(b in low_cmd for b in blocked):
        return {"status": "error", "output": "Blocked potentially destructive system command for safety."}

    if CONFIRM_DANGEROUS and any(k in low_cmd for k in DANGEROUS_KEYWORDS):
        approved = ask_user_confirmation_sync(
            f"இந்த PowerShell கட்டளையை இயக்க அனுமதிக்கிறீர்களா?\n\n{command}"
        )
        if not approved:
            return {"status": "cancelled", "output": "User denied this risky command."}

    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=25,
            encoding="utf-8",
            errors="replace",
        )
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        combined = f"{out}\n{err}".strip()
        if len(combined) > 3000:
            combined = combined[:3000] + "\n...[truncated]"
        if proc.returncode == 0:
            return {"status": "success", "output": combined or "Command completed successfully."}
        return {"status": "error", "output": combined or f"Exit code {proc.returncode}"}
    except subprocess.TimeoutExpired:
        return {"status": "error", "output": "Command timed out after 25 seconds."}
    except Exception as e:
        return {"status": "error", "output": str(e)}

# ==========================================
# 4. Playwright Chromium Auto-Installer & Headless Web Tool
# ==========================================
def ensure_playwright_chromium():
    try:
        pw_path = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright")
        if os.path.exists(pw_path):
            for folder in os.listdir(pw_path):
                if folder.startswith("chromium"):
                    return True

        bus.update_status.emit("⏳ முதல்முறை அமைப்பு: Background Web (Chromium) download ஆகிறது...")

        from playwright._impl._driver import compute_driver_executable, get_driver_env
        driver_executable, driver_cli = compute_driver_executable()
        env = get_driver_env()

        startupinfo = None
        if os.name == "nt":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

        subprocess.run(
            [str(driver_executable), str(driver_cli), "install", "chromium"],
            env=env,
            startupinfo=startupinfo,
            check=True
        )
        bus.update_status.emit("✅ தயார்! Background Web (Chromium) வெற்றிகரமாக install ஆனது.")
        return True
    except Exception as e:
        print(f"[Playwright Auto-Install பிழை]: {e}", flush=True)
        bus.update_status.emit("⚠️ Chromium install தோல்வி (இணைய இணைப்பைச் சரிபார்க்கவும்)")
        return False

RUN_BACKGROUND_WEB_DECL = types.FunctionDeclaration(
    name="run_background_web",
    description=(
        "Browse the web in the background (headless Chromium) without touching the user's mouse, "
        "keyboard, or visible browser windows. Use this to fetch page text, search DuckDuckGo/Google, "
        "read documentation, or extract information from a URL silently."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "url": types.Schema(
                type=types.Type.STRING,
                description="Full URL to open (e.g., https://example.com). Leave empty if using search_query."
            ),
            "search_query": types.Schema(
                type=types.Type.STRING,
                description="Search query to run silently in the background if no specific URL is provided."
            ),
        },
    ),
)

def execute_background_web(url="", search_query=""):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"status": "error", "output": "Playwright is not installed."}

    target_url = (url or "").strip()
    if not target_url and search_query:
        target_url = f"https://duckduckgo.com/html/?q={urllib.parse.quote(search_query.strip())}"

    if not target_url:
        return {"status": "error", "output": "Provide either url or search_query."}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(target_url, timeout=20000, wait_until="domcontentloaded")
            page.wait_for_timeout(1200)
            title = page.title()
            text = page.inner_text("body")
            browser.close()

        clean_text = "\n".join([line.strip() for line in text.splitlines() if line.strip()])
        if len(clean_text) > 3500:
            clean_text = clean_text[:3500] + "\n...[truncated]"
        return {"status": "success", "title": title, "url": target_url, "output": clean_text}
    except Exception as e:
        return {"status": "error", "output": f"Background web error: {str(e)}"}

# ==========================================
# 5. Offline Wake Word Engine (Vosk)
# ==========================================
def start_offline_wake_word_loop(bar_ref):
    if VoskModel is None or not os.path.exists(VOSK_MODEL_DIR):
        print("[Wake Word]: 'vosk' அல்லது 'model' ஃபோல்டர் இல்லை. கைமுறை Voice மட்டும் இயங்கும்.", flush=True)
        return

    try:
        model = VoskModel(VOSK_MODEL_DIR)
        rec = KaldiRecognizer(model, 16000)
        bus.update_status.emit(f"👂 Offline Wake Word தயார்! '{WAKE_WORDS[0]}' எனக் கூப்பிடலாம்")

        def callback(indata, frames, time_info, status):
            if not WAKE_ENABLED or bar_ref.is_recording:
                return
            if rec.AcceptWaveform(bytes(indata)):
                result = json.loads(rec.Result())
                text = (result.get("text") or "").lower().strip()
                if any(w in text for w in WAKE_WORDS):
                    print(f"[Offline Wake Word கேட்டது]: {text}", flush=True)
                    bus.wake_triggered.emit()

        with sd.RawInputStream(samplerate=16000, blocksize=8000, dtype='int16', channels=1, callback=callback):
            while True:
                time.sleep(0.2)
    except Exception as e:
        print(f"[Offline Wake Word பிழை]: {e}", flush=True)

# ==========================================
# 6. Universal UI Automation & Clipboard Q&A
# ==========================================
def get_active_ui_elements(max_items=40):
    elements = []
    try:
        win = auto.GetForegroundControl()
        if not win:
            return []
        for ctrl, depth in auto.WalkControl(win, maxDepth=4):
            if len(elements) >= max_items:
                break
            ctype = ctrl.ControlTypeName
            name = (ctrl.Name or "").strip()
            if ctype in ["ButtonControl", "EditControl", "TabItemControl", "MenuItemControl", "HyperlinkControl"] and name:
                rect = ctrl.BoundingRectangle
                if rect.width() > 0 and rect.height() > 0:
                    cx = (rect.left + rect.right) // 2
                    cy = (rect.top + rect.bottom) // 2
                    elements.append({"type": ctype.replace("Control", ""), "name": name[:40], "x": cx, "y": cy})
    except Exception:
        pass
    return elements

def run_clipboard_qa():
    text = (pyperclip.paste() or "").strip()
    if not text:
        bus.update_status.emit("⚠️ Clipboard காலியாக உள்ளது! முதலில் ஏதேனும் text-ஐ Copy செய்யவும்.")
        return
    bus.update_status.emit("⏳ Clipboard ஆய்வு செய்யப்படுகிறது...")
    try:
        resp = client.models.generate_content(
            model=MODEL_NAME,
            contents=f"Explain, fix, or translate this text clearly in Tamil (keep technical terms in English):\n\n{text[:3000]}"
        )
        ans = (resp.text or "").strip()
        bus.show_popup.emit(f"{APP_NAME} - Clipboard / Q&A பதில்", ans or "பதில் கிடைக்கவில்லை.")
        bus.update_status.emit("✅ Clipboard Q&A முடிந்தது!")
    except Exception as e:
        bus.update_status.emit(f"Q&A பிழை: {str(e)[:35]}")

# ==========================================
# 7. Transparent Overlay
# ==========================================
class OverlayWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setGeometry(QApplication.primaryScreen().geometry())
        self.target_x = None
        self.target_y = None
        self.label_text = ""

        bus.draw_highlight.connect(self.set_highlight)
        bus.clear_highlight.connect(self.clear)

    def set_highlight(self, x, y, text):
        self.target_x = x
        self.target_y = y
        self.label_text = text
        self.update()
        QTimer.singleShot(1800, self.clear)

    def clear(self):
        self.target_x = None
        self.target_y = None
        self.label_text = ""
        self.update()

    def paintEvent(self, event):
        if self.target_x is not None and self.target_y is not None:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(0, 200, 255, 230), 4))
            p.drawEllipse(self.target_x - 28, self.target_y - 28, 56, 56)
            if self.label_text:
                p.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
                p.setBrush(QColor(15, 23, 42, 210))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(self.target_x + 34, self.target_y - 18, 240, 32, 6, 6)
                p.setPen(QColor(255, 255, 255))
                p.drawText(self.target_x + 44, self.target_y + 3, self.label_text)

# ==========================================
# 8. Always-On-Top Floating Bar
# ==========================================
class HistoryLineEdit(QLineEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.hist_index = -1

    def keyPressEvent(self, event):
        hist = load_history()
        if event.key() == Qt.Key.Key_Up and hist:
            if self.hist_index < len(hist) - 1:
                self.hist_index += 1
            self.setText(hist[-(self.hist_index + 1)])
            return
        elif event.key() == Qt.Key.Key_Down and hist:
            if self.hist_index > 0:
                self.hist_index -= 1
                self.setText(hist[-(self.hist_index + 1)])
            else:
                self.hist_index = -1
                self.clear()
            return
        super().keyPressEvent(event)

class ControlBar(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle(f"{APP_NAME} - Universal AI Agent")
        self.setGeometry(40, 40, 720, 140)

        self.keep_top_timer = QTimer(self)
        self.keep_top_timer.timeout.connect(self.keep_on_top)
        self.keep_top_timer.start(1500)

        self.is_recording = False
        self.sample_rate = 16000

        main_layout = QVBoxLayout()

        self.status_label = QLabel(f"தயார்! டைப் / 🎤 பேசு / 'Hey DeskPilot' (மறைக்க: {TOGGLE_HOTKEY} | நிறுத்த: {STOP_HOTKEY})")
        self.status_label.setStyleSheet("color: #38bdf8; font-weight: bold;")
        main_layout.addWidget(self.status_label)

        row = QHBoxLayout()
        self.input_box = HistoryLineEdit()
        self.input_box.setPlaceholderText("எ.கா: open chrome -> ↑ பழைய கட்டளைகள்")
        self.input_box.returnPressed.connect(self.start_text_task)

        self.lang_btn = QPushButton("தமிழ்" if VOICE_LANG == "ta-IN" else "EN")
        self.lang_btn.setToolTip("குரல் மொழி: EN (en-IN) ↔ தமிழ் (ta-IN)")
        self.lang_btn.setFixedWidth(52)
        self.lang_btn.setStyleSheet("background:#0f766e; color:white; font-weight:bold; padding:6px; border-radius:4px;")
        self.lang_btn.clicked.connect(self.toggle_language)

        self.qa_btn = QPushButton("📋")
        self.qa_btn.setToolTip("Clipboard text-ஐப் படித்து விளக்கம் / மொழிபெயர்ப்பு")
        self.qa_btn.setFixedWidth(40)
        self.qa_btn.setStyleSheet("background:#4338ca; color:white; font-weight:bold; padding:6px; border-radius:4px;")
        self.qa_btn.clicked.connect(lambda: threading.Thread(target=run_clipboard_qa, daemon=True).start())

        self.mic_btn = QPushButton("🎤 பேசு")
        self.mic_btn.setFixedWidth(88)
        self.mic_btn.setStyleSheet("background:#0284c7; color:white; font-weight:bold; padding:6px; border-radius:4px;")
        self.mic_btn.clicked.connect(self.toggle_voice)

        self.stop_btn = QPushButton("🛑")
        self.stop_btn.setToolTip(f"நடக்கும் பணியை உடனே நிறுத்த ({STOP_HOTKEY})")
        self.stop_btn.setFixedWidth(40)
        self.stop_btn.setStyleSheet("background:#b91c1c; color:white; font-weight:bold; padding:6px; border-radius:4px;")
        self.stop_btn.clicked.connect(lambda: trigger_stop("STOP பட்டன் மூலம் நிறுத்தப்பட்டது"))

        self.key_btn = QPushButton("🔑")
        self.key_btn.setToolTip("Gemini API Key-ஐ மாற்ற")
        self.key_btn.setFixedWidth(40)
        self.key_btn.setStyleSheet("background:#334155; color:white; font-weight:bold; padding:6px; border-radius:4px;")
        self.key_btn.clicked.connect(lambda: load_or_ask_api_key(self, force_ask=True))

        self.tray_btn = QPushButton("—")
        self.tray_btn.setToolTip(f"System Tray-இல் மறைக்க ({TOGGLE_HOTKEY})")
        self.tray_btn.setFixedWidth(36)
        self.tray_btn.setStyleSheet("background:#475569; color:white; font-weight:bold; padding:6px; border-radius:4px;")
        self.tray_btn.clicked.connect(self.hide_to_tray)

        row.addWidget(self.input_box)
        row.addWidget(self.lang_btn)
        row.addWidget(self.qa_btn)
        row.addWidget(self.mic_btn)
        row.addWidget(self.stop_btn)
        row.addWidget(self.key_btn)
        row.addWidget(self.tray_btn)
        main_layout.addLayout(row)

        opt_row = QHBoxLayout()
        self.autostart_cb = QCheckBox("Windows ஆன் ஆகும்போது தானாகத் தொடங்கு (Auto-Start)")
        self.autostart_cb.setChecked(is_autostart_enabled())
        self.autostart_cb.stateChanged.connect(lambda s: set_autostart(s == Qt.CheckState.Checked.value))

        self.wake_cb = QCheckBox("Offline Wake Word ('Hey DeskPilot')")
        self.wake_cb.setChecked(WAKE_ENABLED)
        self.wake_cb.stateChanged.connect(self.toggle_wake_word)

        opt_row.addWidget(self.autostart_cb)
        opt_row.addWidget(self.wake_cb)
        main_layout.addLayout(opt_row)

        self.setLayout(main_layout)
        self.setup_tray()

        bus.update_status.connect(self.status_label.setText)
        bus.set_mic_state.connect(self.update_mic_ui)
        bus.show_popup.connect(self.show_qa_popup)
        bus.toggle_bar.connect(self.toggle_visibility)
        bus.wake_triggered.connect(self.on_wake_word)
        bus.confirm_action.connect(self.handle_confirm_dialog)

    def toggle_wake_word(self, state):
        global WAKE_ENABLED, CONFIG
        WAKE_ENABLED = (state == Qt.CheckState.Checked.value)
        CONFIG["wake_word_enabled"] = WAKE_ENABLED
        save_config(CONFIG)
        bus.update_status.emit("👂 Wake Word: ON" if WAKE_ENABLED else "🔇 Wake Word: OFF")

    def on_wake_word(self):
        self.show_and_focus()
        speak_async("Yes, listening")
        if not self.is_recording:
            self.toggle_voice()

    def setup_tray(self):
        pix = QPixmap(32, 32)
        pix.fill(QColor("#0284c7"))
        self.tray = QSystemTrayIcon(QIcon(pix), self)
        menu = QMenu()
        show_act = QAction(f"காட்டு ({TOGGLE_HOTKEY})", self)
        show_act.triggered.connect(self.show_and_focus)
        cfg_act = QAction("config.json திற", self)
        cfg_act.triggered.connect(lambda: os.startfile(CONFIG_FILE))
        quit_act = QAction("வெளியேறு", self)
        quit_act.triggered.connect(QApplication.quit)
        menu.addAction(show_act)
        menu.addAction(cfg_act)
        menu.addAction(quit_act)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.show_and_focus() if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        self.tray.setToolTip(f"{APP_NAME} ({TOGGLE_HOTKEY})")
        self.tray.show()

    def hide_to_tray(self):
        self.hide()
        self.tray.showMessage(APP_NAME, f"பின்னணியில் இயங்குகிறது. 'Hey DeskPilot' அல்லது {TOGGLE_HOTKEY}.", QSystemTrayIcon.MessageIcon.Information, 1500)

    def show_and_focus(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.input_box.setFocus()

    def toggle_visibility(self):
        if self.isVisible():
            self.hide()
        else:
            self.show_and_focus()

    def toggle_language(self):
        global VOICE_LANG, CONFIG
        if VOICE_LANG == "en-IN":
            VOICE_LANG = "ta-IN"
            self.lang_btn.setText("தமிழ்")
            bus.update_status.emit("🌐 குரல் மொழி: தமிழ் (ta-IN)")
            speak_async("Tamil mode")
        else:
            VOICE_LANG = "en-IN"
            self.lang_btn.setText("EN")
            bus.update_status.emit("🌐 குரல் மொழி: English (en-IN)")
            speak_async("English mode")
        CONFIG["voice_lang"] = VOICE_LANG
        save_config(CONFIG)

    def show_qa_popup(self, title, content):
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.setWindowFlags(dlg.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        dlg.resize(520, 320)
        lay = QVBoxLayout()
        te = QTextEdit()
        te.setReadOnly(True)
        te.setPlainText(content)
        lay.addWidget(te)
        ok_btn = QPushButton("மூடு")
        ok_btn.clicked.connect(dlg.accept)
        lay.addWidget(ok_btn)
        dlg.setLayout(lay)
        dlg.exec()

    def handle_confirm_dialog(self, message, ev, res_holder):
        reply = QMessageBox.question(
            self,
            f"பாதுகாப்பு ஒப்புதல் - {APP_NAME}",
            message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        res_holder[0] = (reply == QMessageBox.StandardButton.Yes)
        ev.set()

    def keep_on_top(self):
        if self.isVisible() and not self.isMinimized():
            self.raise_()

    def update_mic_ui(self, recording):
        if recording:
            self.mic_btn.setText("⏹ நிறுத்து")
            self.mic_btn.setStyleSheet("background:#dc2626; color:white; font-weight:bold; padding:6px; border-radius:4px;")
        else:
            self.mic_btn.setText("🎤 பேசு")
            self.mic_btn.setStyleSheet("background:#0284c7; color:white; font-weight:bold; padding:6px; border-radius:4px;")

    def start_text_task(self):
        task = self.input_box.text().strip()
        if not task:
            return
        self.input_box.clear()
        self.input_box.hist_index = -1
        save_history(task)
        threading.Thread(target=run_agent_loop, args=(task,), daemon=True).start()

    def toggle_voice(self):
        if not self.is_recording:
            if sr is None:
                bus.update_status.emit("⚠️ SpeechRecognition இல்லை! pip install SpeechRecognition pyaudio")
                return
            self.is_recording = True
            bus.set_mic_state.emit(True)
            bus.update_status.emit("🔴 இலவச Voice கேட்கிறது... தொடர்ந்து பேசுங்கள்")
            threading.Thread(target=self.free_continuous_listen_loop, daemon=True).start()
        else:
            self.is_recording = False
            bus.set_mic_state.emit(False)
            bus.update_status.emit("⏹ குரல் பதிவு நிறுத்தப்பட்டது.")
            self.input_box.setEnabled(True)
            self.input_box.setFocus()

    def free_continuous_listen_loop(self):
        recognizer = sr.Recognizer()
        recognizer.energy_threshold = 350
        recognizer.pause_threshold = 0.9
        recognizer.dynamic_energy_threshold = True

        try:
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                while self.is_recording:
                    try:
                        audio = recognizer.listen(source, timeout=1.5, phrase_time_limit=10)
                    except sr.WaitTimeoutError:
                        continue
                    if not self.is_recording:
                        break
                    threading.Thread(
                        target=process_free_voice,
                        args=(recognizer, audio),
                        daemon=True
                    ).start()
        except Exception as e:
            print(f"[Free Voice பிழை]: {e}", flush=True)
            bus.update_status.emit("மைக் கிடைக்கவில்லை! pyaudio / Headset சரிபார்க்கவும்")
        finally:
            self.is_recording = False
            bus.set_mic_state.emit(False)

def process_free_voice(recognizer, audio):
    try:
        cmd_text = recognizer.recognize_google(audio, language=VOICE_LANG).strip()
        if not cmd_text:
            return
        if cmd_text.lower() in ["stop", "stop task", "cancel", "நில்லு", "நிறுத்து"]:
            trigger_stop("குரல் மூலம் நிறுத்தப்பட்டது")
            return
        save_history(cmd_text)
        run_agent_loop(cmd_text)
    except sr.UnknownValueError:
        pass
    except sr.RequestError as e:
        bus.update_status.emit(f"Voice இணையப் பிழை: {str(e)[:30]}")

# ==========================================
# 9. Smart High-Resolution Screenshot
# ==========================================
def should_use_high_res(task_prompt=""):
    target = f"{CURRENT_APP or ''} {task_prompt}".lower()
    return any(k in target for k in HIGH_RES_KEYWORDS)

def take_screenshot(high_res=False):
    with mss.MSS() as sct:
        monitor = sct.monitors[1]
        sct_img = sct.grab(monitor)
        img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
        if high_res:
            img.thumbnail((1280, 720))
            quality = 78
        else:
            img.thumbnail((960, 540))
            quality = 68
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        return buf.getvalue(), sct_img.width, sct_img.height

def denormalize(x, y, w, h):
    return int((x / 1000) * w), int((y / 1000) * h)

# ==========================================
# 10. Fast Local Shortcuts + Session Mode
# ==========================================
def try_instant_local(task_prompt):
    global CURRENT_APP
    low = task_prompt.lower().strip()

    if low in ["exit", "stop app", "exit app", "unlock"]:
        CURRENT_APP = None
        bus.update_status.emit("🔓 Session முடிந்தது! புதிய software-ஐத் திறக்கலாம்.")
        speak_async("Session unlocked")
        return True

    if low in ["new tab", "new tab open", "open new tab"]:
        pyautogui.hotkey("ctrl", "t")
        bus.update_status.emit(f"⚡ புதிய Tab திறக்கப்பட்டது! ({CURRENT_APP or 'Active App'})")
        return True

    if low.startswith("paste ") or low.startswith("type "):
        text = task_prompt.split(" ", 1)[1]
        pyperclip.copy(text)
        pyautogui.hotkey("ctrl", "v")
        bus.update_status.emit(f"⚡ பேஸ்ட்: {text[:20]}")
        return True

    if low in ["youtube", "open youtube", "youtube open"]:
        CURRENT_APP = "youtube"
        webbrowser.open("https://www.youtube.com")
        bus.update_status.emit("🔒 Active: YouTube (வெளியேற 'exit' சொல்லவும்)")
        speak_async("Opening YouTube")
        return True

    if low in ["instagram", "open instagram", "instagram open"]:
        CURRENT_APP = "instagram"
        webbrowser.open("https://www.instagram.com")
        bus.update_status.emit("🔒 Active: Instagram (வெளியேற 'exit' சொல்லவும்)")
        speak_async("Opening Instagram")
        return True

    if ("youtube" in low) and ("search" in low or "serch" in low) and ("most view" not in low) and ("channel" not in low):
        query = low.replace("youtube", "").replace("search", "").replace("serch", "").replace("open", "").strip()
        if query:
            CURRENT_APP = "youtube"
            webbrowser.open(f"https://www.youtube.com/results?search_query={urllib.parse.quote(query)}")
            bus.update_status.emit(f"🔒 YouTube Search: {query}")
            return True

    if ("chrome" in low) and ("search" in low or "serch" in low):
        query = low.replace("open chrome", "").replace("chrome", "").replace("search", "").replace("serch", "").strip()
        if query:
            CURRENT_APP = "chrome"
            webbrowser.open(f"https://www.google.com/search?q={urllib.parse.quote(query)}")
            bus.update_status.emit(f"🔒 Chrome Search: {query}")
            return True

    if low.startswith("open ") and len(low.split()) <= 3:
        app_name = low.replace("open ", "").strip()
        if launch_any_app(app_name):
            CURRENT_APP = app_name
            bus.update_status.emit(f"🔒 Active: {app_name} (வெளியேற 'exit' சொல்லவும்)")
            speak_async(f"Opening {app_name}")
            return True

    return False

# ==========================================
# 11. Universal Action Execution
# ==========================================
def execute_action(fc, w, h):
    if STOP_EVENT.is_set():
        return {"status": "stopped", "message": "User cancelled the action."}

    name = fc.name
    args = fc.args or {}
    result = {"status": "success"}

    if name == "run_local_command":
        return execute_local_command(args.get("command", ""))

    if name == "run_background_web":
        return execute_background_web(
            url=args.get("url", ""),
            search_query=args.get("search_query", "")
        )

    if name in ["click", "click_at", "double_click", "double_click_at", "drag", "drag_and_drop", "type", "type_text_at"]:
        if not is_target_window_active():
            msg = f"Paused: வேறு ஆப் திறக்கப்பட்டுள்ளது! '{CURRENT_APP}' ஆப்பிற்கு மாறவும்."
            bus.update_status.emit(f"⚠️ {msg}")
            return {"status": "paused", "message": msg}

    if name in ["click", "click_at", "double_click", "double_click_at", "type", "type_text_at"]:
        if "x" in args and "y" in args:
            ax, ay = denormalize(args["x"], args["y"], w, h)
            bus.draw_highlight.emit(ax, ay, f"{name}")
            time.sleep(0.08)

    if STOP_EVENT.is_set():
        return {"status": "stopped", "message": "User cancelled the action."}

    try:
        if name in ["click", "click_at"]:
            ax, ay = denormalize(args["x"], args["y"], w, h)
            pyautogui.moveTo(ax, ay, duration=0.12)
            pyautogui.click()

        elif name in ["double_click", "double_click_at"]:
            ax, ay = denormalize(args["x"], args["y"], w, h)
            pyautogui.moveTo(ax, ay, duration=0.12)
            pyautogui.doubleClick()

        elif name in ["drag", "drag_and_drop"]:
            sx, sy = denormalize(args["x"], args["y"], w, h)
            dx, dy = denormalize(args["destination_x"], args["destination_y"], w, h)
            pyautogui.moveTo(sx, sy, duration=0.12)
            pyautogui.dragTo(dx, dy, duration=0.35, button="left")

        elif name in ["type", "type_text_at"]:
            if "x" in args and "y" in args:
                ax, ay = denormalize(args["x"], args["y"], w, h)
                pyautogui.moveTo(ax, ay, duration=0.12)
                pyautogui.click()
                time.sleep(0.08)
            text = args.get("text", args.get("content", ""))
            if text:
                pyperclip.copy(text)
                pyautogui.hotkey("ctrl", "v")
            if args.get("press_enter", False) or args.get("enter", False):
                pyautogui.press("enter")

        elif name in ["hotkey", "key_combination", "press"]:
            raw_keys = args.get("keys", args.get("key", ""))
            if isinstance(raw_keys, str):
                raw_keys = raw_keys.split("+")
            key_map = {
                "Super_L": "win", "Super_R": "win", "super": "win",
                "Control_L": "ctrl", "Control_R": "ctrl", "Return": "enter"
            }
            mapped = [key_map.get(k.strip(), k.strip().lower()) for k in raw_keys if k.strip()]
            if len(mapped) == 1:
                pyautogui.press(mapped[0])
            else:
                pyautogui.hotkey(*mapped)

        elif name in ["scroll", "scroll_document"]:
            direction = args.get("direction", "down")
            pyautogui.scroll(-500 if direction == "down" else 500)

        elif name in ["wait", "wait_5_seconds"]:
            time.sleep(args.get("seconds", 1))

    except Exception as e:
        result = {"status": "error", "message": str(e)}

    return result

# ==========================================
# 12. Universal Hybrid Agent Loop
# ==========================================
def run_agent_loop(task_prompt):
    STOP_EVENT.clear()
    bus.update_status.emit(f"⚡ {task_prompt}")

    if try_instant_local(task_prompt):
        return

    try:
        use_high_res = should_use_high_res(task_prompt)
        app_hint = (
            f"The user is currently working inside '{CURRENT_APP}'. "
            f"Execute all follow-up commands inside '{CURRENT_APP}' unless the user says exit."
            if CURRENT_APP else ""
        )
        config = types.GenerateContentConfig(
            system_instruction=(
                f"You are a fast Universal Windows 10/11 desktop agent. Work on ANY software using vision, OS input, background PowerShell, and headless web browsing. "
                f"NEVER use Linux shortcuts. {app_hint} "
                "For file/folder search, creating folders, copying/moving files, or system info, prefer `run_local_command` (PowerShell). "
                "For silent web research, searching without disturbing the user's mouse/screen, or reading webpage text, prefer `run_background_web`. "
                "SAFETY & SELF-CORRECTION: After every action, verify the new screenshot or command output. "
                "If a click opens the wrong screen, a typo happens, or a command fails, immediately self-correct using Ctrl+Z (Undo), Esc, Alt+Left (Back), or an adjusted command. "
                "If an action returns status='paused', status='stopped', or status='cancelled', stop calling tools immediately. "
                "Prefer Copy-Item over destructive deletes; never permanently delete user files unless explicitly asked. "
                "When the goal is visually confirmed complete, stop calling tools and give a brief confirmation."
            ),
            tools=[
                types.Tool(function_declarations=[RUN_LOCAL_COMMAND_DECL, RUN_BACKGROUND_WEB_DECL]),
                types.Tool(
                    computer_use=types.ComputerUse(
                        environment=types.Environment.ENVIRONMENT_DESKTOP
                    )
                ),
            ]
        )

        img_bytes, w, h = take_screenshot(high_res=use_high_res)
        ui_list = get_active_ui_elements(35)
        ui_context = f"\nActive Window UI Elements (exact screen coordinates): {json.dumps(ui_list, ensure_ascii=False)}" if ui_list else ""

        contents = [
            types.Content(
                role="user",
                parts=[
                    types.Part(text=task_prompt + ui_context),
                    types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                ],
            )
        ]

        for step in range(MAX_STEPS):
            if STOP_EVENT.is_set():
                bus.update_status.emit("🛑 நிறுத்தப்பட்டது.")
                break

            function_calls = []
            model_parts = []

            for attempt in range(3):
                try:
                    stream = client.models.generate_content_stream(
                        model=MODEL_NAME,
                        contents=contents,
                        config=config,
                    )
                    for chunk in stream:
                        if STOP_EVENT.is_set():
                            break
                        if not chunk.candidates:
                            continue
                        for p in chunk.candidates[0].content.parts:
                            model_parts.append(p)
                            if p.function_call:
                                function_calls.append(p.function_call)
                    break
                except Exception as api_err:
                    if "401" in str(api_err) or "UNAUTHENTICATED" in str(api_err):
                        raise api_err
                    if attempt < 2:
                        time.sleep(1.5)
                    else:
                        raise api_err

            if STOP_EVENT.is_set():
                bus.update_status.emit("🛑 நிறுத்தப்பட்டது.")
                break

            if model_parts:
                contents.append(types.Content(role="model", parts=model_parts))

            if not function_calls:
                bus.update_status.emit(f"✅ முடிந்தது! (Active: {CURRENT_APP or 'None'})")
                speak_async("Done")
                break

            response_parts = []
            for fc in function_calls:
                if STOP_EVENT.is_set():
                    break
                res = execute_action(fc, w, h)
                time.sleep(0.25)
                new_img, w, h = take_screenshot(high_res=use_high_res)
                response_parts.append(types.Part.from_function_response(name=fc.name, response=res))
                response_parts.append(types.Part.from_bytes(data=new_img, mime_type="image/jpeg"))

            if STOP_EVENT.is_set():
                bus.update_status.emit("🛑 நிறுத்தப்பட்டது.")
                break

            contents.append(types.Content(role="user", parts=response_parts))

    except Exception as e:
        err_msg = str(e)
        if "401" in err_msg or "UNAUTHENTICATED" in err_msg:
            bus.update_status.emit("❌ API Key தவறு! 🔑 பட்டனை அழுத்திப் புதிய Key போடவும்.")
        else:
            bus.update_status.emit(f"பிழை: {err_msg[:40]}")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    load_or_ask_api_key()
    threading.Thread(target=scan_installed_apps, daemon=True).start()
    threading.Thread(target=ensure_playwright_chromium, daemon=True).start()

    if keyboard is not None:
        try:
            keyboard.add_hotkey(STOP_HOTKEY, lambda: trigger_stop(f"{STOP_HOTKEY} மூலம் நிறுத்தப்பட்டது"))
            keyboard.add_hotkey(TOGGLE_HOTKEY, lambda: bus.toggle_bar.emit())
        except Exception as e:
            print(f"[Hotkey பிழை]: {e}", flush=True)

    overlay = OverlayWindow()
    overlay.show()
    bar = ControlBar()
    if not START_MINIMIZED:
        bar.show()

    threading.Thread(target=start_offline_wake_word_loop, args=(bar,), daemon=True).start()
    sys.exit(app.exec())