import subprocess, sys, importlib.util

# தேவையான libraries (எதிர்காலத்தில் புதியது தேவைப்பட்டால் இங்கே மட்டும் சேர்த்தால் போதும்)
REQUIRED_PACKAGES = {
    "numpy": "numpy",
    "sounddevice": "sounddevice",
    "mss": "mss",
    "pyautogui": "pyautogui",
    "pyperclip": "pyperclip",
    "uiautomation": "uiautomation",
    "PIL": "Pillow",
    "PyQt6": "PyQt6",
    "google.genai": "google-genai",
    "speech_recognition": "SpeechRecognition",
    "pyaudio": "pyaudio",
    "vosk": "vosk",
    "keyboard": "keyboard",
    "fitz": "PyMuPDF",
    "pyttsx3": "pyttsx3",
    "playwright": "playwright",
}

missing = []
for mod, pkg in REQUIRED_PACKAGES.items():
    try:
        if importlib.util.find_spec(mod) is None:
            missing.append(pkg)
    except ModuleNotFoundError:
        missing.append(pkg)

if missing:
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", *missing],
        creationflags=0x08000000  # கருப்பு CMD window வராமல் தடுக்கும்
    )

import sys
import io
import os
import time
import glob
import json
import winreg
import threading
import asyncio
import queue as queue_module
import subprocess
import webbrowser
import urllib.parse
import re
import uuid
import hashlib
import ctypes
import ctypes.wintypes as wintypes
from collections import deque
from datetime import datetime, timedelta
import numpy as np
import sounddevice as sd
import wave
import mss
import pyautogui
import pyperclip
import uiautomation as auto
from PIL import Image, ImageDraw
from PyQt6.QtWidgets import (
    QApplication, QWidget, QLineEdit, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QInputDialog, QMessageBox, QSystemTrayIcon,
    QMenu, QDialog, QTextEdit, QCheckBox, QComboBox, QListWidget,
    QTimeEdit, QSpinBox, QFormLayout, QSizePolicy
)
from PyQt6.QtCore import Qt, pyqtSignal, QObject, QTimer, QTime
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

# Optional PDF support for drag & drop (pip install PyMuPDF)
try:
    import fitz
except ImportError:
    fitz = None

# Optional Offline Text-to-Speech (TTS)
try:
    import pyttsx3
except ImportError:
    pyttsx3 = None

# ==========================================
# 1. Config (%APPDATA%\DeskPilot), History & Defaults
# ==========================================
APP_NAME = "DeskPilot"
VERSION = "2026-12-31-fix18"  # log-la idhu vandha dhaan pudhu file run aagudhu
APP_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
USER_DATA_DIR = os.path.join(os.environ.get("APPDATA", APP_DIR), APP_NAME)
os.makedirs(USER_DATA_DIR, exist_ok=True)

CONFIG_FILE = os.path.join(USER_DATA_DIR, "config.json")
HISTORY_FILE = os.path.join(USER_DATA_DIR, "history.json")
SCHEDULES_FILE = os.path.join(USER_DATA_DIR, "schedules.json")
VOSK_MODEL_DIR = os.path.join(APP_DIR, "model")

DEFAULT_CONFIG = {
    "api_key": "",
    "api_keys": [],
    "model_name": "gemini-3.5-flash-lite",
    "thinking_level": "auto",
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
    "background_mode": False,
    "live_mode": False,
    "live_model": "gemini-live-1",
    "screenshot_history": 2,
    "api_min_interval_sec": 1,
    "bg_screenshot_width": 1200,
    "screenshot_quality": 72,
    "high_res_keywords": ["photoshop", "indesign", "illustrator", "corel", "premiere", "blender", "figma", "autocad", "excel", "pagemaker", "word"],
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

_CONFIG_SNAPSHOT = {}

def save_config(cfg: dict):
    try:
        disk = {}
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                disk = json.load(f) or {}
        merged = dict(disk)
        merged.update(cfg)
        # Vera instance model maathirundha, indha pazhaya instance
        # background toggle save pannum bodhu adha thirumba lite aakaadha.
        for key in ("api_key", "model_name", "thinking_level"):
            if cfg.get(key) == _CONFIG_SNAPSHOT.get(key) \
                    and disk.get(key) not in (None, cfg.get(key)):
                merged[key] = disk[key]
                cfg[key] = disk[key]
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
        _CONFIG_SNAPSHOT.clear()
        _CONFIG_SNAPSHOT.update(merged)
    except Exception as e:
        print(f"[Config சேமிப்பு பிழை]: {e}", flush=True)

CONFIG = load_config()
_CONFIG_SNAPSHOT.update(CONFIG)
MODEL_NAME = CONFIG.get("model_name", "gemini-3.5-flash-lite")

def current_model():
    # Dropdown-la select panni save panna model dhaan eppovum work aagum.
    # Ella API call-um indha function vazhiya dhaan model edukkurom.
    return (CONFIG.get("model_name") or MODEL_NAME
            or "gemini-3.5-flash-lite").strip()

# Thinking level: ella model-kum, future model-kum.
# Puthu model (Helium maari) thinking_level, pazhaya 2.5 thinking_budget.
# Model oru level-a reject panna, thaana keezha level-ku erangi retry pannum.
THINKING_LEVELS = ["minimal", "low", "medium", "high", "xhigh"]
THINKING_OPTIONS = [
    ("auto", "auto (recommended, speed + accuracy)"),
    ("minimal", "minimal (fastest, simple velai)"),
    ("low", "low (fast, agent velai)"),
    ("medium", "medium (plan panna nalladhu)"),
    ("high", "high (deep, slow)"),
    ("xhigh", "xhigh (deepest, romba slow, support irundha mattum)"),
]
_THINKING_CAP = {}  # model -> andha model accept panna max level / "none"

def current_thinking_setting():
    val = str(CONFIG.get("thinking_level", "auto") or "auto").strip().lower()
    return val if val in ["auto"] + THINKING_LEVELS else "auto"

def resolve_thinking_level(model=None, step=None):
    setting = current_thinking_setting()
    m = (model or current_model()).lower()
    if setting != "auto":
        level = setting
    elif "lite" in m:
        # Lite low-la prompt-a follow pannaama shortcut/menu guess pannum.
        # First 3 step medium (plan + checklist), apram low.
        level = "medium" if (step is not None and step < 3) else "low"
    else:
        # Auto: first step plan-ku medium, apram click velai-ku low. Speed + accuracy.
        level = "medium" if step == 0 else "low"
    cap = _THINKING_CAP.get(m)
    if cap == "none":
        return None
    if cap in THINKING_LEVELS and THINKING_LEVELS.index(level) > THINKING_LEVELS.index(cap):
        return cap
    return level

def _is_legacy_thinking_model(model):
    # Gemini 2.5 / 2.0 / 1.5: thinking_budget. Meedhi ellaam, future named
    # model-um (helium, neon...) thinking_level dhaan.
    return bool(re.match(r"gemini-(1|2)(\.|-|$)", (model or "").lower()))

def make_thinking_config(model=None, step=None):
    model = model or current_model()
    level = resolve_thinking_level(model, step=step)
    if not level:
        return None
    try:
        if _is_legacy_thinking_model(model):
            budget = {"minimal": 0, "low": 1024, "medium": 4096,
                      "high": 8192, "xhigh": 16384}[level]
            if "pro" in model.lower() and budget < 128:
                budget = 128
            return types.ThinkingConfig(thinking_budget=budget)
        enum = getattr(types, "ThinkingLevel", None)
        value = getattr(enum, level.upper(), level.upper()) if enum else level.upper()
        return types.ThinkingConfig(thinking_level=value)
    except Exception as e:
        print(f"[Thinking] config create panna mudiyala: {e}", flush=True)
        return None

def note_thinking_error(model, level, err):
    # Model andha level-a support pannalana True, cap-a keezha erakki retry.
    if not level or "thinking" not in str(err).lower():
        return False
    idx = THINKING_LEVELS.index(level)
    cap = THINKING_LEVELS[idx - 1] if idx > 0 else "none"
    _THINKING_CAP[(model or current_model()).lower()] = cap
    print(f"[Thinking] {model} '{level}' reject panniduchu, '{cap}' try panren", flush=True)
    return True

def stream_model_response(model, contents, config=None):
    # Streaming: model ezhudha ezhudha panel-la theriyum, full response
    # varra varaikkum kaathirukka thevai illa. Function call-um adhe
    # stream-la varum, ellaam vandha apram dhaan execute aagum.
    parts = []
    seen_calls = set()
    text_so_far = ""
    thought_so_far = ""
    for chunk in client.models.generate_content_stream(
            model=model, contents=contents, config=config):
        candidates = getattr(chunk, "candidates", None) or []
        if not candidates or not candidates[0].content:
            continue
        for part in candidates[0].content.parts or []:
            fc = getattr(part, "function_call", None)
            if fc:
                key = (getattr(fc, "id", None)
                       or f"{fc.name}:{fc.args}")
                if key in seen_calls:
                    continue
                seen_calls.add(key)
                parts.append(part)
            elif getattr(part, "text", None):
                parts.append(part)
                if getattr(part, "thought", False):
                    thought_so_far += part.text
                    bus.stream_text.emit("💭 " + thought_so_far[-170:])
                else:
                    text_so_far += part.text
                    bus.stream_text.emit("💬 " + text_so_far[-170:])
            else:
                parts.append(part)
    function_calls = [p.function_call for p in parts
                      if getattr(p, "function_call", None)]
    return parts, function_calls, text_so_far

class _StreamedResponse:
    def __init__(self, text):
        self.text = text

def generate_simple(contents):
    # QA / translate / file velai: streaming, thinking option-um work aagum.
    model = current_model()
    for _ in range(len(THINKING_LEVELS) + 1):
        level = resolve_thinking_level(model)
        cfg = types.GenerateContentConfig(
            thinking_config=make_thinking_config(model)) if level else None
        try:
            _parts, _calls, text = stream_model_response(model, contents, cfg)
            return _StreamedResponse(text)
        except Exception as e:
            if not note_thinking_error(model, level, e):
                raise
    _parts, _calls, text = stream_model_response(model, contents)
    return _StreamedResponse(text)

MAX_STEPS = int(CONFIG.get("max_steps", 20))

def task_max_steps(task_prompt, background=False):
    # Certificate/design maari periya velai 20 step-la mudiyaadhu.
    # Prompt perusa, numbered steps adhigama irundha limit thaana koodum.
    text = (task_prompt or "").lower()
    numbered = len(re.findall(r"(?m)^\s*\d+[.)]", task_prompt or ""))
    hard_words = ["certificate", "design", "poster", "newsletter", "booklet",
                  "invitation", "resume", "presentation", "slides"]
    if numbered >= 5 or len(text) > 500 or any(w in text for w in hard_words):
        steps = 45
    elif numbered >= 3 or len(text) > 220:
        steps = 30
    else:
        steps = MAX_STEPS
    if background:
        steps = max(steps, 30)
    return steps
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
BG_MODE_DEFAULT = bool(CONFIG.get("background_mode", False))
LIVE_MODE = bool(CONFIG.get("live_mode", False))
DUPLEX_MODE = bool(CONFIG.get("duplex_mode", False))
LIVE_CHAT_RUNNING = False
LIVE_CHAT_STOP = threading.Event()
LIVE_CHAT_INBOX = queue_module.Queue()
QUOTA_KEYS = {}
def _api_keys():
    keys = [str(k).strip() for k in (CONFIG.get("api_keys") or []) if str(k).strip()]
    main = (CONFIG.get("api_key") or "").strip()
    if main and main not in keys: keys.insert(0, main)
    fresh = [k for k in keys if time.time() - QUOTA_KEYS.get(k, 0) > 1800]
    return fresh or keys
LAST_TASK_KILLED = False   # Esc x2 cut panna, resume work aagaadhu
_ESC_LAST_PRESS = [0.0]
# Speed / API limit save (ella software-kum)
SCREENSHOT_HISTORY = max(1, int(CONFIG.get("screenshot_history", 2)))
API_MIN_INTERVAL = min(1.0, max(0.0, float(CONFIG.get("api_min_interval_sec", 1))))
BG_SCREENSHOT_WIDTH = max(800, int(CONFIG.get("bg_screenshot_width", 1200)))
SCREENSHOT_QUALITY = min(90, max(50, int(CONFIG.get("screenshot_quality", 72))))

client = None
STOP_EVENT = threading.Event()
TASK_LOCK = threading.Lock()  # legacy, இப்ப queue தான் use ஆகுது
FG_TASK_RUNNING = False
TASK_QUEUE = deque()       # foreground task-கள் வரிசையா ஓடும்
BG_QUEUE = deque()         # background task-கள் அதிகமானா இங்க நிக்கும்
QUEUE_LOCK = threading.Lock()
ACTIVE_TASKS = {}
ACTIVE_LOCK = threading.Lock()
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

def hidden_subprocess_kwargs():
    # CMD / PowerShell panel திரையில் வராம இருக்க
    if os.name != "nt":
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0  # SW_HIDE
    return {"creationflags": CREATE_NO_WINDOW, "startupinfo": si}

def is_gui_only_task(task):
    # User "GUI-la dhaan, script vendaam" sonna adhu dhaan final.
    text = (task or "").lower()
    patterns = [
        r"gui[^.\n]{0,30}(dhaan|only|la dhaan|mattum)",
        r"script[^.\n]{0,30}(use pannaadha|use pannadha|vendaam|vendam|pannaadha|pannadha|illaama|illama)",
        r"(no|without)\s+(script|scripts|jsx|powershell|command)",
        r"script\s*(use\s*)?(pannaadha|pannadha|vendaam|vendam)",
        "ஸ்கிரிப்ட் வேண்டாம்", "ஸ்கிரிப்ட் பயன்படுத்தாத",
    ]
    return any(re.search(p, text) for p in patterns)

def guard_local_command(ctx, command):
    # Model velaya seiyaama filesystem/process suthi paathu API waste
    # panna koodaadhu. Ella software-kum idhe guard.
    cmd = str(command or "")
    low = cmd.lower()
    task = (getattr(ctx, "task", "") or "").lower() if ctx else ""
    app = getattr(ctx, "app_name", None) if ctx else None

    def blocked(why):
        print(f"[Command guard] block panninen: {why} :: {cmd[:120]}", flush=True)
        return {"status": "error", "output": (
            f"BLOCKED: {why} Do NOT retry with another command. "
            + (f"Work inside {app} with GUI actions now: use ONE "
               "run_action_batch from the current screenshot (hotkey/click/"
               "type), then verify. " if app else
               "Do the actual user task now. ")
            + "Re-read the user task and do its next unfinished step.")}

    if ctx is not None and getattr(ctx, "gui_only", False):
        return blocked("the user said GUI ONLY, no script/command for this task.")
    # Ore command-a marupadiyum run panna oru API call waste.
    norm_cmd = re.sub(r"\s+", " ", low).strip()
    if ctx is not None and norm_cmd in getattr(ctx, "command_history", []):
        return blocked("you already ran this exact command in this task. "
                       "Its result is already in history. Move to the next step.")
    # Drive list LOCAL CONTEXT-laye kuduthurukkom. Thedi command poda koodaadhu.
    if re.search(r"get-psdrive|get-ciminstance\s+win32_logicaldisk|"
                 r"get-volume|fsutil\s+fsinfo\s+drives", low):
        return blocked("drive letters and labels are already in LOCAL CONTEXT. "
                       "Open the matching drive/folder directly, do not discover drives.")
    if ctx is not None:
        ctx.command_history.append(norm_cmd)
    # DeskPilot-oda sondha config/process-a model thoda koodaadhu (API key!)
    if "config.json" in low or "deskpilot" in low or "skydive" in low:
        if not any(w in task for w in ("deskpilot", "config", "api key")):
            return blocked("never inspect DeskPilot files, config or API key.")
    if re.search(r"get-ciminstance\s+win32_process|get-process[^\n]*(python|cmd)|"
                 r"processid\s*=|mainwindowtitle", low):
        if not any(w in task for w in ("process", "pid", "running")):
            return blocked("process inspection is not part of this task.")
    # Ella document-um save pannaama close panra script dangerous
    if re.search(r"documents\.length\s*>\s*0[\s\S]{0,120}close\(saveoptions\.no\)", low):
        return blocked("never close all open documents without saving.")
    # App velai-la filesystem exploration waste. Task-la sonna file-a
    # verify panradhu mattum okay (Test-Path / Get-Item andha file).
    explore = re.search(
        r"^\s*(get-childitem|get-content|get-item|get-process|dir\b|ls\b|"
        r"tree\b|get-location)", low)
    if app and explore:
        task_files = re.findall(r"[\w\- ]+\.(?:indd|pdf|pmd|psd|ai|docx|xlsx|pptx|jpg|png)", task)
        if not any(f.strip() in low for f in task_files):
            ctx.explore_commands = getattr(ctx, "explore_commands", 0) + 1
            return blocked(
                f"filesystem exploration is not needed for this {app} task; "
                "the app state is in the screenshot and PREFLIGHT STATE.")
    return None

def build_task_checklist(task):
    # Prompt-la irukardhu dhaan velai. Adha chinna step-a pirichu
    # model-ku checklist-a kuduppom, extra velai seiya koodaadhu.
    text = (task or "").strip()
    if "Previous task:" in text:
        text = text.split("Previous task:", 1)[1].strip()
    numbered = re.findall(r"(?:^|\n)\s*\d+[.)]\s*([^\n]+)", text)
    if len(numbered) >= 2:
        items = [x.strip(" ,;") for x in numbered]
    else:
        if re.search(r"\.\s+[A-Z]", text):
            raw = re.split(r"\.\s+|;|\n|\band then\b", text, flags=re.I)
        else:
            raw = re.split(r"[,;\n]|\bapram\b|\baprrom\b|\bthen\b|\band then\b",
                           text, flags=re.I)
        items = []
        for part in raw:
            part = part.strip(" ,;")
            if len(part) < 4:
                continue
            # "20 pt" , "50 pt" maari verum number clause-a munnadi step-oda seru
            if items and re.fullmatch(r"[\d.]+\s*(pt|mm|cm|in|px|%|t|p)?", part, re.I):
                items[-1] = f"{items[-1]}, {part}"
            else:
                items.append(part)
    return [x for x in items if x][:12] or [text[:120]]

APP_RULEBOOKS = {
    "InDesign": (
        "InDesign RULEBOOK (guess pannaadha): Ctrl+N = New Document. "
        "Ctrl+Alt+P = Document Setup. Layout > Margins and Columns-ku "
        "shortcut illa, menu-la dhaan click pannanum, Alt+L guess pannaadha. "
        "V = Selection tool, M = Rectangle tool, F = Rectangle Frame, "
        "T = Type tool, F5 = Swatches panel, X = fill/stroke toggle. "
        "Prompt-la page size/margin spec-oda open/new sonna, already open "
        "Untitled document-a modify pannaadha, Ctrl+N pottu pudhu document "
        "create panni andha dialog-laye size, orientation, margin ellaam set pannu. "
        "Object select panni Control panel X/Y/W/H field-la click, Ctrl+A, "
        "value+unit type panni Enter. Fill color: object select panni "
        "Swatches panel-la color click pannu, canvas-la color peru type pannaadha. "
        "Ore rectangle-a marupadiyum draw pannaadha, irukardha select panni "
        "position/fill mattum sari pannu."
    ),
    "Photoshop": (
        "Photoshop RULEBOOK: Ctrl+N new, Ctrl+Alt+I image size, "
        "M marquee, V move, T type, B brush, G fill, X foreground/background "
        "swap, D default colors. Shortcut guess pannaadha. "
        "New Document dialog: Width/Height/Unit current value-a screenshot "
        "illa UI ELEMENTS-la padichu, already correct-na thodaadha. "
        "Rendu field-um ONE batch-la fill pannu: click width, Ctrl+A, type W, "
        "click height, Ctrl+A, type H, click Create. Width mattum type panni "
        "wait/screenshot vechu verify pannaadha, adhu oru API call waste."
    ),
    "Illustrator": (
        "Illustrator RULEBOOK: Ctrl+N new, Ctrl+Alt+P document setup, "
        "V selection, M rectangle, T type, X fill/stroke toggle. "
        "Shortcut guess pannaadha."
    ),
    "PageMaker": (
        "PageMaker RULEBOOK: Ctrl+N new, Ctrl+Shift+P document setup, "
        "Ctrl+T character specs, Ctrl+M paragraph, F9 fill, "
        "shortcut guess pannaadha."
    ),
    "CorelDRAW": (
        "CorelDRAW RULEBOOK: Ctrl+N new, F6 rectangle, F8 text, "
        "Ctrl+J options. Shortcut guess pannaadha."
    ),
    "Microsoft Word": (
        "Word RULEBOOK: Ctrl+N new, Ctrl+B bold, Ctrl+I italic, "
        "Ctrl+E center, Ctrl+S save. Shortcut guess pannaadha."
    ),
    "Microsoft Excel": (
        "Excel RULEBOOK: Ctrl+N new, cell click panni type, Enter/Tab move, "
        "Ctrl+B bold, Ctrl+S save. Shortcut guess pannaadha."
    ),
    "PowerPoint": (
        "PowerPoint RULEBOOK: Ctrl+N new, Ctrl+M new slide, "
        "Ctrl+B bold, F5 slideshow. Shortcut guess pannaadha."
    ),
}

class TaskContext:
    # ஒரு task-ஓட நிலைமை. Background task-க்கு தனி stop, தனி target window.
    def __init__(self, task, background=False, app_name=None):
        self.id = uuid.uuid4().hex[:8]
        self.task = task
        self.background = background
        self.app_name = app_name
        self.stop_event = threading.Event()
        self.started = False
        self.target_pid = None
        self.target_hwnd = None
        self.focus_hwnd = None
        self.user_hwnd = None
        self.api_calls = 0
        self.active_model = None      # quota mudinja indha task mattum fallback
        self.tried_models = set()
        self.ui_elements = []         # #number -> element, click_element-ku
        self.ui_cache_key = None
        self.uia_skip_key = None
        self.action_history = []      # loop guard: repeat click kandupudikka
        self.loop_warning = None
        self.last_element = None      # kadaisiya click panna UI element
        self.last_click_key = None    # type endha field-la pogudhu nu theriya
        self.single_action_streak = 0
        self.gui_only = is_gui_only_task(task)
        self.explore_commands = 0
        self.checklist = build_task_checklist(task)
        self.attempted_steps = set()
        self.final_rejects = 0
        self.command_history = []    # ore command marupadiyum poda koodaadhu
        self.executed_summary = []   # enna seidhaachu, final gate-ku
        self.field_values = {}       # field click key -> type panna value
        self.ui_cache_at = 0.0
        self.explicit_steps = set()  # [step N] intent-oda seidha step
        self.task_complete_summary = ""
        self.unchanged_streak = 0
        self.paused = False
        self.killed = False
        self.resume_event = threading.Event()
        self.resume_event.set()

APP_ALIASES = {
    "PageMaker": ["pagemaker", "page maker", "pagemakr", "pagemker"],
    "InDesign": ["indesign", "in design", "indesing"],
    "Photoshop": ["photoshop", "photosop"],
    "Illustrator": ["illustrator"],
    "CorelDRAW": ["coreldraw", "corel draw", "corel"],
    "Microsoft Word": ["microsoft word", "ms word", "winword"],
    "Microsoft Excel": ["microsoft excel", "excel"],
    "PowerPoint": ["powerpoint", "power point"],
    "Notepad": ["notepad"],
    "Paint": ["ms paint", "mspaint"],
    "Chrome": ["chrome"],
    "Firefox": ["firefox"],
    "Microsoft Edge": ["microsoft edge"],
    "VLC": ["vlc"],
    "AutoCAD": ["autocad"],
    "Premiere Pro": ["premiere"],
    "Figma": ["figma"],
    "Blender": ["blender"],
    "Tally": ["tally"],
}
APP_EXE_TOKENS = {
    "PageMaker": ["pagemaker", "pm70", "pm65", "pm6"],
    "InDesign": ["indesign"],
    "Photoshop": ["photoshop"],
    "Illustrator": ["illustrator"],
    "CorelDRAW": ["coreldraw", "corel"],
    "Microsoft Word": ["winword", "word"],
    "Microsoft Excel": ["excel"],
    "PowerPoint": ["powerpnt", "powerpoint"],
    "Notepad": ["notepad"],
    "Paint": ["mspaint", "paint"],
    "Chrome": ["chrome"],
    "Firefox": ["firefox"],
    "Microsoft Edge": ["msedge", "edge"],
    "VLC": ["vlc"],
    "AutoCAD": ["acad", "autocad"],
    "Premiere Pro": ["premiere"],
    "Figma": ["figma"],
    "Blender": ["blender"],
    "Tally": ["tally"],
}

AUTO_BG_APPS = {"PageMaker", "InDesign", "Photoshop", "Illustrator", "CorelDRAW",
                "Microsoft Word", "Microsoft Excel", "PowerPoint", "Notepad",
                "Paint", "AutoCAD", "Premiere Pro", "Blender", "Tally"}

def parse_background_task(task):
    # 'bg: ...' / 'background: ...' / '... background la'னு சொன்னா background mode
    text = (task or "").strip()
    is_bg = False
    m = re.match(r"^(?:bg|background|பின்னணி)\s*[:\-]\s*", text, re.I)
    if m:
        is_bg = True
        text = text[m.end():].strip()
    for phrase in [r"background\s*la\b", r"background-la\b", r"in\s+the\s+background\b",
                   r"in\s+background\b", "பின்னணியில்", "பின்னணில"]:
        if re.search(phrase, text, re.I):
            is_bg = True
            text = re.sub(phrase, "", text, flags=re.I).strip(" ,")
    return text, is_bg

def detect_app_in_task(task):
    low = f" {(task or '').lower()} "
    for canonical, aliases in APP_ALIASES.items():
        for alias in aliases:
            if alias in low:
                return canonical
    try:
        for name in INSTALLED_APPS:
            if len(name) >= 5 and name in low:
                return name
    except Exception:
        pass
    return None

def is_open_only_task(task, app_name):
    # "PageMaker open", "open PageMaker", "pagemaker open pannu", "pagemaker thira"
    if not app_name:
        return False
    text = f" {(task or '').lower()} "
    names = [str(app_name).lower()] + APP_ALIASES.get(app_name, [])
    for name in sorted(names, key=len, reverse=True):
        text = text.replace(name, " ")
    for word in ["open", "launch", "start", "thira", "thirandhu", "thirakka",
                 "pannu", "panna", "pannunga", "please", "app", "software",
                 "ஓபன்", "திற", "திறந்து", "பண்ணு", "பண்ணுங்க", "செய்"]:
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", " ", text)
    return not re.search(r"[0-9a-z\u0b80-\u0bff]", text)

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
            if getattr(sys, 'frozen', False):
                exe_path = sys.executable
            else:
                # pythonw.exe = console window இல்லாம ஓடும்
                pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                runner = pyw if os.path.exists(pyw) else sys.executable
                exe_path = f'"{runner}" "{os.path.abspath(__file__)}"'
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

_SPEECH_ITEMS = []
_SPEECH_COND = threading.Condition()
_SPEECH_STARTED = [False]
_TAMIL_VOICE = [None]   # None=theriyala, True/False check panniyachu

def _speech_worker():
    engine = None
    while True:
        with _SPEECH_COND:
            while not _SPEECH_ITEMS:
                _SPEECH_COND.wait()
            text, tanglish = _SPEECH_ITEMS.pop(0)
        try:
            if engine is None:
                engine = pyttsx3.init()
                engine.setProperty("rate", TTS_RATE)
                for voice in engine.getProperty("voices") or []:
                    blob = f"{voice.id} {voice.name}".lower()
                    if "tamil" in blob or "ta-in" in blob or "ta_in" in blob:
                        engine.setProperty("voice", voice.id)
                        _TAMIL_VOICE[0] = True
                        break
                if _TAMIL_VOICE[0] is None:
                    _TAMIL_VOICE[0] = False
                print(f"[Voice] Tamil voice: {_TAMIL_VOICE[0]}", flush=True)
            say = text
            if tanglish and _TAMIL_VOICE[0] is False:
                say = tanglish
            say = re.sub(r"[*#`_>]", "", str(say or "")).strip()[:320]
            if say:
                engine.say(say)
                engine.runAndWait()
        except Exception as e:
            print(f"[Voice pizhai] {e}", flush=True)
            engine = None

def speak_async(text: str, tanglish: str = None):
    # AI pesura maari: oru queue, overlapping voice illa.
    # Tamil voice Windows-la irundha Tamil pesum, illana Tanglish pesum.
    if not TTS_ENABLED or pyttsx3 is None or not text:
        return
    with _SPEECH_COND:
        if len(_SPEECH_ITEMS) >= 3:
            _SPEECH_ITEMS.pop(0)
        _SPEECH_ITEMS.append((text, tanglish))
        if not _SPEECH_STARTED[0]:
            _SPEECH_STARTED[0] = True
            threading.Thread(target=_speech_worker, daemon=True).start()
        _SPEECH_COND.notify()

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

_CONTINUE_WORDS = {
    "continue", "cont", "resume", "continue pannu", "continue please",
    "thodar", "thodaru", "thodarnthu sei", "marupadiyum", "meendum",
    "தொடர்", "தொடரு", "மறுபடியும்", "மீண்டும்",
}

def is_continue_command(text):
    low = re.sub(r"[^0-9a-z\u0b80-\u0bff ]", " ", (text or "").lower())
    low = " ".join(low.split())
    return low in _CONTINUE_WORDS or (low.startswith("continue") and len(low) <= 24)

def resolve_continue_task(clean):
    # "continue"nu sonna model-ku pazhaya task theriyaadhu, echo command
    # pottu suthum. History-la kadaisi periya task-a eduthu, current
    # screen-la irundhu thodara solli anuppuroam.
    if not is_continue_command(clean):
        return clean, False
    for item in reversed(load_history()):
        item = str(item or "").strip()
        if len(item) > 20 and not is_continue_command(item) \
                and not item.startswith("[file]"):
            return (
                "CONTINUE the previous task from the CURRENT screen state. "
                "Do NOT restart from scratch. Do NOT reopen Document Setup, "
                "do NOT recreate or delete what is already visible. Inspect "
                "the screenshot, work out which parts are already done, and "
                "finish ONLY the remaining parts. Never run an echo command.\n\n"
                f"Previous task:\n{item}"), True
    return clean, False

# ==========================================
# 1b. Scheduled / Repeat Tasks
# ==========================================
# schedule = {"id", "task", "time": "HH:MM", "repeat": "daily"|"once"|"interval",
#             "interval_min": int, "enabled": bool, "last_run": ISO str or None}
def load_schedules():
    if os.path.exists(SCHEDULES_FILE):
        try:
            with open(SCHEDULES_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except Exception:
            pass
    return []

def save_schedules(schedules):
    try:
        with open(SCHEDULES_FILE, "w", encoding="utf-8") as f:
            json.dump(schedules, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[Schedule சேமிப்பு பிழை]: {e}", flush=True)

def add_schedule(task, time_str="09:00", repeat="daily", interval_min=30):
    schedules = load_schedules()
    item = {
        "id": uuid.uuid4().hex[:8],
        "task": task.strip(),
        "time": time_str,
        "repeat": repeat,
        "interval_min": max(1, int(interval_min)),
        "enabled": True,
        "last_run": None,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    schedules.append(item)
    save_schedules(schedules)
    return item

def describe_schedule(item):
    if item.get("repeat") == "interval":
        when = f"ஒவ்வொரு {item.get('interval_min', 30)} நிமிஷமும்"
    elif item.get("repeat") == "once":
        when = f"ஒரு தடவை {item.get('time', '')}"
    else:
        when = f"தினமும் {item.get('time', '')}"
    state = "ON" if item.get("enabled", True) else "OFF"
    return f"[{state}] {when} — {item.get('task', '')}"

def is_schedule_due(item, now=None):
    if not item.get("enabled", True) or not item.get("task"):
        return False
    now = now or datetime.now()
    last = None
    if item.get("last_run"):
        try:
            last = datetime.fromisoformat(item["last_run"])
        except Exception:
            last = None
    if item.get("repeat") == "interval":
        base = last
        if base is None:
            try:
                base = datetime.fromisoformat(item.get("created_at", ""))
            except Exception:
                base = now
        return now - base >= timedelta(minutes=max(1, int(item.get("interval_min", 30))))
    # daily / once: சரியான நிமிஷத்தில், இன்னைக்கு இன்னும் run ஆகலனா
    if now.strftime("%H:%M") != item.get("time", ""):
        return False
    return last is None or last.date() != now.date()

def run_task_async(task, force_bg=False):
    # எல்லா வழியும் இங்க தான் வரும்.
    # Background task: உடனே தனியா ஓடும் (mouse disturb ஆகாது).
    # Foreground task: ஒன்னு ஓடிக்கிட்டு இருந்தா queue-ல நிக்கும், reject ஆகாது.
    global FG_TASK_RUNNING, LAST_TASK_KILLED
    clean, marked_bg = parse_background_task(task)
    if not clean:
        return False
    if is_continue_command(clean):
        with ACTIVE_LOCK:
            paused = [c for c in ACTIVE_TASKS.values()
                      if getattr(c, "paused", False) and not c.killed]
        if paused:
            trigger_pause_toggle()   # resume
            return True
        if LAST_TASK_KILLED:
            print("[Kill] Esc cut panniyachu, resume reject", flush=True)
            bus.update_status.emit(
                "⛔ Esc cut பண்ணியாச்சு, resume வேலை செய்யாது. "
                "புது prompt / voice command குடுங்க.")
            speak_async("Esc cut panniyachu. Pudhu command kudunga")
            return False
    else:
        LAST_TASK_KILLED = False   # pudhu prompt dhaan kill-a clear pannum
    STOP_EVENT.clear()
    clean, resumed = resolve_continue_task(clean)
    if resumed:
        print("[Continue] pazhaya task-a current screen-la irundhu thodaren", flush=True)
        bus.update_status.emit("▶️ பழைய task-ஐ இப்ப இருக்கற screen-ல இருந்து தொடர்றேன்")
    app_name = detect_app_in_task(clean)
    # Background user explicit-a ketta mattum dhaan: "bg: ..." illa checkbox ON.
    # App peru sonnaale thaana background pogaadhu. Foreground dhaan default,
    # adhaan first version-la nalla work aachu, real mouse + full screen.
    background = bool(force_bg or marked_bg or BG_MODE_DEFAULT)
    FG_ONLY_APPS = {"InDesign", "Photoshop", "Illustrator", "Premiere Pro",
                    "Figma", "Blender", "AutoCAD"}
    if background and not marked_bg and app_name in FG_ONLY_APPS:
        # InDesign madhiri pudhu app background PostMessage click-a
        # edukkaadhu, API dhaan waste. Checkbox ON irundhaalum foreground.
        # User "bg:"nu explicit-a sonna mattum background.
        background = False
        print(f"[Mode] {app_name} background click accept pannaadhu, "
              "foreground-la seiren", flush=True)
        bus.update_status.emit(
            f"⚡ {app_name} foreground-ல தான் வேலை செய்யும், அப்படியே செய்றேன்")
    if LIVE_CHAT_RUNNING and not background:
        LIVE_CHAT_INBOX.put(clean)
        bus.update_status.emit(f"⚡ Live-ku anuppiten: {clean[:60]}")
        return True
    ctx = TaskContext(clean, background=background, app_name=app_name)
    with ACTIVE_LOCK:
        ACTIVE_TASKS[ctx.id] = ctx

    def _run():
        global FG_TASK_RUNNING
        ctx.started = True
        try:
            if not ctx.background and try_instant_local(clean):
                pass   # local-laye mudinjiduchu, API 0 call
            elif LIVE_MODE and not ctx.background:
                if not run_live_agent_loop(clean, ctx):
                    run_agent_loop(clean, ctx)   # Live fail-na pazhaya vazhi
            else:
                run_agent_loop(clean, ctx)
        finally:
            with ACTIVE_LOCK:
                ACTIVE_TASKS.pop(ctx.id, None)
            next_run = None
            with QUEUE_LOCK:
                if ctx.background:
                    if BG_QUEUE:
                        next_run = BG_QUEUE.popleft()[1]
                else:
                    if TASK_QUEUE:
                        next_run = TASK_QUEUE.popleft()[1]
                    else:
                        FG_TASK_RUNNING = False
            if next_run:
                threading.Thread(target=next_run, daemon=True).start()
            else:
                # Task mudinjiduchu: panel-a focus-oda thirumba kondu vaa,
                # adutha task udane kudukkalaam. App close panna thevai illa.
                with ACTIVE_LOCK:
                    still_active = len(ACTIVE_TASKS)
                if not ctx.background or not still_active:
                    bus.task_ready.emit()

    if background:
        with ACTIVE_LOCK:
            running_bg = [c for c in ACTIVE_TASKS.values()
                          if c is not ctx and c.background and c.started]
        same_app = app_name and any(c.app_name == app_name for c in running_bg)
        if same_app or len(running_bg) >= 2:
            with QUEUE_LOCK:
                BG_QUEUE.append((ctx, _run))
                pos = len(BG_QUEUE)
            bus.update_status.emit(f"📥 Background queue-ல சேர்த்தாச்சு ({pos}): {clean[:50]}")
            return True
        bus.update_status.emit(f"🪟 Background-ல ஓடுது: {clean[:60]}")
        ctx.started = True
        threading.Thread(target=_run, daemon=True).start()
        return True

    with QUEUE_LOCK:
        if FG_TASK_RUNNING:
            with ACTIVE_LOCK:
                alive = [c for c in ACTIVE_TASKS.values()
                         if c is not ctx and not c.background and c.started]
            if not alive and not TASK_QUEUE:
                print("[Queue] stale FG flag-a sari panninen", flush=True)
                FG_TASK_RUNNING = False
        if FG_TASK_RUNNING:
            TASK_QUEUE.append((ctx, _run))
            pos = len(TASK_QUEUE)
            bus.update_status.emit(f"📥 Queue-ல சேர்த்தாச்சு ({pos}). முன்னாடி task முடிஞ்சதும் ஓடும்: {clean[:50]}")
            return True
        FG_TASK_RUNNING = True
    ctx.started = True
    threading.Thread(target=_run, daemon=True).start()
    return True

def scheduler_loop():
    while True:
        try:
            now = datetime.now()
            schedules = load_schedules()
            changed = False
            for item in schedules:
                if is_schedule_due(item, now):
                    item["last_run"] = now.isoformat(timespec="seconds")
                    if item.get("repeat") == "once":
                        item["enabled"] = False
                    changed = True
                    bus.update_status.emit(f"⏰ Scheduled task: {item['task']}")
                    speak_async("Scheduled task starting")
                    save_history(item["task"])
                    run_task_async(item["task"])
            if changed:
                save_schedules(schedules)
        except Exception as e:
            print(f"[Scheduler பிழை]: {e}", flush=True)
        time.sleep(15)

_SCHEDULE_PATTERNS = [
    # schedule every 30m <task>  /  ஒவ்வொரு 30 நிமிஷமும் <task>
    (re.compile(r"^(?:schedule\s+)?(?:every|ஒவ்வொரு)\s+(\d+)\s*(?:m|min|mins|minutes|நிமிஷமும்|நிமிடமும்)?\s+(.+)$", re.I), "interval"),
    # schedule daily 09:00 <task>  /  தினமும் 9:00 <task>
    (re.compile(r"^(?:schedule\s+)?(?:daily|தினமும்)\s+(\d{1,2})[:.](\d{2})\s+(.+)$", re.I), "daily"),
    # schedule once 18:30 <task>  /  schedule 18:30 <task>
    (re.compile(r"^schedule\s+(?:once\s+)?(\d{1,2})[:.](\d{2})\s+(.+)$", re.I), "once"),
]

def try_schedule_command(task_prompt):
    """'schedule daily 09:00 backup edu' மாதிரி சொன்னா schedule பண்ணிட்டு True தரும்."""
    text = task_prompt.strip()
    for pattern, repeat in _SCHEDULE_PATTERNS:
        m = pattern.match(text)
        if not m:
            continue
        if repeat == "interval":
            item = add_schedule(m.group(2), repeat="interval", interval_min=int(m.group(1)))
        else:
            hh, mm = int(m.group(1)), int(m.group(2))
            if hh > 23 or mm > 59:
                bus.update_status.emit("⚠️ நேரம் தப்பு. எ.கா: schedule daily 09:00 <task>")
                return True
            item = add_schedule(m.group(3), time_str=f"{hh:02d}:{mm:02d}", repeat=repeat)
        bus.update_status.emit(f"⏰ Schedule சேர்த்தாச்சு: {describe_schedule(item)}")
        speak_async("Scheduled")
        return True
    return False

def wait_if_paused(ctx):
    # Stop button pause: adutha action nadakaama angaye nikkum.
    # Resume panna adhe edathula irundhu thodarum. Kill-na veliya varum.
    if ctx is None:
        return
    while getattr(ctx, "paused", False) and not ctx.stop_event.is_set():
        ctx.resume_event.wait(timeout=0.2)

def trigger_pause_toggle():
    # STOP button: oru press pause (sudden), marupadiyum press resume.
    with ACTIVE_LOCK:
        active = [c for c in ACTIVE_TASKS.values()
                  if c.started and not c.killed]
    if not active:
        bus.update_status.emit("⏸ Pause பண்ண task ஓடல")
        return
    paused = not all(getattr(c, "paused", False) for c in active)
    for ctx in active:
        ctx.paused = paused
        if paused:
            ctx.resume_event.clear()
        else:
            ctx.resume_event.set()
    bus.set_pause_state.emit(paused)
    # Pause-la panel theriyum (resume button), resume-la maraiyum.
    bus.set_agent_panel_visible.emit(paused)
    print(f"[Pause] {'pause panninen' if paused else 'resume panninen'}", flush=True)
    bus.update_status.emit(
        "⏸ Pause ஆச்சு. Resume-க்கு 🛑 மறுபடியும் press பண்ணுங்க / 'resume' சொல்லுங்க"
        if paused else "▶️ Resume ஆச்சு, அதே எடத்துல இருந்து தொடருது")
    speak_async("Paused" if paused else "Resumed")

def on_esc_press(event=None):
    # Ore Esc app-kku pogum (menu/dialog close). 1.2s-kulla rendu
    # Esc-na mattum hard cut. Apram resume work aagaadhu.
    now = time.time()
    if now - _ESC_LAST_PRESS[0] < 1.2:
        _ESC_LAST_PRESS[0] = 0.0
        with ACTIVE_LOCK:
            active = bool(ACTIVE_TASKS)
        if active:
            trigger_stop("Esc ரெண்டு தடவ, task cut")
    else:
        _ESC_LAST_PRESS[0] = now

def trigger_stop(reason="பயனரால் நிறுத்தப்பட்டது"):
    # Hard kill: resume/continue work aagaadhu, pudhu prompt dhaan.
    global LAST_TASK_KILLED
    LAST_TASK_KILLED = True
    STOP_EVENT.set()
    with ACTIVE_LOCK:
        for ctx in list(ACTIVE_TASKS.values()):
            ctx.killed = True
            ctx.paused = False
            ctx.resume_event.set()
            ctx.stop_event.set()
    with QUEUE_LOCK:
        queued = [c for c, _r in list(TASK_QUEUE) + list(BG_QUEUE)]
        TASK_QUEUE.clear()
        BG_QUEUE.clear()
    with ACTIVE_LOCK:
        for ctx in queued:
            ACTIVE_TASKS.pop(ctx.id, None)
    bus.set_pause_state.emit(False)
    bus.update_status.emit(f"⛔ {reason}. Resume வேலை செய்யாது, புது prompt குடுங்க")
    speak_async("Stopped")

FALLBACK_GEMINI_MODELS = [
    "gemini-helium",
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.5-pro",
]

def _model_sort_key(name):
    # Puthu version mela varanum: gemini-3.5 > gemini-2.5, latest alias-um mela
    nums = [int(n) for n in re.findall(r"\d+", name)]
    # Number illaadha puthu peru model (gemini-helium maari) ellaathukum mela.
    version = tuple((nums + [0, 0, 0])[:3]) if nums else (99, 0, 0)
    latest = 1 if "latest" in name else 0
    tier = 0 if "lite" in name else 1  # ore version-la flash, lite-ku mela
    return (version, latest, tier, name)

def fetch_gemini_models(api_key):
    # Google kitta irundhe list edukkurom, puthu model vandhaalum thaana varum.
    try:
        list_client = genai.Client(api_key=api_key)
        found = []
        for m in list_client.models.list():
            raw_name = str(getattr(m, "name", "") or "")
            short = raw_name.split("/")[-1].strip()
            if not short.startswith("gemini-"):
                continue
            actions = (getattr(m, "supported_actions", None)
                       or getattr(m, "supported_generation_methods", None) or [])
            if actions and "generateContent" not in actions:
                continue
            # Agent-ku thevaiyillaadha model ellam filter
            if any(bad in short for bad in ("embedding", "imagen", "veo", "tts",
                                            "live", "audio", "robotics", "image")):
                continue
            if short not in found:
                found.append(short)
            if len(found) >= 200:
                break
        found.sort(key=_model_sort_key, reverse=True)
        return found, ""
    except Exception as e:
        return [], str(e)

def validate_api_key(key: str, model=None):
    # generate_content "hi" anuppina API call waste. models.get vechu check.
    model = (model or current_model() or "").strip()
    try:
        test_client = genai.Client(api_key=key)
        test_client.models.get(model=model)
        return True, test_client, ""
    except Exception as e:
        return False, None, str(e)

class ApiKeyDialog(QDialog):
    models_loaded = pyqtSignal(list, str)

    def __init__(self, parent=None, existing_key="", current_model="", current_thinking="auto", existing_keys=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - API Key + Model அமைப்பு")
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.setFixedSize(580, 430)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Gemini API Keys — ஒரு line-க்கு ஒரு key, 2-3 key போடலாம்:\nமுதல் key quota முடிஞ்சா தானா அடுத்த key-க்கு மாறும்."))
        self.key_input = QTextEdit()
        self.key_input.setPlaceholderText("AIza... (முதல் key)\nAIza... (இரண்டாவது key)")
        self.key_input.setFixedHeight(78)
        _keys = [k for k in (existing_keys or []) if str(k).strip()]
        if existing_key and existing_key not in _keys: _keys.insert(0, existing_key)
        self.key_input.setPlainText("\n".join(_keys))
        layout.addWidget(self.key_input)
        self.key_count = QLabel(""); self.key_count.setStyleSheet("color: #64748b;")
        layout.addWidget(self.key_count)
        self.key_input.textChanged.connect(self._update_key_count); self._update_key_count()

        layout.addWidget(QLabel("Gemini Model (dropdown-ல choose பண்ணுங்க, இல்ல type பண்ணுங்க):"))
        model_row = QHBoxLayout()
        self.model_box = QComboBox()
        self.model_box.setEditable(True)  # puthu model type panniyum podalaam
        self.model_box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.model_box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        items = list(FALLBACK_GEMINI_MODELS)
        if current_model and current_model not in items:
            items.insert(0, current_model)
        self.model_box.addItems(items)
        if current_model:
            self.model_box.setCurrentText(current_model)
        self.refresh_btn = QPushButton("🔄 Model list")
        self.refresh_btn.setToolTip("Google-கிட்ட இருந்து latest model list எடு")
        self.refresh_btn.clicked.connect(self.refresh_models)
        model_row.addWidget(self.model_box)
        model_row.addWidget(self.refresh_btn)
        layout.addLayout(model_row)

        layout.addWidget(QLabel("Thinking Level (ella model-kum, puthu model-kum):"))
        self.thinking_box = QComboBox()
        for value, label in THINKING_OPTIONS:
            self.thinking_box.addItem(label, value)
        idx = self.thinking_box.findData(current_thinking or "auto")
        self.thinking_box.setCurrentIndex(idx if idx >= 0 else 0)
        layout.addWidget(self.thinking_box)

        self.info_label = QLabel("Model list தானா load ஆகும். புது model வந்தாலும் இங்க வரும்.")
        self.info_label.setWordWrap(True)
        self.info_label.setStyleSheet("color: #64748b;")
        layout.addWidget(self.info_label)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("✅ Save")
        save_btn.setDefault(True)
        save_btn.clicked.connect(self.accept)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

        self.models_loaded.connect(self._on_models_loaded)
        self.model_box.currentTextChanged.connect(
            lambda t: self.info_label.setText(
                f"Select பண்ண model: {t.strip()} — Save பண்ணா இது தான் work ஆகும்.")
            if t.strip() else None)
        if existing_key:
            QTimer.singleShot(100, self.refresh_models)

    def keys(self):
        out = []
        for line in self.key_input.toPlainText().replace(",", "\n").splitlines():
            k = line.strip().replace(" ", "")
            if k and k not in out: out.append(k)
        return out
    def _update_key_count(self):
        n = len(self.keys())
        self.key_count.setText(f"🔑 {n} key இருக்கு" + (" — quota முடிஞ்சா அடுத்ததுக்கு மாறும்" if n > 1 else ""))
    def refresh_models(self):
        key = (self.keys() or [""])[0]
        if not key:
            self.info_label.setText("முதல்ல API Key போடுங்க, அப்புறம் 🔄 Model list அழுத்துங்க.")
            return
        self.refresh_btn.setEnabled(False)
        self.info_label.setText("⏳ Google-கிட்ட இருந்து model list எடுக்கிறேன்...")
        def _fetch():
            models, err = fetch_gemini_models(key)
            self.models_loaded.emit(models, err)
        threading.Thread(target=_fetch, daemon=True).start()

    def _on_models_loaded(self, models, err):
        self.refresh_btn.setEnabled(True)
        if not models:
            self.info_label.setText(
                f"⚠️ Model list எடுக்க முடியல ({err[:80]}). "
                "Dropdown-ல இருக்கறத choose பண்ணுங்க, இல்ல model பேர type பண்ணுங்க.")
            return
        current = self.model_box.currentText().strip()
        self.model_box.clear()
        self.model_box.addItems(models)
        # User select/type panna model-a refresh maathadhu, adhe dhaan irukkum
        if current and current not in models:
            self.model_box.insertItem(0, current)
        self.model_box.setCurrentText(current or models[0])
        self.info_label.setText(f"✅ {len(models)} model கிடைச்சது. புதுசு வந்தாலும் 🔄 அழுத்தினா வரும்.")

    def values(self):
        keys = self.keys()
        model = self.model_box.currentText().strip().replace("models/", "")
        thinking = self.thinking_box.currentData() or "auto"
        return (keys[0] if keys else ""), model, thinking, keys

def load_or_ask_api_key(parent=None, force_ask=False):
    global client, CONFIG, MODEL_NAME
    api_key = CONFIG.get("api_key", "").strip()

    if api_key and not force_ask:
        client = genai.Client(api_key=api_key)
        return api_key

    while True:
        dlg = ApiKeyDialog(parent, existing_key=api_key, current_model=current_model(),
                           current_thinking=current_thinking_setting(), existing_keys=CONFIG.get("api_keys") or [])
        dlg.raise_()
        dlg.activateWindow()

        if dlg.exec() != QDialog.DialogCode.Accepted:
            if force_ask and client is not None:
                return None
            QMessageBox.warning(parent, "API Key தேவை", "API Key இல்லாமல் ஆப்பை இயக்க முடியாது. ஆப் மூடப்படுகிறது.")
            sys.exit(0)

        entered_key, selected_model, selected_thinking, entered_keys = dlg.values()
        if not entered_key:
            QMessageBox.warning(parent, "காலியான Key", "தயவுசெய்து சரியான Gemini API Key-ஐ உள்ளிடவும்.")
            continue
        if not selected_model:
            QMessageBox.warning(parent, "Model தேவை", "Dropdown-ல ஒரு model choose பண்ணுங்க.")
            continue

        ok, new_client, err = validate_api_key(entered_key, selected_model)
        if ok:
            CONFIG["api_key"] = entered_key
            CONFIG["api_keys"] = entered_keys
            CONFIG["model_name"] = selected_model
            CONFIG["thinking_level"] = selected_thinking
            _THINKING_CAP.pop(selected_model.lower(), None)
            save_config(CONFIG)
            MODEL_NAME = selected_model  # restart illaama udane maarum
            client = new_client
            try:
                bus.update_model.emit(f"{selected_model} • {selected_thinking}")
            except Exception:
                pass
            if force_ask:
                bus.update_status.emit(f"✅ Save ஆச்சு: {selected_model} • thinking {selected_thinking}")
                speak_async("API key and model saved")
            return entered_key
        else:
            QMessageBox.critical(
                parent,
                "Key / Model சரியில்லை",
                f"Key இல்ல model வேலை செய்யல:\n{err[:180]}\n\n"
                "Key சரியா, model பேர் சரியானு பாத்து மறுபடியும் try பண்ணுங்க."
            )

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.04

class SignalBus(QObject):
    draw_highlight = pyqtSignal(int, int, str)
    clear_highlight = pyqtSignal()
    update_status = pyqtSignal(str)
    stream_text = pyqtSignal(str)
    task_ready = pyqtSignal()
    update_model = pyqtSignal(str)
    set_mic_state = pyqtSignal(bool)
    show_popup = pyqtSignal(str, str)
    toggle_bar = pyqtSignal()
    wake_triggered = pyqtSignal()
    confirm_action = pyqtSignal(str, object, list)
    set_agent_panel_visible = pyqtSignal(bool)
    stream_panel_visible = pyqtSignal(bool)
    set_pause_state = pyqtSignal(bool)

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

def shell_open(path_or_app, minimized=False):
    # cmd /c start use பண்ணா CMD panel வரும். ShellExecute-ல வராது.
    if os.name == "nt":
        try:
            show = 7 if minimized else 1  # SW_SHOWMINNOACTIVE / SW_SHOWNORMAL
            shell32 = ctypes.windll.shell32
            shell32.ShellExecuteW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
                                              ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int]
            shell32.ShellExecuteW.restype = ctypes.c_ssize_t
            rc = shell32.ShellExecuteW(None, "open", str(path_or_app), None, None, show)
            if rc > 32:
                return True
        except Exception:
            pass
    try:
        os.startfile(str(path_or_app))
        return True
    except Exception:
        return False

def launch_any_app(app_query, minimized=False):
    q = (app_query or "").lower().strip()
    if not q:
        return False
    canonical = detect_app_in_task(q) or app_query
    tokens = [q, str(canonical).lower()] + APP_EXE_TOKENS.get(canonical, [])
    for name, lnk_path in INSTALLED_APPS.items():
        if any(t and (t == name or t in name) for t in tokens):
            return shell_open(lnk_path, minimized=minimized)
    for token in tokens:
        if token and shell_open(token, minimized=minimized):
            return True
    try:
        # கடைசி வழி: hidden PowerShell, panel தெரியாது
        safe = q.replace("'", "''")
        cmd = f"Start-Process '{safe}'" + (" -WindowStyle Minimized" if minimized else "")
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", cmd],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            **hidden_subprocess_kwargs(),
        )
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

def _target_is_foreground(ctx):
    try:
        if ctx is not None and getattr(ctx, "target_pid", None) and user32 is not None:
            fg = user32.GetForegroundWindow()
            return bool(fg) and win_pid(fg) == ctx.target_pid
    except Exception:
        pass
    return is_target_window_active()

def wait_for_target_window(ctx, timeout=180):
    # User vera app-ku pona, click/type anga poda koodaadhu, task-um
    # mudiya koodaadhu. Target app thirumba munnaadi varra varaikkum
    # amaithiya wait pannu, API call-um pannaadha.
    if ctx is None or getattr(ctx, "background", False):
        return True
    if not getattr(ctx, "target_pid", None) and not CURRENT_APP:
        return True
    if _target_is_foreground(ctx):
        return True
    app = getattr(ctx, "app_name", None) or CURRENT_APP or "target app"
    print(f"[Wait] neenga vera app-la irukeenga, {app} thirumba varra varaikkum "
          "wait panren, click panna maaten", flush=True)
    bus.update_status.emit(f"⏸ வேற app-ல இருக்கீங்க, {app}-க்கு திரும்ப வந்தா தொடரும்")
    started = time.time()
    while time.time() - started < timeout:
        if ctx.stop_event.is_set():
            return False
        time.sleep(0.5)
        if _target_is_foreground(ctx):
            print(f"[Wait] {app} thirumba vandhuduchu, continue panren", flush=True)
            bus.update_status.emit(f"▶️ {app} திரும்ப வந்துடுச்சு, தொடர்றேன்")
            return True
    return False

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
        "Execute a Windows PowerShell command in the background. Use for file/folder work, "
        "system info, and reliable app automation only when it is clearly faster and "
        "verifiable (for example Office COM, InDesign ExtendScript/JSX) ONLY if the user "
        "did not forbid scripts. If the user says GUI only / no script, this tool is "
        "FORBIDDEN for the whole task. Never inspect DeskPilot, its config, API key, "
        "processes, or explore the filesystem during an app task. For PageMaker and "
        "other design apps, work in the GUI like a human operator; do not guess scripts. Also use "
        "for file/folder search, creating directories, copying/moving files, renaming, or reading "
        "text without clicking UI. Prefer Copy-Item over destructive commands. Avoid permanent "
        "deletion unless explicitly asked."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "command": types.Schema(
                type=types.Type.STRING,
                description="The Windows PowerShell command to run."
            ),
            "timeout_seconds": types.Schema(
                type=types.Type.NUMBER,
                description="How long to wait for a script to finish (default 20, max 120). Use more for exports/renders."
            ),
            "intent": types.Schema(type=types.Type.STRING,
                description="why, starting with [step N]"),
            "task_complete": types.Schema(type=types.Type.BOOLEAN,
                description="true ONLY if this command finishes the ENTIRE user task. DeskPilot then ends the task locally, no final confirmation call is wasted."),
            "summary": types.Schema(type=types.Type.STRING,
                description="short Tamil summary if task_complete is true")
        },
        required=["command"],
    ),
)

CLICK_ELEMENT_DECL = types.FunctionDeclaration(
    name="click_element",
    description=(
        "Click a UI element by its #number from the UI ELEMENTS list sent with the "
        "screenshot. Always prefer this over pixel coordinates when the button, field, "
        "checkbox, dropdown or menu item you need is in that list. It is exact, no guessing."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "number": types.Schema(type=types.Type.NUMBER, description="element #number from the UI ELEMENTS list"),
            "intent": types.Schema(type=types.Type.STRING, description="why, short"),
        },
        required=["number"],
    ),
)

RUN_ACTION_BATCH_DECL = types.FunctionDeclaration(
    name="run_action_batch",
    description=(
        "DEFAULT GUI TOOL. From the current screenshot PLUS the full user task, plan the "
        "next chunk of work and run 3 to 24 predictable actions in ANY application with "
        "ONE API call, instead of one call and one screenshot per click. Multiple clicks "
        "ARE allowed when every target is already visible in this screenshot and the layout "
        "will not move, for example: click margin field, type 15, Tab, type 15, Tab, type 15; "
        "click text tool, drag a text box, type the heading, Ctrl+A, click Bold; click three "
        "visible checkboxes then a visible field and type. Coordinates are 0-1000 relative to "
        "the screenshot. You get ONE screenshot after the whole batch. End the batch right "
        "after any action that changes the screen layout: opening a menu, dropdown or dialog, "
        "OK/Cancel, switching page/tab/window, save/open. Mark that action stop_after=true. "
        "Never guess coordinates for things not visible in this screenshot."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "actions": types.Schema(
                type=types.Type.ARRAY,
                description="Ordered actions to execute locally without extra API calls.",
                items=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "action": types.Schema(type=types.Type.STRING, description="click, click_element, double_click, right_click, type, hotkey, drag, scroll, wait, run_local_command"),
                        "x": types.Schema(type=types.Type.NUMBER, description="0-1000 x coordinate"),
                        "y": types.Schema(type=types.Type.NUMBER, description="0-1000 y coordinate"),
                        "destination_x": types.Schema(type=types.Type.NUMBER, description="drag destination x 0-1000"),
                        "destination_y": types.Schema(type=types.Type.NUMBER, description="drag destination y 0-1000"),
                        "text": types.Schema(type=types.Type.STRING, description="text for type action"),
                        "keys": types.Schema(type=types.Type.ARRAY, items=types.Schema(type=types.Type.STRING), description="keys for hotkey, e.g. [ctrl, n]"),
                        "seconds": types.Schema(type=types.Type.NUMBER, description="seconds for wait action"),
                        "direction": types.Schema(type=types.Type.STRING, description="scroll direction up/down"),
                        "amount": types.Schema(type=types.Type.NUMBER, description="scroll amount"),
                        "command": types.Schema(type=types.Type.STRING, description="PowerShell command for run_local_command action"),
                        "number": types.Schema(type=types.Type.NUMBER, description="element #number for click_element action"),
                        "intent": types.Schema(type=types.Type.STRING, description="why this action, short"),
                        "stop_after": types.Schema(type=types.Type.BOOLEAN, description="true if this action opens/closes a menu, dropdown, dialog or window, or switches page/tab. Batch stops after it and you verify the next screenshot."),
                    },
                    required=["action"],
                ),
            ),
            "task_complete": types.Schema(type=types.Type.BOOLEAN,
                description="true ONLY if this batch finishes the ENTIRE user task (all checklist steps). DeskPilot ends locally after it, saving the final confirmation API call."),
            "summary": types.Schema(type=types.Type.STRING,
                description="short Tamil summary if task_complete is true"),
        },
        required=["actions"],
    ),
)

def execute_local_command(command, timeout=20):
    low_cmd = command.lower()
    if "sendkeys" in low_cmd:
        return {"status": "error",
                "output": ("SendKeys is blocked: it types into whatever window "
                           "the user is using. Use the hotkey tool instead.")}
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
        timeout = min(120, max(5, int(timeout or 20)))
    except Exception:
        timeout = 20
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", command],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            **hidden_subprocess_kwargs(),
        )
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        combined = f"{out}\n{err}".strip()
        if len(combined) > 2000:
            combined = combined[:2000] + "\n...[truncated]"
        if proc.returncode == 0:
            return {"status": "success", "output": combined or "Command completed successfully."}
        return {"status": "error", "output": combined or f"Exit code {proc.returncode}"}
    except subprocess.TimeoutExpired:
        # GUI app-ஐ நேரடியா start பண்ணா PowerShell app மூடுற வரை wait பண்ணும்.
        # அது error இல்லை, app திறந்திருக்கலாம். Screenshot-ல check பண்ண சொல்லு.
        return {"status": "success", "output": f"Command still running after {timeout}s (a GUI app or long script may still be running). Check the screenshot. To launch apps use Start-Process."}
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

        subprocess.run(
            [str(driver_executable), str(driver_cli), "install", "chromium"],
            env=env,
            check=True,
            **hidden_subprocess_kwargs(),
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
        print(f"[Wake Word]: vosk={'இருக்கு' if VoskModel else 'இல்லை (pip install vosk)'}, model folder={'இருக்கு' if os.path.exists(VOSK_MODEL_DIR) else 'இல்லை: ' + VOSK_MODEL_DIR}", flush=True)
        return

    try:
        model = VoskModel(VOSK_MODEL_DIR)
        rec = KaldiRecognizer(model, 16000)
        bus.update_status.emit(f"👂 Offline Wake Word தயார்! '{WAKE_WORDS[0]}' எனக் கூப்பிடலாம்")

        last_wake = [0.0]
        def _check(text, partial=False):
            if any(w in text for w in WAKE_WORDS) and time.time() - last_wake[0] > 3:
                last_wake[0] = time.time()
                print(f"[Offline Wake Word கேட்டது{' (partial)' if partial else ''}]: {text}", flush=True)
                rec.Reset(); bus.wake_triggered.emit()
        def callback(indata, frames, time_info, status):
            if not WAKE_ENABLED or bar_ref.is_recording or LIVE_CHAT_RUNNING:
                return
            if rec.AcceptWaveform(bytes(indata)):
                _check((json.loads(rec.Result()).get("text") or "").lower().strip())
            else:
                _check((json.loads(rec.PartialResult()).get("partial") or "").lower().strip(), partial=True)

        with sd.RawInputStream(samplerate=16000, blocksize=8000, dtype='int16', channels=1, callback=callback):
            while True:
                time.sleep(0.2)
    except Exception as e:
        print(f"[Offline Wake Word பிழை]: {e}", flush=True)

# ==========================================
# 6. Universal UI Automation & Clipboard Q&A
# ==========================================
def _collect_ui_elements(max_items=40):
    elements = []
    win = auto.GetForegroundControl()
    if not win:
        return []
    try:
        screen_w, screen_h = pyautogui.size()
    except Exception:
        screen_w, screen_h = 1920, 1080
    wanted = ["ButtonControl", "EditControl", "ComboBoxControl",
              "CheckBoxControl", "RadioButtonControl", "TabItemControl",
              "MenuItemControl", "ListItemControl", "HyperlinkControl"]
    seen = set()
    for ctrl, depth in auto.WalkControl(win, maxDepth=4):
        if len(elements) >= max_items:
            break
        ctype = ctrl.ControlTypeName
        if ctype not in wanted:
            continue
        name = (ctrl.Name or "").strip()
        if not name and ctype not in ("EditControl", "ComboBoxControl"):
            continue
        rect = ctrl.BoundingRectangle
        if rect.width() <= 0 or rect.height() <= 0:
            continue
        cx = int((rect.left + rect.right) / 2 / screen_w * 1000)
        cy = int((rect.top + rect.bottom) / 2 / screen_h * 1000)
        key = (ctype, name, cx, cy)
        if key in seen:
            continue
        seen.add(key)
        value = ""
        try:
            vp = ctrl.GetValuePattern()
            value = str(vp.Value or "").strip() if vp else ""
        except Exception:
            pass
        if not value:
            try:
                value = str(ctrl.LegacyIAccessiblePattern.Value or "").strip()
            except Exception:
                value = ""
        elements.append({"n": len(elements) + 1,
                         "type": ctype.replace("Control", ""),
                         "name": name[:50], "value": value[:60],
                         "x": cx, "y": cy})
    return elements

def get_active_ui_elements(max_items=40, ctx=None):
    # Freefall idea: pixel guess pannaama button/field-a #number vechu click.
    # Aana PageMaker maari pazhaya app main window-la UIA scan romba slow.
    # Dialog/menu-la mattum scan, main document window-la skip.
    # Scan 1.5s mela pona niruthi, andha window-ku marupadiyum scan pannaadhu.
    started = time.time()
    try:
        hwnd = user32.GetForegroundWindow() if user32 is not None else None
        cls = win_class(hwnd) if hwnd else ""
        title = win_title(hwnd) if hwnd else ""
    except Exception:
        hwnd, cls, title = None, "", ""
    dialog_like = cls in (
        "#32770", "#32768", "CabinetWClass", "ExploreWClass",
        "Chrome_WidgetWin_1", "MozillaWindowClass",
        "ApplicationFrameWindow", "Windows.UI.Core.CoreWindow") or any(
        k in title.lower() for k in (
            "new document", "document setup", "save", "open", "export",
            "preferences", "options", "settings", "missing fonts",
            "font matching", "print", "character", "paragraph",
            "task manager", "file explorer", "control panel",
            "select file", "browse", "properties", "sign in", "login"))
    if not dialog_like:  # dialog / menu mattum, main canvas-la scan waste
        if ctx is not None:
            ctx.ui_elements = []
            ctx.ui_cache_key = None
        return []
    cache_key = (hwnd, title)
    if (ctx is not None and ctx.ui_cache_key == cache_key and ctx.ui_elements
            and time.time() - getattr(ctx, "ui_cache_at", 0) < 1.5):
        return ctx.ui_elements
    if ctx is not None and ctx.uia_skip_key == cache_key:
        return []
    result = {}
    def _run():
        try:
            result["elements"] = _collect_ui_elements(max_items)
        except Exception:
            result["elements"] = []
    worker = threading.Thread(target=_run, daemon=True)
    worker.start()
    worker.join(1.5 if cls in ("#32770", "#32768") else 0.8)
    if worker.is_alive():
        print("[Timing] UI scan slow, skip panninen (1.5s mela)", flush=True)
        if ctx is not None:
            ctx.uia_skip_key = cache_key
            ctx.ui_elements = []
        return []
    elements = result.get("elements") or []
    print(f"[Timing] UI scan {int((time.time() - started) * 1000)}ms, "
          f"{len(elements)} element", flush=True)
    if ctx is not None:
        ctx.ui_elements = elements
        ctx.ui_cache_key = cache_key
        ctx.ui_cache_at = time.time()
    return elements

def format_ui_elements(elements):
    if not elements:
        return ""
    lines = [f"#{e['n']} {e['type']} {e['name']!r}"
             + (f" = {e['value']!r}" if e.get("value") else "")
             for e in elements]
    return ("\nUI ELEMENTS in this screenshot (prefer click_element with the "
            "#number over guessing pixel coordinates): " + "; ".join(lines))

def run_clipboard_qa():
    text = (pyperclip.paste() or "").strip()
    if not text:
        bus.update_status.emit("⚠️ Clipboard காலியாக உள்ளது! முதலில் ஏதேனும் text-ஐ Copy செய்யவும்.")
        return
    bus.update_status.emit("⏳ Clipboard ஆய்வு செய்யப்படுகிறது...")
    try:
        resp = generate_simple(
            f"Explain, fix, or translate this text clearly in Tamil (keep technical terms in English):\n\n{text[:3000]}"
        )
        ans = (resp.text or "").strip()
        bus.show_popup.emit(f"{APP_NAME} - Clipboard / Q&A பதில்", ans or "பதில் கிடைக்கவில்லை.")
        bus.update_status.emit("✅ Clipboard Q&A முடிந்தது!")
    except Exception as e:
        bus.update_status.emit(f"Q&A பிழை: {str(e)[:35]}")

# ==========================================
# 6b. Drag & Drop File Actions
# ==========================================
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tiff"}
TEXT_EXTS = {".txt", ".md", ".csv", ".json", ".log", ".py", ".js", ".html", ".xml", ".ini"}

def unique_output_path(path, suffix, ext):
    folder = os.path.dirname(os.path.abspath(path))
    stem = os.path.splitext(os.path.basename(path))[0]
    candidate = os.path.join(folder, f"{stem}{suffix}{ext}")
    n = 2
    while os.path.exists(candidate):
        candidate = os.path.join(folder, f"{stem}{suffix}_{n}{ext}")
        n += 1
    return candidate

def convert_image_file(path, target_ext):
    """Image -> JPG/PNG/WEBP. PDF -> ஒவ்வொரு page-உம் தனி image (PyMuPDF இருந்தா)."""
    ext = os.path.splitext(path)[1].lower()
    outputs = []
    if ext == ".pdf":
        if fitz is None:
            raise RuntimeError("PDF மாத்த PyMuPDF வேணும்: pip install PyMuPDF")
        doc = fitz.open(path)
        for i, page in enumerate(doc, start=1):
            pix = page.get_pixmap(dpi=200)
            out = unique_output_path(path, f"_page{i}", target_ext)
            if target_ext == ".jpg":
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                img.save(out, "JPEG", quality=90)
            else:
                pix.save(out)
            outputs.append(out)
        doc.close()
        return outputs
    if ext not in IMAGE_EXTS:
        raise RuntimeError(f"{ext} file-ஐ image-ஆ மாத்த முடியாது")
    img = Image.open(path)
    if target_ext == ".jpg":
        img = img.convert("RGB")
        out = unique_output_path(path, "", ".jpg")
        img.save(out, "JPEG", quality=92)
    elif target_ext == ".png":
        out = unique_output_path(path, "", ".png")
        img.save(out, "PNG")
    else:
        out = unique_output_path(path, "", ".webp")
        img.save(out, "WEBP", quality=90)
    return [out]

def gemini_ask_about_image(path, prompt):
    ext = os.path.splitext(path)[1].lower()
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
            ".webp": "image/webp", ".bmp": "image/bmp", ".gif": "image/gif"}.get(ext, "image/jpeg")
    with open(path, "rb") as f:
        data = f.read()
    resp = generate_simple(
        [prompt, types.Part.from_bytes(data=data, mime_type=mime)],
    )
    return (resp.text or "").strip()

def extract_text_from_file(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in TEXT_EXTS:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    if ext == ".pdf":
        if fitz is None:
            raise RuntimeError("PDF text எடுக்க PyMuPDF வேணும்: pip install PyMuPDF")
        doc = fitz.open(path)
        text = "\n\n".join(page.get_text() for page in doc).strip()
        doc.close()
        if text:
            return text
        # Scan PDF: முதல் page-ஐ image-ஆ மாத்தி OCR
        doc = fitz.open(path)
        pix = doc[0].get_pixmap(dpi=200)
        tmp = unique_output_path(path, "_ocr_tmp", ".png")
        pix.save(tmp)
        doc.close()
        try:
            return gemini_ask_about_image(tmp, "Extract all text from this page exactly as written. Keep the original language and line breaks.")
        finally:
            try:
                os.remove(tmp)
            except Exception:
                pass
    if ext in IMAGE_EXTS:
        return gemini_ask_about_image(path, "Extract all text from this image exactly as written (OCR). Keep the original language and line breaks. If there is no text, describe the image briefly in Tamil.")
    raise RuntimeError(f"{ext} file-ல இருந்து text எடுக்க இன்னும் support இல்லை")

def process_dropped_files(paths, action, custom=""):
    # Folder போட்டா உள்ள இருக்கிற file-களை எடு (ஒரு level மட்டும்)
    files = []
    for path in paths:
        if os.path.isdir(path):
            files.extend(os.path.join(path, n) for n in sorted(os.listdir(path))
                         if os.path.isfile(os.path.join(path, n)))
        elif os.path.isfile(path):
            files.append(path)
    if not files:
        bus.update_status.emit("⚠️ File எதுவும் கிடைக்கல.")
        return

    if action == "custom":
        listing = "\n".join(files)
        run_task_async(f"{custom}\n\nFiles:\n{listing}", force_bg=True)
        return

    bus.update_status.emit(f"⏳ {len(files)} file வேலை நடக்குது...")
    results = []
    for path in files:
        name = os.path.basename(path)
        try:
            if action in ("jpg", "png", "webp"):
                outs = convert_image_file(path, f".{action}")
                results.append(f"✅ {name} → " + ", ".join(os.path.basename(o) for o in outs))
            elif action == "text":
                text = extract_text_from_file(path)
                out = unique_output_path(path, "_text", ".txt")
                with open(out, "w", encoding="utf-8") as f:
                    f.write(text)
                results.append(f"✅ {name} → {os.path.basename(out)}\n\n{text[:1500]}")
            elif action == "tamil":
                text = extract_text_from_file(path)
                resp = generate_simple(
                    f"Translate this into natural Tamil. Keep names, numbers and technical terms as they are:\n\n{text[:6000]}",
                )
                translated = (resp.text or "").strip()
                out = unique_output_path(path, "_tamil", ".txt")
                with open(out, "w", encoding="utf-8") as f:
                    f.write(translated)
                results.append(f"✅ {name} → {os.path.basename(out)}\n\n{translated[:1500]}")
            elif action == "explain":
                ext = os.path.splitext(path)[1].lower()
                if ext in IMAGE_EXTS:
                    ans = gemini_ask_about_image(path, "Explain what is in this image clearly in Tamil. Read any text in it too.")
                else:
                    text = extract_text_from_file(path)
                    resp = generate_simple(
                        f"Summarize and explain this clearly in Tamil:\n\n{text[:6000]}",
                    )
                    ans = (resp.text or "").strip()
                results.append(f"📄 {name}\n\n{ans}")
        except Exception as e:
            results.append(f"❌ {name}: {e}")

    bus.show_popup.emit(f"{APP_NAME} - File வேலை முடிந்தது", "\n\n---\n\n".join(results))
    bus.update_status.emit("✅ File வேலை முடிந்தது!")
    speak_async("Done")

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

class ScheduleDialog(QDialog):
    """⏰ Scheduled task சேர் / நீக்கு / ON-OFF / இப்பவே run பண்ணு."""
    def __init__(self, parent=None, prefill_task=""):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Scheduled Tasks ⏰")
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(560, 420)
        lay = QVBoxLayout()

        self.list_box = QListWidget()
        lay.addWidget(QLabel("Schedule பண்ணின task-கள்:"))
        lay.addWidget(self.list_box)

        form = QFormLayout()
        self.task_box = QComboBox()
        self.task_box.setEditable(True)
        self.task_box.addItems(list(reversed(load_history()))[:15])
        self.task_box.setCurrentText(prefill_task)
        form.addRow("Task:", self.task_box)

        self.repeat_box = QComboBox()
        self.repeat_box.addItem("தினமும் (Daily)", "daily")
        self.repeat_box.addItem("ஒரு தடவை (Once)", "once")
        self.repeat_box.addItem("ஒவ்வொரு X நிமிஷமும் (Interval)", "interval")
        form.addRow("Repeat:", self.repeat_box)

        self.time_edit = QTimeEdit(QTime(9, 0))
        self.time_edit.setDisplayFormat("HH:mm")
        form.addRow("நேரம்:", self.time_edit)

        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 1440)
        self.interval_spin.setValue(30)
        self.interval_spin.setSuffix(" நிமிஷம்")
        form.addRow("Interval:", self.interval_spin)
        lay.addLayout(form)

        btn_row = QHBoxLayout()
        add_btn = QPushButton("➕ சேர்")
        add_btn.clicked.connect(self.add_item)
        toggle_btn = QPushButton("ON / OFF")
        toggle_btn.clicked.connect(self.toggle_item)
        run_btn = QPushButton("▶ இப்பவே செய்")
        run_btn.clicked.connect(self.run_item_now)
        del_btn = QPushButton("🗑 நீக்கு")
        del_btn.clicked.connect(self.delete_item)
        close_btn = QPushButton("மூடு")
        close_btn.clicked.connect(self.accept)
        for b in (add_btn, toggle_btn, run_btn, del_btn, close_btn):
            btn_row.addWidget(b)
        lay.addLayout(btn_row)
        self.setLayout(lay)
        self.refresh()

    def refresh(self):
        self.schedules = load_schedules()
        self.list_box.clear()
        for item in self.schedules:
            self.list_box.addItem(describe_schedule(item))
        if not self.schedules:
            self.list_box.addItem("(இன்னும் schedule எதுவும் இல்லை)")

    def selected(self):
        idx = self.list_box.currentRow()
        if 0 <= idx < len(self.schedules):
            return idx, self.schedules[idx]
        return None, None

    def add_item(self):
        task = self.task_box.currentText().strip()
        if not task:
            QMessageBox.warning(self, "Task இல்லை", "முதலில் task-ஐ எழுதுங்க.")
            return
        item = add_schedule(
            task,
            time_str=self.time_edit.time().toString("HH:mm"),
            repeat=self.repeat_box.currentData(),
            interval_min=self.interval_spin.value(),
        )
        bus.update_status.emit(f"⏰ Schedule சேர்த்தாச்சு: {describe_schedule(item)}")
        self.refresh()

    def toggle_item(self):
        idx, item = self.selected()
        if item is None:
            return
        item["enabled"] = not item.get("enabled", True)
        save_schedules(self.schedules)
        self.refresh()
        self.list_box.setCurrentRow(idx)

    def delete_item(self):
        idx, item = self.selected()
        if item is None:
            return
        del self.schedules[idx]
        save_schedules(self.schedules)
        self.refresh()

    def run_item_now(self):
        idx, item = self.selected()
        if item is None:
            return
        save_history(item["task"])
        self.accept()
        run_task_async(item["task"])

class FileActionDialog(QDialog):
    """File drag & drop பண்ணா என்ன செய்யணும்னு கேக்கும்."""
    ACTIONS = [
        ("🖼 JPG ஆக்கு", "jpg"),
        ("🖼 PNG ஆக்கு", "png"),
        ("🖼 WEBP ஆக்கு", "webp"),
        ("📝 Text எடு (OCR)", "text"),
        ("🌐 Tamil-ல மாத்து", "tamil"),
        ("💡 சுருக்கம் / விளக்கம்", "explain"),
        ("✍️ நானே சொல்றேன் (custom command)", "custom"),
    ]
    def __init__(self, paths, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - File என்ன செய்யணும்?")
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(480, 260)
        lay = QVBoxLayout()
        names = "\n".join(f"• {os.path.basename(x)}" for x in paths[:8])
        if len(paths) > 8:
            names += f"\n• ... இன்னும் {len(paths) - 8} file"
        lay.addWidget(QLabel(names))

        self.action_box = QComboBox()
        for label, value in self.ACTIONS:
            self.action_box.addItem(label, value)
        lay.addWidget(self.action_box)

        self.custom_box = QLineEdit()
        self.custom_box.setPlaceholderText("எ.கா: இந்த file-களை Desktop-ல backup folder-க்கு copy பண்ணு")
        self.custom_box.setEnabled(False)
        self.action_box.currentIndexChanged.connect(
            lambda: self.custom_box.setEnabled(self.action_box.currentData() == "custom"))
        lay.addWidget(self.custom_box)

        btn_row = QHBoxLayout()
        ok_btn = QPushButton("▶ செய்")
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("வேண்டாம்")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(ok_btn)
        btn_row.addWidget(cancel_btn)
        lay.addLayout(btn_row)
        self.setLayout(lay)

class ControlBar(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle(f"{APP_NAME} - Universal AI Agent")
        # Panel width FIXED. Status comment evlo perusa irundhaalum
        # panel perusaagadhu, close/minimize eppovum screen-kulla theriyum.
        screen = QApplication.primaryScreen()
        avail_w = screen.availableGeometry().width() if screen else 900
        panel_w = max(620, min(860, avail_w - 32))
        self.setGeometry(40, 40, panel_w, 155)
        self.setFixedWidth(panel_w)
        self.setFixedHeight(155)
        self.setAcceptDrops(True)

        # WindowStaysOnTopHint-e panel-a mela vechukkum. Timer-la
        # raise_() panna vera topmost window-oda sanda pottu flicker aagum.
        self.keep_top_timer = QTimer(self)
        self.keep_top_timer.timeout.connect(self.keep_on_top)

        self.is_recording = False
        self.sample_rate = 16000

        main_layout = QVBoxLayout()

        self.status_label = QLabel(f"தயார்! டைப் / 🎤 பேசு / 'Hey DeskPilot' (மறைக்க: {TOGGLE_HOTKEY} | cut: Esc ரெண்டு தடவ)")
        self.status_label.setStyleSheet("color: #38bdf8; font-weight: bold;")
        self.status_label.setWordWrap(True)
        # Text length layout-a izhuthu panel-a perusaakka koodadhu
        self.status_label.setSizePolicy(QSizePolicy.Policy.Ignored,
                                        QSizePolicy.Policy.Fixed)
        self.status_label.setFixedHeight(38)
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignLeft
                                       | Qt.AlignmentFlag.AlignTop)
        main_layout.addWidget(self.status_label)

        row = QHBoxLayout()
        self.input_box = HistoryLineEdit()
        self.input_box.setPlaceholderText("எ.கா: Open PageMaker, draw... (background-ல ஓடும்) | bg: <task> | schedule daily 09:00 backup")
        self.input_box.setAcceptDrops(False)  # drop parent-க்கு போகணும்
        self.input_box.setMinimumWidth(120)
        self.input_box.setSizePolicy(QSizePolicy.Policy.Expanding,
                                     QSizePolicy.Policy.Fixed)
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
        self.stop_btn.setToolTip("ஒரு press: உடனே pause. மறுபடியும் press: resume. Esc ரெண்டு தடவ: task cut, resume வேலை செய்யாது")
        self.stop_btn.setFixedWidth(40)
        self.stop_btn.setStyleSheet("background:#b91c1c; color:white; font-weight:bold; padding:6px; border-radius:4px;")
        self.stop_btn.clicked.connect(lambda: trigger_pause_toggle())

        self.key_btn = QPushButton("🔑")
        self.key_btn.setToolTip("Gemini API Key + Model மாற்ற")
        self.key_btn.setFixedWidth(40)
        self.key_btn.setStyleSheet("background:#334155; color:white; font-weight:bold; padding:6px; border-radius:4px;")
        self.key_btn.clicked.connect(lambda: load_or_ask_api_key(self, force_ask=True))

        self.history_btn = QPushButton("↻")
        self.history_btn.setToolTip("பழைய task-ஐ மறுபடியும் செய் (History)")
        self.history_btn.setFixedWidth(40)
        self.history_btn.setStyleSheet("background:#0e7490; color:white; font-weight:bold; padding:6px; border-radius:4px;")
        self.history_btn.clicked.connect(self.show_history_menu)

        self.schedule_btn = QPushButton("⏰")
        self.schedule_btn.setToolTip("Scheduled task: தினமும் / ஒரு தடவை / ஒவ்வொரு X நிமிஷமும்")
        self.schedule_btn.setFixedWidth(40)
        self.schedule_btn.setStyleSheet("background:#b45309; color:white; font-weight:bold; padding:6px; border-radius:4px;")
        self.schedule_btn.clicked.connect(self.open_schedule_dialog)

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
        row.addWidget(self.history_btn)
        row.addWidget(self.schedule_btn)
        row.addWidget(self.tray_btn)
        main_layout.addLayout(row)

        opt_row = QHBoxLayout()
        self.autostart_cb = QCheckBox("Auto-Start")
        self.autostart_cb.setToolTip("Windows ஆன் ஆகும்போது தானாகத் தொடங்கு")
        self.autostart_cb.setChecked(is_autostart_enabled())
        self.autostart_cb.stateChanged.connect(lambda s: set_autostart(s == Qt.CheckState.Checked.value))

        self.wake_cb = QCheckBox("Wake Word")
        self.wake_cb.setToolTip("Offline Wake Word ('Hey DeskPilot')")
        self.wake_cb.setChecked(WAKE_ENABLED)
        self.wake_cb.stateChanged.connect(self.toggle_wake_word)

        self.bg_cb = QCheckBox("🪟 Background mode")
        self.bg_cb.setToolTip("ON பண்ணா எல்லா task-உம் background window-ல ஓடும். OFF-லயும் app பேர் சொன்ன பெரிய task தானா background போகும்.")
        self.bg_cb.setChecked(BG_MODE_DEFAULT)
        self.bg_cb.stateChanged.connect(self.toggle_bg_mode)

        self.voice_cb = QCheckBox("🔊 பேசு")
        self.voice_cb.setToolTip("AI வேலை ஆரம்பிக்கும் போதும் முடியும் போதும் பேசும்")
        self.voice_cb.setChecked(TTS_ENABLED)
        self.voice_cb.stateChanged.connect(self.toggle_tts)

        opt_row.addWidget(self.autostart_cb)
        opt_row.addWidget(self.wake_cb)
        opt_row.addWidget(self.bg_cb)
        opt_row.addWidget(self.voice_cb)
        self.live_cb = QCheckBox("⚡ Live")
        self.live_cb.setToolTip("Gemini Live: screen + voice தொடர்ந்து stream ஆகும், round trip wait இல்ல. Fail ஆனா பழைய முறைக்கே போகும்")
        self.live_cb.setChecked(LIVE_MODE)
        self.live_cb.stateChanged.connect(self.toggle_live_mode)
        opt_row.addWidget(self.live_cb)
        self.duplex_cb = QCheckBox("🎙 Duplex")
        self.duplex_cb.setToolTip("gemini-live-duplex-1 test: pesum podhum mic on, naduvula pesalaam. Headset nalladhu")
        self.duplex_cb.setChecked(DUPLEX_MODE)
        self.duplex_cb.stateChanged.connect(self.toggle_duplex_mode)
        opt_row.addWidget(self.duplex_cb)
        opt_row.addStretch()
        self.model_label = QLabel(f"🤖 {current_model()} • {current_thinking_setting()}")
        self.model_label.setToolTip(f"இப்ப work ஆகுற model: {current_model()}")
        self.model_label.setStyleSheet("color: #94a3b8; font-weight: bold;")
        self.model_label.setMaximumWidth(280)
        self.model_label.setSizePolicy(QSizePolicy.Policy.Ignored,
                                       QSizePolicy.Policy.Fixed)
        opt_row.addWidget(self.model_label)
        main_layout.addLayout(opt_row)

        self.setLayout(main_layout)
        self.setup_tray()

        bus.update_status.connect(self.set_status_text)
        bus.stream_text.connect(self.set_status_text)
        bus.task_ready.connect(self.on_task_ready)
        bus.update_model.connect(self.set_model_label)
        bus.set_mic_state.connect(self.update_mic_ui)
        bus.show_popup.connect(self.show_qa_popup)
        bus.toggle_bar.connect(self.toggle_visibility)
        bus.wake_triggered.connect(self.on_wake_word)
        bus.confirm_action.connect(self.handle_confirm_dialog)
        bus.set_agent_panel_visible.connect(self.set_agent_panel_visible)
        bus.stream_panel_visible.connect(self.set_stream_panel_visible)
        bus.set_pause_state.connect(
            lambda p: self.stop_btn.setText("▶️" if p else "🛑"))

    def on_task_ready(self):
        # Oru task mudinjiduchu, adutha task-ku ready.
        self.show()
        self.raise_()
        self.activateWindow()
        self.input_box.setEnabled(True)
        self.input_box.setFocus()

    def toggle_tts(self, state):
        global TTS_ENABLED, CONFIG
        TTS_ENABLED = (state == Qt.CheckState.Checked.value)
        CONFIG["tts_enabled"] = TTS_ENABLED
        save_config(CONFIG)
        bus.update_status.emit("🔊 AI பேசும்" if TTS_ENABLED else "🔇 AI பேசாது")
        if TTS_ENABLED:
            speak_async("சரி, இனிமே நான் பேசுவேன்",
                        "Sari, inime naan pesuven")

    def set_stream_panel_visible(self, visible):
        # Task naduvula panel-a show/hide panna blink aagum. Ippo
        # task start-la hide, end-la show mattum dhaan.
        if visible == self.isVisible():
            return
        if visible:
            self.show()
        else:
            self.hide()

    def set_agent_panel_visible(self, visible):
        # Foreground task nerathula DeskPilot window screenshot-la vara koodaadhu.
        # Illana model adha close/minimize panna try panni step waste pannum.
        if visible:
            if not self.isVisible():
                self.show()
            self.raise_()
            self.activateWindow()
            self.input_box.setEnabled(True)
            self.input_box.setFocus()
        else:
            for w in QApplication.topLevelWidgets():
                if w.isVisible():
                    w.hide()

    def set_model_label(self, name):
        self.model_label.setText(f"🤖 {name}")
        self.model_label.setToolTip(f"இப்ப work ஆகுற model: {name}")

    def set_status_text(self, text):
        # Comment evlo perusa irundhaalum panel width maaradhu.
        # 2 line-ku mela cut aagum, full comment hover panna tooltip-la theriyum.
        text = str(text or "")
        self.status_label.setToolTip(text)
        display = text if len(text) <= 190 else text[:187] + "..."
        self.status_label.setText(display)

    # ---- History repeat + Schedule ----
    def show_history_menu(self):
        hist = list(reversed(load_history()))[:15]
        menu = QMenu(self)
        if not hist:
            act = QAction("(history காலி)", self)
            act.setEnabled(False)
            menu.addAction(act)
        for task in hist:
            label = task if len(task) <= 60 else task[:57] + "..."
            act = QAction(f"↻ {label}", self)
            act.triggered.connect(lambda checked=False, t=task: run_task_async(t))
            menu.addAction(act)
        menu.addSeparator()
        sched_act = QAction("⏰ இதுல ஒண்ணை schedule பண்ணு...", self)
        sched_act.triggered.connect(self.open_schedule_dialog)
        menu.addAction(sched_act)
        menu.exec(self.history_btn.mapToGlobal(self.history_btn.rect().bottomLeft()))

    def open_schedule_dialog(self):
        prefill = self.input_box.text().strip()
        if not prefill:
            hist = load_history()
            prefill = hist[-1] if hist else ""
        ScheduleDialog(self, prefill_task=prefill).exec()

    # ---- Drag & Drop ----
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.set_status_text("📂 விடுங்க! File-ஐ என்ன செய்யணும்னு கேக்கிறேன்...")
        else:
            event.ignore()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile()]
        event.acceptProposedAction()
        if not paths:
            return
        self.show_and_focus()
        dlg = FileActionDialog(paths, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            bus.update_status.emit("📂 File வேலை வேண்டாம்னு சொல்லிட்டீங்க.")
            return
        action = dlg.action_box.currentData()
        custom = dlg.custom_box.text().strip()
        if action == "custom" and not custom:
            bus.update_status.emit("⚠️ Custom command எழுதல.")
            return
        save_history(f"[file] {action}: " + ", ".join(os.path.basename(x) for x in paths))
        threading.Thread(target=process_dropped_files, args=(paths, action, custom), daemon=True).start()

    def toggle_wake_word(self, state):
        global WAKE_ENABLED, CONFIG
        WAKE_ENABLED = (state == Qt.CheckState.Checked.value)
        CONFIG["wake_word_enabled"] = WAKE_ENABLED
        save_config(CONFIG)
        bus.update_status.emit("👂 Wake Word: ON" if WAKE_ENABLED else "🔇 Wake Word: OFF")

    def toggle_bg_mode(self, state):
        global BG_MODE_DEFAULT, CONFIG
        BG_MODE_DEFAULT = (state == Qt.CheckState.Checked.value)
        CONFIG["background_mode"] = BG_MODE_DEFAULT
        save_config(CONFIG)
        bus.update_status.emit("🪟 Background mode: ON (mouse disturb ஆகாது)" if BG_MODE_DEFAULT else "🪟 Background mode: OFF")

    def toggle_live_mode(self, state):
        global LIVE_MODE, CONFIG
        LIVE_MODE = (state == Qt.CheckState.Checked.value)
        CONFIG["live_mode"] = LIVE_MODE
        save_config(CONFIG)
        bus.update_status.emit(
            "⚡ Live chat ON: mic on, pesunga, vela seiren"
            if LIVE_MODE else "⚡ Live chat OFF: mic off")
        if LIVE_MODE:
            run_live_chat()
        else:
            LIVE_CHAT_STOP.set()

    def toggle_duplex_mode(self, state):
        global DUPLEX_MODE, CONFIG
        DUPLEX_MODE = (state == Qt.CheckState.Checked.value)
        CONFIG["duplex_mode"] = DUPLEX_MODE
        save_config(CONFIG)
        bus.update_status.emit(
            "🎙 Duplex ON: Live-a off/on panna duplex model-la start aagum"
            if DUPLEX_MODE else "🎙 Duplex OFF: gemini-live-1")

    def on_wake_word(self):
        self.show_and_focus(); speak_async("Yes, listening")
        if self.live_cb.isChecked() and not LIVE_CHAT_RUNNING:
            run_live_chat(); return
        if not self.is_recording:
            self.toggle_voice()

    def setup_tray(self):
        pix = QPixmap(32, 32)
        pix.fill(QColor("#0284c7"))
        self.tray = QSystemTrayIcon(QIcon(pix), self)
        menu = QMenu()
        show_act = QAction(f"காட்டு ({TOGGLE_HOTKEY})", self)
        show_act.triggered.connect(self.show_and_focus)
        sched_act = QAction("⏰ Scheduled tasks", self)
        sched_act.triggered.connect(self.open_schedule_dialog)
        cfg_act = QAction("config.json திற", self)
        cfg_act.triggered.connect(lambda: os.startfile(CONFIG_FILE))
        quit_act = QAction("வெளியேறு", self)
        quit_act.triggered.connect(QApplication.quit)
        menu.addAction(show_act)
        menu.addAction(sched_act)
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
        if try_schedule_command(task):
            return
        run_task_async(task, force_bg=self.bg_cb.isChecked())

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
        if try_schedule_command(cmd_text):
            return
        run_task_async(cmd_text)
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
            img.thumbnail((1280, 800))
            quality = SCREENSHOT_QUALITY
        else:
            img.thumbnail((960, 540))
            quality = 65
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        return buf.getvalue(), sct_img.width, sct_img.height

def denormalize(x, y, w, h):
    return int((x / 1000) * w), int((y / 1000) * h)

# ==========================================
# 9b. Background Window Mode (mouse disturb பண்ணாம)
# ==========================================
# Target app window-க்கு மட்டும் நேரடியா Win32 click/type message அனுப்பும்.
# உங்க mouse நகராது, நீங்க வேலை பாக்கற app-ல இருந்து focus போகாது.
# Screenshot-உம் அந்த window-தோடது மட்டும் (PrintWindow), மேல வேற app
# இருந்தாலும் எடுக்கும். PageMaker மாதிரி பழைய Win32 app-கள் இதை
# ஏத்துக்கும்; சில புது app-கள் ஏத்துக்காம போகலாம், அப்ப foreground தான் வழி.
user32 = ctypes.windll.user32 if os.name == "nt" else None
gdi32 = ctypes.windll.gdi32 if os.name == "nt" else None
kernel32 = ctypes.windll.kernel32 if os.name == "nt" else None

WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MOUSEWHEEL = 0x020A
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_SYSCHAR = 0x0106
WM_NCLBUTTONDOWN = 0x00A1
WM_NCLBUTTONUP = 0x00A2
WM_NCLBUTTONDBLCLK = 0x00A3
MK_LBUTTON = 0x0001
MK_RBUTTON = 0x0002
HTCAPTION = 2
HTMENU = 5
GW_OWNER = 4
SW_SHOWNOACTIVATE = 4
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
PW_RENDERFULLCONTENT = 0x00000002
CWP_SKIPINVISIBLE = 0x0001
SM_CYMENU = 15

class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_ulong), ("biWidth", ctypes.c_long),
                ("biHeight", ctypes.c_long), ("biPlanes", ctypes.c_ushort),
                ("biBitCount", ctypes.c_ushort), ("biCompression", ctypes.c_ulong),
                ("biSizeImage", ctypes.c_ulong), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", ctypes.c_ulong),
                ("biClrImportant", ctypes.c_ulong)]

class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", ctypes.c_ulong * 1)]

if user32 is not None:
    _WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    user32.EnumWindows.argtypes = [_WNDENUMPROC, ctypes.c_void_p]
    user32.EnumWindows.restype = ctypes.c_bool
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    user32.ChildWindowFromPointEx.restype = ctypes.c_void_p
    user32.ChildWindowFromPointEx.argtypes = [ctypes.c_void_p, _POINT, ctypes.c_uint]
    user32.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    user32.GetWindow.restype = ctypes.c_void_p
    user32.GetDC.argtypes = [ctypes.c_void_p]
    user32.GetDC.restype = ctypes.c_void_p
    user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user32.PostMessageW.restype = ctypes.c_bool
    user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    user32.PrintWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
    user32.PrintWindow.restype = ctypes.c_bool
    user32.SetWindowPos.restype = ctypes.c_bool
    user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.ShowWindow.restype = ctypes.c_bool
    user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    user32.IsWindowVisible.restype = ctypes.c_bool
    user32.IsWindowEnabled.argtypes = [ctypes.c_void_p]
    user32.IsWindowEnabled.restype = ctypes.c_bool
    user32.IsIconic.argtypes = [ctypes.c_void_p]
    user32.IsIconic.restype = ctypes.c_bool
    user32.IsWindow.argtypes = [ctypes.c_void_p]
    user32.IsWindow.restype = ctypes.c_bool
    user32.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetWindowThreadProcessId.restype = ctypes.c_ulong
    user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RECT)]
    user32.GetWindowRect.restype = ctypes.c_bool
    user32.ClientToScreen.argtypes = [ctypes.c_void_p, ctypes.POINTER(_POINT)]
    user32.ClientToScreen.restype = ctypes.c_bool
    user32.ScreenToClient.argtypes = [ctypes.c_void_p, ctypes.POINTER(_POINT)]
    user32.ScreenToClient.restype = ctypes.c_bool
    user32.MapWindowPoints.restype = ctypes.c_int
    user32.MapWindowPoints.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.POINTER(_POINT), ctypes.c_uint]
    user32.AttachThreadInput.argtypes = [ctypes.c_ulong, ctypes.c_ulong, ctypes.c_bool]
    user32.AttachThreadInput.restype = ctypes.c_bool
    user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    user32.SetForegroundWindow.restype = ctypes.c_bool
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.MapVirtualKeyW.argtypes = [ctypes.c_uint, ctypes.c_uint]
    user32.MapVirtualKeyW.restype = ctypes.c_uint
    gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
    gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
    gdi32.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
    gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    gdi32.SelectObject.restype = ctypes.c_void_p
    gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
    gdi32.DeleteObject.restype = ctypes.c_bool
    gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
    gdi32.DeleteDC.restype = ctypes.c_bool
    gdi32.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_uint,
                               ctypes.c_void_p, ctypes.POINTER(_BITMAPINFO), ctypes.c_uint]
    gdi32.GetDIBits.restype = ctypes.c_int
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_bool, ctypes.c_ulong]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_bool
    kernel32.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_ulong,
                                                    ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong)]
    kernel32.QueryFullProcessImageNameW.restype = ctypes.c_bool
    kernel32.GetCurrentThreadId.argtypes = []
    kernel32.GetCurrentThreadId.restype = ctypes.c_ulong
else:
    _WNDENUMPROC = None

def win_title(hwnd):
    if not hwnd or user32 is None:
        return ""
    try:
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value or ""
    except Exception:
        return ""

def win_class(hwnd):
    if not hwnd or user32 is None:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        return buf.value or ""
    except Exception:
        return ""

def win_pid(hwnd):
    if not hwnd or user32 is None:
        return 0
    try:
        pid = ctypes.c_ulong(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0

def process_exe_name(pid):
    if not pid or kernel32 is None:
        return ""
    handle = None
    try:
        handle = kernel32.OpenProcess(0x1000, False, int(pid))  # QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_ulong(1024)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
        return ""
    except Exception:
        return ""
    finally:
        if handle:
            try:
                kernel32.CloseHandle(handle)
            except Exception:
                pass

def enum_top_windows():
    result = []
    if user32 is None:
        return result
    def _cb(hwnd, _lparam):
        result.append(hwnd)
        return True
    try:
        user32.EnumWindows(_WNDENUMPROC(_cb), None)
    except Exception:
        pass
    return result

def window_rect_tuple(hwnd):
    if not hwnd or user32 is None:
        return None
    try:
        rect = _RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        return (rect.left, rect.top, rect.right, rect.bottom)
    except Exception:
        return None

def window_matches_app(hwnd, app_name):
    if not app_name:
        return False
    app_low = str(app_name).lower()
    aliases = [app_low] + APP_ALIASES.get(app_name, [])
    exe_tokens = APP_EXE_TOKENS.get(app_name, [app_low.split()[0]])
    title_class = f"{win_title(hwnd)} {win_class(hwnd)}".lower()
    if any(a and a in title_class for a in aliases):
        return True
    exe = process_exe_name(win_pid(hwnd))
    return bool(exe) and any(exe.startswith(t) for t in exe_tokens if t)

def current_target_window(ctx):
    # Target app-ஓட இப்ப இருக்கற window: dialog திறந்திருந்தா அது, இல்ல main window
    if user32 is None:
        return None
    candidates = []
    for hwnd in enum_top_windows():
        if not hwnd or not user32.IsWindowVisible(hwnd):
            continue
        pid = win_pid(hwnd)
        if not pid or pid == os.getpid():
            continue
        if ctx.target_pid and pid != ctx.target_pid:
            continue
        if not ctx.target_pid and not window_matches_app(hwnd, ctx.app_name):
            continue
        # Adobe splash screen main window illa, adha target-a edukkadha
        title_class = f"{win_title(hwnd)} {win_class(hwnd)}".lower()
        if "splash" in title_class:
            continue
        rect = window_rect_tuple(hwnd)
        if not rect:
            continue
        area = max(0, rect[2] - rect[0]) * max(0, rect[3] - rect[1])
        # Minimized main window area chinna dhaan irukkum, adhayum edukkanum
        if area < 8000 and not user32.IsIconic(hwnd):
            continue
        candidates.append((hwnd, pid, rect, area))
    if not candidates:
        return None
    chosen = None
    dialogs = [c for c in candidates
               if win_class(c[0]) == "#32770" and user32.IsWindowEnabled(c[0])]
    if dialogs:
        chosen = dialogs[0]
    else:
        app_tokens = []
        if ctx.app_name:
            app_tokens = [str(ctx.app_name).lower()] + APP_ALIASES.get(ctx.app_name, [])
        def _main_score(c):
            score = c[3]
            if any(t and t in win_title(c[0]).lower() for t in app_tokens):
                score += 10000000
            if user32.IsIconic(c[0]):
                score += 5000000
            return score
        main = max(candidates, key=_main_score)
        if not user32.IsWindowEnabled(main[0]):
            # Main window disabled-னா modal dialog எங்கயோ திறந்திருக்கு
            enabled = [c for c in candidates
                       if c[0] != main[0] and user32.IsWindowEnabled(c[0]) and c[3] > 20000]
            chosen = enabled[0] if enabled else main
        else:
            chosen = main
    ctx.target_hwnd = chosen[0]
    ctx.target_pid = chosen[1]
    return chosen[0]

def existing_app_window(app_name):
    # App already open-a nu model kitta kekkama naamale check panrom.
    # Document peru title-la irundhaalum exe peru (pm70) vechu kandupidikkum.
    if not app_name or user32 is None:
        return None
    probe = TaskContext("", background=True, app_name=app_name)
    hwnd = current_target_window(probe)
    if not hwnd:
        return None
    return {
        "hwnd": hwnd,
        "pid": probe.target_pid,
        "title": win_title(hwnd),
        "minimized": bool(user32.IsIconic(hwnd)),
        "foreground": user32.GetForegroundWindow() == hwnd,
        "dialog": win_class(hwnd) == "#32770",
    }

def bring_window_to_front(hwnd):
    # Minimized app-a naamale restore panni munnaadi kondu varom.
    # Model taskbar icon-a click panna vida koodaadhu, adhu toggle aagi
    # marupadiyum minimize aagum, step ellaam waste.
    if not hwnd or user32 is None:
        return False
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            time.sleep(0.35)
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW
        fg = user32.GetForegroundWindow()
        if fg and fg != hwnd and win_pid(fg) == win_pid(hwnd):
            # Same app-oda dialog/menu dhaan foreground-la iruku.
            # Main window-a munnaadi kondu vandha dialog focus pogum,
            # batch naduvula nikkum, API call waste.
            print(f"[Preflight] same app dialog/menu foreground "
                  f"({win_title(fg)!r}), focus thodala", flush=True)
            return True
        if fg != hwnd:
            my_thread = kernel32.GetCurrentThreadId()
            fg_thread = user32.GetWindowThreadProcessId(fg, None) if fg else 0
            target_thread = user32.GetWindowThreadProcessId(hwnd, None)
            attached = []
            for tid in (fg_thread, target_thread):
                if tid and tid != my_thread:
                    if user32.AttachThreadInput(my_thread, tid, True):
                        attached.append(tid)
            try:
                user32.SetForegroundWindow(hwnd)
            finally:
                for tid in attached:
                    user32.AttachThreadInput(my_thread, tid, False)
        time.sleep(0.25)
        ok = (not user32.IsIconic(hwnd)
              and win_pid(user32.GetForegroundWindow()) == win_pid(hwnd))
        print(f"[Preflight] window munnaadi kondu vandhaachu: "
              f"{win_title(hwnd)!r} foreground={ok}", flush=True)
        return ok
    except Exception as e:
        print(f"[Preflight] window munnaadi kondu vara mudiyala: {e}", flush=True)
        return False

def prepare_bg_window(ctx, hwnd):
    # Minimized-ஆ இருந்தா focus எடுக்காம restore, பின்னாடி அனுப்பு
    if not hwnd or user32 is None:
        return
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
            time.sleep(0.3)
        fg = user32.GetForegroundWindow()
        if not fg or win_pid(fg) != ctx.target_pid:
            user32.SetWindowPos(hwnd, ctypes.c_void_p(1), 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)  # HWND_BOTTOM
    except Exception:
        pass

def restore_user_focus(ctx):
    # Target app திடீர்னு முன்னாடி வந்தா, உங்க app-க்கே focus திரும்ப போகணும்
    if user32 is None or not ctx.target_pid:
        return
    try:
        fg = user32.GetForegroundWindow()
        if not fg or win_pid(fg) != ctx.target_pid:
            return
        user_hwnd = ctx.user_hwnd
        if (user_hwnd and user32.IsWindow(user_hwnd)
                and win_pid(user_hwnd) not in (ctx.target_pid, os.getpid())):
            my_thread = kernel32.GetCurrentThreadId()
            fg_thread = user32.GetWindowThreadProcessId(fg, None)
            user_thread = user32.GetWindowThreadProcessId(user_hwnd, None)
            user32.AttachThreadInput(my_thread, fg_thread, True)
            user32.AttachThreadInput(my_thread, user_thread, True)
            user32.SetForegroundWindow(user_hwnd)
            user32.AttachThreadInput(my_thread, user_thread, False)
            user32.AttachThreadInput(my_thread, fg_thread, False)
        hwnd = ctx.target_hwnd or fg
        user32.SetWindowPos(hwnd, ctypes.c_void_p(1), 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    except Exception:
        pass

def launch_background_app(ctx):
    hwnd = current_target_window(ctx)
    if hwnd:
        prepare_bg_window(ctx, hwnd)
        return True
    if not ctx.app_name:
        return False
    bus.update_status.emit(f"🪟 {ctx.app_name} background-ல திறக்கிறேன்...")
    print(f"[BG] {ctx.app_name} launch (minimized)", flush=True)
    if not launch_any_app(ctx.app_name, minimized=True):
        return False
    for attempt in range(160):
        if ctx.stop_event.is_set():
            return False
        time.sleep(0.25)
        if attempt and attempt % 20 == 0:
            bus.update_status.emit(f"🪟 {ctx.app_name} திறக்க காத்திருக்கேன்... ({attempt // 4}s)")
        hwnd = current_target_window(ctx)
        if hwnd:
            prepare_bg_window(ctx, hwnd)
            restore_user_focus(ctx)
            print(f"[BG] window கிடைச்சது: {win_title(hwnd)!r} pid={ctx.target_pid}", flush=True)
            return True
    print(f"[BG] {ctx.app_name} window கிடைக்கல", flush=True)
    return False

def capture_window_image(hwnd):
    # மேல வேற app இருந்தாலும் இந்த window மட்டும் capture ஆகும்
    if not hwnd or user32 is None:
        return None
    rect = window_rect_tuple(hwnd)
    if not rect:
        return None
    w, h = rect[2] - rect[0], rect[3] - rect[1]
    if w < 50 or h < 50:
        return None
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
        time.sleep(0.3)
        rect = window_rect_tuple(hwnd)
        if not rect:
            return None
        w, h = rect[2] - rect[0], rect[3] - rect[1]
    screen_dc = user32.GetDC(None)
    mem_dc = gdi32.CreateCompatibleDC(screen_dc)
    bitmap = gdi32.CreateCompatibleBitmap(screen_dc, w, h)
    old = gdi32.SelectObject(mem_dc, bitmap)
    try:
        ok = user32.PrintWindow(hwnd, mem_dc, PW_RENDERFULLCONTENT)
        if not ok:
            ok = user32.PrintWindow(hwnd, mem_dc, 0)
        if not ok:
            return None
        bmi = _BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h  # top-down
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0
        buf = ctypes.create_string_buffer(w * h * 4)
        lines = gdi32.GetDIBits(mem_dc, bitmap, 0, h, buf, ctypes.byref(bmi), 0)
        if not lines:
            return None
        img = Image.frombytes("RGB", (w, h), buf.raw, "raw", "BGRX")
        # முழுக்க கருப்பா இருந்தா capture fail
        if img.resize((32, 32)).convert("L").getextrema()[1] < 5:
            return None
        return img, w, h
    except Exception as e:
        print(f"[BG capture பிழை] {e}", flush=True)
        return None
    finally:
        try:
            gdi32.SelectObject(mem_dc, old)
            gdi32.DeleteObject(bitmap)
            gdi32.DeleteDC(mem_dc)
            user32.ReleaseDC(None, screen_dc)
        except Exception:
            pass

def placeholder_screenshot(text):
    img = Image.new("RGB", (1000, 600), (30, 30, 42))
    draw = ImageDraw.Draw(img)
    y = 60
    for line in text.split("\n"):
        draw.text((40, y), line, fill=(255, 255, 255))
        y += 34
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=65)
    return buf.getvalue(), 1000, 600

def get_task_screenshot(ctx, high_res=False):
    if ctx is None or not ctx.background:
        return take_screenshot(high_res=high_res)
    hwnd = current_target_window(ctx)
    if hwnd:
        cap = capture_window_image(hwnd)
        if cap:
            img, w, h = cap
            img.thumbnail((BG_SCREENSHOT_WIDTH, int(BG_SCREENSHOT_WIDTH * 0.75)))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=SCREENSHOT_QUALITY)
            return buf.getvalue(), w, h
        return placeholder_screenshot(
            "Target window found but screenshot failed (blank).\n"
            "Wait a moment, then try a keyboard shortcut such as Ctrl+N.")
    app = ctx.app_name or "the target app"
    return placeholder_screenshot(
        f"{app} window is not open yet.\n"
        "Open it with run_local_command using:\n"
        "Start-Process '<app path>' -WindowStyle Minimized\n"
        "Then wait for the window to appear.")


def _screenshot_diff(a, b):
    try:
        ia = Image.open(io.BytesIO(a)).convert("L").resize((160, 90))
        ib = Image.open(io.BytesIO(b)).convert("L").resize((160, 90))
        return float(np.mean(np.abs(
            np.asarray(ia, dtype=np.int16) - np.asarray(ib, dtype=np.int16))))
    except Exception:
        return 999.0

def wait_screen_stable(ctx, high_res=False, max_wait=3.0):
    # Action mudinja udane screenshot edutha dialog/loading paadhi-la
    # theriyum, model wait/take_screenshot pottu oru API call waste pannum.
    # Screen settle aana apram dhaan screenshot. API call save.
    if ctx is None or ctx.background:
        return get_task_screenshot(ctx, high_res=high_res)
    img, w, h = take_screenshot(high_res=high_res)
    started = time.time()
    stable = 0
    while time.time() - started < max_wait:
        if ctx.stop_event.is_set():
            break
        time.sleep(0.35)
        new_img, w, h = take_screenshot(high_res=high_res)
        if _screenshot_diff(img, new_img) < 1.5:
            stable += 1
            img = new_img
            if stable >= 2:
                break
        else:
            stable = 0
            img = new_img
    return img, w, h

def make_lparam(x, y):
    val = ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)
    return val - 0x100000000 if val >= 0x80000000 else val

def bg_point(ctx, x, y, w, h):
    hwnd = current_target_window(ctx)
    if not hwnd:
        raise RuntimeError("Target app window not found. Open the app first with Start-Process -WindowStyle Minimized.")
    rect = window_rect_tuple(hwnd)
    wx = int((x / 1000) * (rect[2] - rect[0]))
    wy = int((y / 1000) * (rect[3] - rect[1]))
    screen_pt = _POINT(rect[0] + wx, rect[1] + wy)
    client_pt = _POINT(screen_pt.x, screen_pt.y)
    user32.ScreenToClient(hwnd, ctypes.byref(client_pt))
    return hwnd, screen_pt, client_pt

def bg_child_at(hwnd, client_pt):
    child = user32.ChildWindowFromPointEx(hwnd, client_pt, CWP_SKIPINVISIBLE)
    if not child:
        child = hwnd
    pt = _POINT(client_pt.x, client_pt.y)
    if child != hwnd:
        user32.MapWindowPoints(hwnd, child, ctypes.byref(pt), 1)
    return child, pt

def bg_mouse(ctx, msg, x, y, w, h, wparam=0):
    hwnd, screen_pt, client_pt = bg_point(ctx, x, y, w, h)
    if client_pt.y < 0:
        # Title bar / menu bar (non-client area)
        nc_map = {WM_LBUTTONDOWN: WM_NCLBUTTONDOWN, WM_LBUTTONUP: WM_NCLBUTTONUP,
                  WM_LBUTTONDBLCLK: WM_NCLBUTTONDBLCLK}
        if msg in nc_map:
            menu_h = user32.GetSystemMetrics(SM_CYMENU) or 20
            hit = HTMENU if client_pt.y >= -menu_h else HTCAPTION
            user32.PostMessageW(hwnd, nc_map[msg], hit, make_lparam(screen_pt.x, screen_pt.y))
            return hwnd
    child, pt = bg_child_at(hwnd, client_pt)
    user32.PostMessageW(child, msg, wparam, make_lparam(pt.x, pt.y))
    ctx.focus_hwnd = child
    return child

def bg_drag(ctx, x, y, dest_x, dest_y, w, h):
    hwnd, _screen, client_pt = bg_point(ctx, x, y, w, h)
    child, pt = bg_child_at(hwnd, client_pt)
    ctx.focus_hwnd = child
    user32.PostMessageW(child, WM_MOUSEMOVE, 0, make_lparam(pt.x, pt.y))
    user32.PostMessageW(child, WM_LBUTTONDOWN, MK_LBUTTON, make_lparam(pt.x, pt.y))
    time.sleep(0.08)
    steps = 12
    last_pt = pt
    for i in range(1, steps + 1):
        nx = x + (dest_x - x) * i / steps
        ny = y + (dest_y - y) * i / steps
        _hwnd, _scr, cpt = bg_point(ctx, nx, ny, w, h)
        last_pt = _POINT(cpt.x, cpt.y)
        if child != hwnd:
            user32.MapWindowPoints(hwnd, child, ctypes.byref(last_pt), 1)
        user32.PostMessageW(child, WM_MOUSEMOVE, MK_LBUTTON, make_lparam(last_pt.x, last_pt.y))
        time.sleep(0.012)
    user32.PostMessageW(child, WM_LBUTTONUP, 0, make_lparam(last_pt.x, last_pt.y))

def bg_type_text(ctx, text):
    target = ctx.focus_hwnd
    if not target or not user32.IsWindow(target):
        target = ctx.target_hwnd or current_target_window(ctx)
    if not target:
        raise RuntimeError("Target app window not found for typing.")
    for ch in text:
        if ctx.stop_event.is_set():
            break
        if ch == "\r":
            continue
        if ch == "\n":
            user32.PostMessageW(target, WM_KEYDOWN, 13, 1)
            user32.PostMessageW(target, WM_CHAR, 13, 1)
            user32.PostMessageW(target, WM_KEYUP, 13, 1)
        elif ch == "\t":
            user32.PostMessageW(target, WM_CHAR, 9, 1)
        else:
            data = ch.encode("utf-16-le")
            for i in range(0, len(data), 2):
                code = int.from_bytes(data[i:i + 2], "little")
                user32.PostMessageW(target, WM_CHAR, code, 1)
        time.sleep(0.006)

VK_MAP = {
    "ctrl": 0x11, "control": 0x11, "control_l": 0x11, "control_r": 0x11,
    "alt": 0x12, "alt_l": 0x12, "alt_r": 0x12,
    "shift": 0x10, "shift_l": 0x10, "shift_r": 0x10,
    "win": 0x5B, "super": 0x5B, "super_l": 0x5B, "super_r": 0x5B,
    "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B,
    "tab": 0x09, "space": 0x20, "backspace": 0x08, "delete": 0x2E, "del": 0x2E,
    "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "page_up": 0x21, "page_down": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "capslock": 0x14, "caps_lock": 0x14,
    "minus": 0xBD, "-": 0xBD, "plus": 0xBB, "=": 0xBB, "equal": 0xBB,
    "comma": 0xBC, ",": 0xBC, "period": 0xBE, ".": 0xBE,
    "slash": 0xBF, "/": 0xBF, "backslash": 0xDC, "\\": 0xDC,
    "semicolon": 0xBA, ";": 0xBA, "apostrophe": 0xDE, "'": 0xDE,
    "bracketleft": 0xDB, "[": 0xDB, "bracketright": 0xDD, "]": 0xDD,
    "grave": 0xC0, "`": 0xC0,
}

def key_to_vk(key):
    k = str(key).strip().lower()
    if k in VK_MAP:
        return VK_MAP[k]
    if len(k) == 1:
        return ord(k.upper())
    if re.fullmatch(r"f\d{1,2}", k):
        return 0x70 + int(k[1:]) - 1
    if k.isdigit():
        return ord(k)
    return None

def bg_hotkey(ctx, keys):
    norm = [str(k).strip().lower() for k in keys if str(k).strip()]
    top = current_target_window(ctx) or ctx.target_hwnd
    focus = ctx.focus_hwnd if (ctx.focus_hwnd and user32.IsWindow(ctx.focus_hwnd)) else None
    has_combo = any(k.startswith(("ctrl", "control", "alt", "win", "super")) for k in norm)
    if top and win_class(top) == "#32770":
        target = focus or top          # dialog: edit field-ku poganum
    elif has_combo:
        target = top or focus          # Ctrl+N madhiri accelerator main window dhaan edukkkum
    else:
        target = focus or top          # arrow/delete/enter focus window-ku
    if not target:
        raise RuntimeError("Target app window not found for keyboard shortcut.")
    mods = [k for k in norm if k in ("ctrl", "control", "control_l", "control_r",
                                     "alt", "alt_l", "alt_r", "shift", "shift_l", "shift_r",
                                     "win", "super", "super_l", "super_r")]
    mains = [k for k in norm if k not in mods]
    has_alt = any(k.startswith("alt") for k in mods)
    has_ctrl = any(k.startswith("ctrl") or k.startswith("control") for k in mods)

    def post_key(vk, down, sys_key=False):
        scan = user32.MapVirtualKeyW(vk, 0)
        if down:
            lparam = 1 | (scan << 16)
            msg = WM_SYSKEYDOWN if sys_key else WM_KEYDOWN
        else:
            lparam = 1 | (scan << 16) | (1 << 30) | (1 << 31)
            if lparam >= 0x80000000:
                lparam -= 0x100000000
            msg = WM_SYSKEYUP if sys_key else WM_KEYUP
        user32.PostMessageW(target, msg, vk, lparam)

    for mod in mods:
        vk = key_to_vk(mod)
        if vk:
            post_key(vk, True, sys_key=mod.startswith("alt"))
    time.sleep(0.03)
    for main in mains:
        vk = key_to_vk(main)
        if vk is None:
            continue
        post_key(vk, True, sys_key=has_alt)
        if has_ctrl and len(main) == 1 and main.isalpha():
            user32.PostMessageW(target, WM_CHAR, ord(main) - 96, 1)
        if has_alt and len(main) == 1:
            user32.PostMessageW(target, WM_SYSCHAR, ord(main), 1)
        time.sleep(0.03)
        post_key(vk, False, sys_key=has_alt)
    for mod in reversed(mods):
        vk = key_to_vk(mod)
        if vk:
            post_key(vk, False, sys_key=mod.startswith("alt"))

# Model sila neram vera peru use pannum (press_key). Error kudukaama
# namma action-aa maathi execute pannanum, illana oru step waste.
ACTION_ALIASES = {
    "press_key": "hotkey", "press_keys": "hotkey", "key_press": "hotkey",
    "keypress": "hotkey", "key": "hotkey", "keyboard": "hotkey",
    "send_key": "hotkey", "send_keys": "hotkey",
    "type_text": "type", "enter_text": "type", "input_text": "type",
    "mouse_click": "click", "left_click": "click",
    "scroll_down": "scroll", "scroll_up": "scroll",
    "take_screenshot": "wait", "screenshot": "wait",
    "wait_5_seconds": "wait",
}

def normalize_action_name(name):
    return ACTION_ALIASES.get(str(name or "").strip(), name)

def _drag_points(args):
    args = args or {}
    def pick(*names):
        for n in names:
            if args.get(n) is not None:
                return args[n]
        raise KeyError(names[0])
    return (pick("x", "start_x", "from_x", "x1"),
            pick("y", "start_y", "from_y", "y1"),
            pick("destination_x", "end_x", "to_x", "x2"),
            pick("destination_y", "end_y", "to_y", "y2"))

def execute_bg_action(fc, w, h, ctx):
    if ctx.stop_event.is_set():
        return {"status": "stopped", "message": "User cancelled the action."}
    name = normalize_action_name(fc.name)
    args = fc.args or {}
    print(f"[BG Tool] {name} {args}", flush=True)
    intent = args.get("intent", "")
    bus.update_status.emit(f"🪟 BG {name}" + (f": {str(intent)[:55]}" if intent else ""))

    safety = args.get("safety_decision") or {}
    if isinstance(safety, dict) and safety.get("decision") == "require_confirmation":
        if not ask_user_confirmation_sync(f"இந்த action-ஐ செய்யலாமா?\n\n{name} {args}"):
            return {"status": "cancelled", "output": "User denied this action."}

    result = {"status": "success"}
    try:
        if name == "run_local_command":
            command = args.get("command", "")
            result = execute_local_command(command, args.get("timeout_seconds", 20))
            time.sleep(0.4)
            if not ctx.target_pid:
                app2 = detect_app_in_task(command)
                if app2:
                    ctx.app_name = app2
            hwnd = current_target_window(ctx)
            if hwnd:
                prepare_bg_window(ctx, hwnd)
                result = dict(result)
                result["window"] = win_title(hwnd)

        elif name == "run_background_web":
            result = execute_background_web(url=args.get("url", ""),
                                            search_query=args.get("search_query", ""))

        elif name in ("open_app", "open_web_browser"):
            app = args.get("name") or args.get("app") or args.get("application") or ctx.app_name
            if app:
                ctx.app_name = detect_app_in_task(str(app)) or str(app)
            if launch_background_app(ctx):
                result = {"status": "success", "window": win_title(ctx.target_hwnd)}
            else:
                result = {"status": "error",
                          "message": f"Could not open/find {ctx.app_name} window in background."}

        elif name in ("click", "click_at"):
            bg_mouse(ctx, WM_MOUSEMOVE, args["x"], args["y"], w, h)
            bg_mouse(ctx, WM_LBUTTONDOWN, args["x"], args["y"], w, h, MK_LBUTTON)
            time.sleep(0.05)
            bg_mouse(ctx, WM_LBUTTONUP, args["x"], args["y"], w, h)

        elif name in ("double_click", "double_click_at"):
            bg_mouse(ctx, WM_LBUTTONDOWN, args["x"], args["y"], w, h, MK_LBUTTON)
            bg_mouse(ctx, WM_LBUTTONUP, args["x"], args["y"], w, h)
            bg_mouse(ctx, WM_LBUTTONDBLCLK, args["x"], args["y"], w, h, MK_LBUTTON)
            bg_mouse(ctx, WM_LBUTTONUP, args["x"], args["y"], w, h)

        elif name in ("right_click", "right_click_at"):
            bg_mouse(ctx, WM_RBUTTONDOWN, args["x"], args["y"], w, h, MK_RBUTTON)
            time.sleep(0.05)
            bg_mouse(ctx, WM_RBUTTONUP, args["x"], args["y"], w, h)

        elif name in ("move", "mouse_move", "hover"):
            bg_mouse(ctx, WM_MOUSEMOVE, args["x"], args["y"], w, h)

        elif name in ("drag", "drag_and_drop"):
            bg_drag(ctx, *_drag_points(args), w, h)

        elif name in ("type", "type_text_at"):
            if "x" in args and "y" in args:
                bg_mouse(ctx, WM_LBUTTONDOWN, args["x"], args["y"], w, h, MK_LBUTTON)
                time.sleep(0.05)
                bg_mouse(ctx, WM_LBUTTONUP, args["x"], args["y"], w, h)
                time.sleep(0.15)
            text = args.get("text", args.get("content", ""))
            last_el = getattr(ctx, "last_element", None) or {}
            if text and "x" not in args and last_el.get("type") in ("Edit", "ComboBox"):
                bg_hotkey(ctx, ["ctrl", "a"])
                time.sleep(0.05)
            if text:
                bg_type_text(ctx, text)
            ctx.last_element = None
            if args.get("press_enter", False) or args.get("enter", False):
                bg_hotkey(ctx, ["enter"])

        elif name in ("hotkey", "key_combination", "press"):
            raw_keys = (args.get("keys") or args.get("key")
                        or args.get("key_combination") or "")
            if isinstance(raw_keys, str):
                raw_keys = raw_keys.split("+")
            bg_hotkey(ctx, raw_keys)

        elif name in ("scroll", "scroll_document"):
            x = args.get("x", 500)
            y = args.get("y", 500)
            hwnd, screen_pt, client_pt = bg_point(ctx, x, y, w, h)
            child, _pt = bg_child_at(hwnd, client_pt)
            amount = int(args.get("amount", 5) or 5) * 120
            delta = amount if str(args.get("direction", "down")).lower() == "up" else -amount
            user32.PostMessageW(child, WM_MOUSEWHEEL, (delta & 0xFFFF) << 16,
                                make_lparam(screen_pt.x, screen_pt.y))

        elif name in ("wait", "wait_5_seconds"):
            time.sleep(min(10, float(args.get("seconds", 1) or 1)))

        else:
            result = {"status": "error",
                      "message": f"Unsupported action: {name}. Use click, type, hotkey, drag, scroll, run_local_command or run_background_web."}
    except Exception as e:
        result = {"status": "error",
                  "message": f"Background action failed: {e}. The app may not accept background messages; try a keyboard shortcut instead."}
    finally:
        time.sleep(0.08)
        restore_user_focus(ctx)
    print(f"[BG Tool result] {name}: {str(result)[:200]}", flush=True)
    return result


# ==========================================
# 10. Fast Local Shortcuts + Session Mode
# ==========================================

def list_drives():
    # Drive letter + label naamale kandupidichu model-ku kuduppom.
    # Model Get-PSDrive command pottu oru API call waste panna koodaadhu.
    drives = []
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{letter}:\\"
        if not os.path.exists(root):
            continue
        label = ""
        try:
            if kernel32 is not None:
                buf = ctypes.create_unicode_buffer(261)
                if kernel32.GetVolumeInformationW(
                        root, buf, 261, None, None, None, None, 0):
                    label = buf.value.strip()
        except Exception:
            pass
        drives.append((letter, label))
    return drives


def list_open_windows(max_items=12):
    # Open-la irukura window ellaam first call-laye theriyum.
    # Model app open-a nu thedi command/click waste panna koodaadhu.
    windows = []
    if user32 is None:
        return windows
    try:
        callback_type = ctypes.WINFUNCTYPE(
            ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def _cb(hwnd, _lparam):
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                title = win_title(hwnd).strip()
                cls = win_class(hwnd)
                if (title and cls not in ("Shell_TrayWnd", "Progman", "WorkerW")
                        and APP_NAME.lower() not in title.lower()
                        and title not in windows):
                    windows.append(title[:80])
            except Exception:
                pass
            return len(windows) < max_items
        user32.EnumWindows(callback_type(_cb), 0)
    except Exception:
        pass
    return windows[:max_items]

def explorer_state_text():
    # Explorer foreground-na current folder + select panna file naamale solluvom.
    try:
        fg = user32.GetForegroundWindow() if user32 is not None else None
        if not fg or win_class(fg) not in ("CabinetWClass", "ExploreWClass"):
            return ""
        ps = ("$s=New-Object -ComObject Shell.Application;"
              "foreach($w in $s.Windows()){"
              f"if($w.HWND -eq {int(fg)}){{"
              "$p=$w.Document.Folder.Self.Path;"
              "$sel=@($w.Document.SelectedItems()|ForEach-Object{$_.Path}) -join ';';"
              'Write-Output "$p|$sel";break}}')
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            timeout=4, capture_output=True, text=True).stdout.strip()
        if not out:
            return ""
        folder, _, selected = out.partition("|")
        text = f" Explorer folder = {folder}."
        if selected:
            text += f" Selected = {selected}."
        return text
    except Exception:
        return ""

def local_system_context(task=""):
    # Model thedaama iruka, thevaiyaana local fact ellaam first call-laye.
    drives = ", ".join(f"{letter}: ({label})" if label else f"{letter}:"
                       for letter, label in list_drives())
    home = os.path.expanduser("~")
    low = (task or "").lower()
    fg_title, fg_cls = "", ""
    try:
        fg = user32.GetForegroundWindow() if user32 is not None else None
        if fg:
            fg_title, fg_cls = win_title(fg), win_class(fg)
    except Exception:
        pass
    extra = ""
    if any(k in low for k in ("desktop", "file", "folder", "icon", "open")):
        try:
            items = []
            for base in (os.path.join(home, "Desktop"),
                         os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"),
                                      "Desktop")):
                if os.path.isdir(base):
                    items += sorted(os.listdir(base))[:40]
            if items:
                extra += f" Desktop items = {', '.join(items[:40])}."
        except Exception:
            pass
    if any(k in low for k in ("clipboard", "paste", "copy")):
        try:
            clip = (pyperclip.paste() or "").strip()
            extra += f" Clipboard text = {clip[:200]!r}."
        except Exception:
            pass
    return (f"\nLOCAL CONTEXT (DeskPilot checked, do not discover with commands): "
            f"foreground window = {fg_title!r} (class {fg_cls}). "
            f"Open windows = {list_open_windows()}. "
            f"drives = {drives}. Desktop = {os.path.join(home, 'Desktop')}, "
            f"Documents = {os.path.join(home, 'Documents')}, "
            f"Downloads = {os.path.join(home, 'Downloads')}, home = {home}."
            f"{explorer_state_text()}{extra}")

def try_local_explorer_task(task_prompt):
    # "jobs drive open, 2026 folder open, old file show" maari task-ku
    # API call-e thevai illa. Drive label + folder naamale resolve pannuvom.
    low = (task_prompt or "").lower().strip()
    if not any(k in low for k in ("filemanager", "file manager", "explorer",
                                  "drive", "folder")):
        return False
    if not any(k in low for k in ("open", "show", "kaatu", "kaattu")):
        return False
    # Copy/delete/create maari vera velai irundha model dhaan seiyanum.
    if any(k in low for k in ("copy", "delete", "move", "create", "rename",
                              "zip", "compress", "send", "upload")):
        return False
    drives = list_drives()
    letter = None
    m = re.search(r"\b([a-z])\s*(?::|drive\b)", low)
    if m and any(d == m.group(1).upper() for d, _ in drives):
        letter = m.group(1).upper()
    if not letter:
        for d, label in drives:
            if label and label.lower() in low:
                letter = d
                break
    if not letter:
        m = re.search(r"([a-z]+)\s+drive\b", low)
        if m:
            word = m.group(1)
            for d, label in drives:
                if label and (word in label.lower()
                              or label.lower() in word):
                    letter = d
                    break
    if not letter:
        return False
    folder = ""
    m = re.search(r"\b(20\d{2})\b", low)
    if m:
        folder = m.group(1)
    else:
        m = re.search(r"([a-z0-9][a-z0-9 _\-]*)\s+folder\b", low)
        if m:
            cand = m.group(1).strip()
            cand = re.sub(r"^(open|show|the|and|filemanager|file manager|"
                          r"explorer|drive)\s+", "", cand).strip()
            # "jobs drive open 2026 folder" maari-la kadaisi vaarthai dhaan folder
            folder = cand.split()[-1] if cand else ""
    path = f"{letter}:\\{folder}" if folder else f"{letter}:\\"
    if folder and not os.path.isdir(path):
        # Folder peru sariya theriyala-na guess pannaama model-ku vidu.
        print(f"[Local] {path} illa, model-ku viduren", flush=True)
        return False
    print(f"[Local] Explorer task API illaama seiren: {path}", flush=True)
    try:
        os.startfile(path)
    except Exception:
        subprocess.Popen(["explorer.exe", path])
    time.sleep(0.9)
    msg = f"✅ {path} open ஆச்சு"
    if any(k in low for k in ("old", "pazhaya", "pazhaiya", "oldest")):
        # Old file first: Explorer sort COM-la try, illana list status-la.
        try:
            ps = (
                "$s=New-Object -ComObject Shell.Application;"
                "foreach($w in $s.Windows()){"
                f"if($w.Document.Folder.Self.Path -eq '{path}'){{"
                "$w.Document.SortColumns='prop:System.DateModified';"
                "$w.Document.GroupBy='System.Null';break}}")
            subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           timeout=6, capture_output=True)
        except Exception:
            pass
        try:
            entries = []
            with os.scandir(path) as it:
                for e in it:
                    try:
                        entries.append((e.stat().st_mtime, e.name))
                    except Exception:
                        pass
            entries.sort()
            oldest = ", ".join(name for _, name in entries[:5])
            if oldest:
                msg += f" • பழைய file முதல்ல: {oldest}"
        except Exception:
            pass
    bus.update_status.emit(msg + " • API 0 call")
    speak_async("Folder open panniyachu, pazhaya file munnadi iruku")
    return True


def _handle_ok_dialogs_local():
    # Font matching maari OK dialog vandha naamale OK click pannuvom.
    # Adhukaaga model-ku oru API call poda koodaadhu.
    clicked = 0
    for _ in range(4):
        time.sleep(0.9)
        elements = get_active_ui_elements(40, None)
        ok = next((e for e in elements
                   if e.get("type") == "Button"
                   and e.get("name", "").strip().lower() in ("ok", "okay")),
                  None)
        if not ok:
            break
        sw, sh = pyautogui.size()
        pyautogui.click(int(ok["x"] / 1000 * sw), int(ok["y"] / 1000 * sh))
        clicked += 1
        print("[Local] OK dialog click panninen", flush=True)
    return clicked

def try_local_open_selected_file(task_prompt):
    # Explorer-la select panna file-a "CD file open" sonna Enter + OK dialog
    # naamale seivom. API 0 call.
    low = (task_prompt or "").lower().strip()
    if len(low.split()) > 6:
        return False
    if not (("file" in low and "open" in low) or low in ("open", "open pannu")):
        return False
    if detect_app_in_task(task_prompt):
        return False
    try:
        fg = user32.GetForegroundWindow() if user32 is not None else None
        cls = win_class(fg) if fg else ""
    except Exception:
        fg, cls = None, ""
    if cls not in ("CabinetWClass", "ExploreWClass"):
        return False
    print("[Local] Explorer selected file Enter pottu open panren", flush=True)
    pyautogui.press("enter")
    time.sleep(1.2)
    _handle_ok_dialogs_local()
    bus.update_status.emit("✅ File open ஆச்சு • API 0 call")
    speak_async("File open panniyachu")
    return True


def _local_done(msg, speak="Mudinjudhu"):
    bus.update_status.emit(msg + " • API 0 call")
    speak_async(speak)
    return True

def try_local_desktop_task(task_prompt):
    # UNIVERSAL LOCAL-FIRST: desktop daily velai ellaam API illaama.
    # Endha software-kum illa, Windows full-kum idhe rule.
    low = re.sub(r"\s+", " ", (task_prompt or "").lower().strip(" .!"))
    home = os.path.expanduser("~")
    desktop = os.path.join(home, "Desktop")

    hotkeys = {
        "save": ("ctrl", "s"), "save pannu": ("ctrl", "s"),
        "undo": ("ctrl", "z"), "redo": ("ctrl", "y"),
        "copy": ("ctrl", "c"), "paste": ("ctrl", "v"),
        "cut": ("ctrl", "x"), "select all": ("ctrl", "a"),
        "find": ("ctrl", "f"), "print": ("ctrl", "p"),
        "refresh": ("f5",), "fullscreen": ("f11",),
        "zoom in": ("ctrl", "+"), "zoom out": ("ctrl", "-"),
        "bold": ("ctrl", "b"), "italic": ("ctrl", "i"),
        "underline": ("ctrl", "u"), "close tab": ("ctrl", "w"),
        "show desktop": ("win", "d"), "desktop show": ("win", "d"),
        "switch window": ("alt", "tab"), "next window": ("alt", "tab"),
        "task view": ("win", "tab"), "settings open": ("win", "i"),
        "open settings": ("win", "i"), "explorer open": ("win", "e"),
        "file explorer open": ("win", "e"), "run open": ("win", "r"),
        "clipboard open": ("win", "v"),
    }
    if low in hotkeys:
        pyautogui.hotkey(*hotkeys[low])
        return _local_done(f"✅ {low} ஆச்சு")

    media = {
        "volume up": "volumeup", "sound up": "volumeup",
        "volume down": "volumedown", "sound down": "volumedown",
        "mute": "volumemute", "unmute": "volumemute",
        "play": "playpause", "pause": "playpause",
        "play pause": "playpause", "next song": "nexttrack",
        "previous song": "prevtrack", "prev song": "prevtrack",
    }
    if low in media:
        pyautogui.press(media[low])
        return _local_done(f"✅ {low} ஆச்சு")

    if low in ("minimize", "minimise", "window minimize", "maximize",
               "maximise", "window maximize", "restore window",
               "close window", "window close", "close this window"):
        try:
            fg = user32.GetForegroundWindow() if user32 is not None else None
            if fg:
                if "minim" in low:
                    user32.ShowWindow(fg, 6)
                elif "maxim" in low:
                    user32.ShowWindow(fg, 3)
                elif "restore" in low:
                    user32.ShowWindow(fg, 9)
                else:
                    user32.PostMessageW(fg, 0x0010, 0, 0)  # WM_CLOSE
                return _local_done(f"✅ {low} ஆச்சு")
        except Exception:
            pass
        return False

    if low in ("lock", "lock computer", "computer lock"):
        subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
        return _local_done("✅ Computer lock ஆச்சு")

    if low in ("screenshot", "screenshot edu", "take screenshot",
               "screenshot save"):
        folder = os.path.join(home, "Pictures", "Screenshots")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(
            folder, datetime.now().strftime("Screenshot_%Y%m%d_%H%M%S.png"))
        pyautogui.screenshot(path)
        return _local_done(f"✅ Screenshot save ஆச்சு: {path}")

    known_open = {
        "calculator": "calc.exe", "notepad": "notepad.exe",
        "paint": "mspaint.exe", "cmd": "cmd.exe",
        "command prompt": "cmd.exe", "powershell": "powershell.exe",
        "task manager": "taskmgr.exe", "control panel": "control.exe",
        "recycle bin": "shell:RecycleBinFolder",
        "this pc": "shell:MyComputerFolder", "my computer": "shell:MyComputerFolder",
        "desktop folder": desktop,
        "downloads folder": os.path.join(home, "Downloads"),
        "documents folder": os.path.join(home, "Documents"),
        "pictures folder": os.path.join(home, "Pictures"),
        "videos folder": os.path.join(home, "Videos"),
        "music folder": os.path.join(home, "Music"),
    }
    m = re.fullmatch(r"(?:open\s+)?(.+?)(?:\s+open)?", low)
    if m and m.group(1).strip() in known_open and (
            low.startswith("open ") or low.endswith(" open")
            or low in known_open):
        target = known_open[m.group(1).strip()]
        if shell_open(target):
            return _local_done(f"✅ {m.group(1).strip()} open ஆச்சு")

    # Website direct open
    m = re.fullmatch(r"(?:open\s+)?((?:www\.)?[a-z0-9\-]+\.[a-z]{2,}(?:/\S*)?)"
                     r"(?:\s+open)?", low)
    if m and not os.path.splitext(m.group(1))[1] in (
            ".txt", ".pdf", ".jpg", ".png", ".docx", ".xlsx"):
        webbrowser.open("https://" + m.group(1))
        return _local_done(f"✅ {m.group(1)} open ஆச்சு")

    # Google search direct
    query = ""
    m = re.fullmatch(r"google(?:\s+la)?\s+(.+?)\s+search", low) or \
        re.fullmatch(r"google\s+search\s+(.+)", low) or \
        re.fullmatch(r"search\s+(.+?)\s+in\s+google", low)
    if m:
        query = m.group(1).strip()
    if query:
        webbrowser.open("https://www.google.com/search?q="
                        + urllib.parse.quote(query))
        return _local_done(f"✅ Google search: {query}")

    # Desktop folder / text file create
    m = re.fullmatch(r"(?:desktop\s+(?:la|il)\s+)?([a-z0-9 _\-]+?)\s+folder\s+"
                     r"(?:create|pannu|create pannu)", low) or \
        re.fullmatch(r"create\s+folder\s+([a-z0-9 _\-]+)", low)
    if m and not detect_app_in_task(task_prompt):
        path = os.path.join(desktop, m.group(1).strip())
        os.makedirs(path, exist_ok=True)
        return _local_done(f"✅ Folder create ஆச்சு: {path}")
    m = re.fullmatch(r"(?:desktop\s+(?:la|il)\s+)?([a-z0-9 _\-]+\.txt)\s+"
                     r"(?:create|pannu|create pannu)", low)
    if m:
        path = os.path.join(desktop, m.group(1).strip())
        if not os.path.exists(path):
            open(path, "a", encoding="utf-8").close()
        return _local_done(f"✅ File create ஆச்சு: {path}")

    # File search + open: unique match-na API thevai illa
    m = re.fullmatch(r"([a-z0-9 _\-\.]+?)\s+file\s+"
                     r"(?:search\s+(?:panni\s+)?open|open|search)", low)
    if m and not detect_app_in_task(task_prompt):
        needle = m.group(1).strip()
        if needle not in ("cd", "the", "this", "that"):
            matches = []
            for base in (desktop, os.path.join(home, "Documents"),
                         os.path.join(home, "Downloads"),
                         os.path.join(home, "Pictures")):
                if not os.path.isdir(base):
                    continue
                for root, dirs, files in os.walk(base):
                    dirs[:] = dirs[:30]
                    for name in files:
                        if needle in name.lower():
                            matches.append(os.path.join(root, name))
                    if len(matches) > 5:
                        break
                if len(matches) > 5:
                    break
            exact = [x for x in matches
                     if os.path.splitext(os.path.basename(x))[0].lower() == needle]
            chosen = exact[0] if len(exact) == 1 else (
                matches[0] if len(matches) == 1 else None)
            if chosen and shell_open(chosen):
                return _local_done(f"✅ File open ஆச்சு: {chosen}")
    return False

def try_instant_local(task_prompt):
    global CURRENT_APP
    if try_local_explorer_task(task_prompt):
        return True
    if try_local_open_selected_file(task_prompt):
        return True
    if try_local_desktop_task(task_prompt):
        return True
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
        canonical = detect_app_in_task(app_name)
        state = existing_app_window(canonical) if canonical else None
        if state:
            CURRENT_APP = canonical
            bus.update_status.emit(f"✅ {canonical} ஏற்கனவே open-ல இருக்கு, மறுபடி open பண்ணல.")
            return True
        if launch_any_app(app_name):
            CURRENT_APP = app_name
            bus.update_status.emit(f"🔒 Active: {app_name} (வெளியேற 'exit' சொல்லவும்)")
            speak_async(f"Opening {app_name}")
            return True

    return False


class _FakeFC:
    def __init__(self, name, args):
        self.name = name
        self.args = args
        self.id = None

def _foreground_signature():
    if user32 is None:
        return None
    try:
        hwnd = user32.GetForegroundWindow()
        return (hwnd, win_title(hwnd), win_class(hwnd), win_pid(hwnd))
    except Exception:
        return None

def _action_signature(name, args, ctx=None):
    args = args or {}
    if name in ("click", "click_at", "double_click", "double_click_at",
                "right_click", "right_click_at"):
        intent = re.sub(r"[^a-z0-9 ]", " ", str(args.get("intent", "")).lower())
        intent = " ".join(w for w in intent.split()
                          if w not in ("click", "select", "open", "the", "a",
                                       "in", "for", "via", "menu", "option",
                                       "coordinates", "again", "field", "input",
                                       "directly", "number", "box", "double"))
        try:
            return (name, int(float(args.get("x", 0))) // 25,
                    int(float(args.get("y", 0))) // 25, intent[:50])
        except Exception:
            return None
    if name == "click_element":
        sig = _foreground_signature()
        title = (sig[1] if sig else "")[:40].lower()
        return (name, int(args.get("number") or 0), title)
    if name in ("type", "type_text_at"):
        intent = re.sub(r"[^a-z0-9 ]", " ", str(args.get("intent", "")).lower())
        intent = " ".join(w for w in intent.split()
                          if w not in ("again", "properly", "the", "a", "in", "for",
                                       "type", "width", "height", "value",
                                       "into", "field", "input"))
        # Ore value (15) vera vera field-la type panradhu loop illa.
        field = getattr(ctx, "last_click_key", None) if ctx is not None else None
        return (name, str(args.get("text", args.get("content", "")))[:40],
                intent[:60], field)
    if name == "wait":
        return (name, "wait")
    if name == "hotkey":
        raw = args.get("keys") or args.get("key") or args.get("key_combination") or ""
        if isinstance(raw, str):
            raw = raw.split("+")
        keys = tuple(str(k).strip().lower() for k in raw if str(k).strip())
        if keys in (("tab",), ("enter",), ("esc",), ("up",), ("down",),
                    ("left",), ("right",), ("backspace",), ("delete",),
                    ("shift", "tab"), ("ctrl", "z"), ("ctrl", "y"),
                    ("ctrl", "a"), ("ctrl", "shift", "z")):
            # Undo/select-all pala shape-ku repeat aagum, adhu loop illa.
            return None
        return (name, keys)
    return None

def _loop_guard(ctx, name, args):
    # Ore dropdown/field-a thirumba thirumba click panna API dhaan waste.
    # 2-vadhu repeat-la warning, 3-vadhu repeat-a execute pannaama block.
    if ctx is None:
        return None, None
    sig = _action_signature(name, args, ctx)
    if sig is None:
        return None, None
    history = getattr(ctx, "action_history", None)
    if history is None:
        history = ctx.action_history = []
    repeats = history[-12:].count(sig)
    # Field-la value type panniyachu-na, adhe field-a marupadiyum click/type
    # panradhu kandippa waste. 3-vadhu repeat varaikkum wait pannaadha.
    if repeats >= 1 and name == "wait":
        return ({"status": "error",
                 "message": ("LOOP BLOCKED: DeskPilot already waited for the "
                             "screen to settle. Do NOT wait again. Act on the "
                             "current screenshot in ONE batch, or finish.")}, None)
    if repeats >= 1 and name in ("click", "click_at", "double_click",
                                 "double_click_at", "type", "type_text_at"):
        intent_low = str((args or {}).get("intent", "")).lower()
        if not any(k in intent_low for k in ("dropdown", "menu", "unit",
                                             "open", "select option", "click ok",
                                             " ok", "cancel", "yes", "new set",
                                             "delete", "create", "save", "apply",
                                             "close", "button")):
            print(f"[Loop guard] filled field repeat block: {name} {intent_low[:60]}",
                  flush=True)
            return ({"status": "error",
                     "message": ("LOOP BLOCKED: this field/action was already "
                                 "done and its value was typed. Do NOT touch it "
                                 "again. Move to the NEXT unfinished field/step "
                                 "in ONE batch, then OK/Create/Enter once.")}, None)
    if repeats < 2:
        history.append(sig)
        del history[:-30]
    intent = str((args or {}).get("intent", "") or name)
    if repeats >= 2:
        print(f"[Loop guard] repeat action block panninen: {name} {intent}", flush=True)
        return ({"status": "error",
                 "message": ("LOOP BLOCKED: you already did this exact action twice "
                             f"({intent}). Do NOT repeat it. Read the current value/state "
                             "in the screenshot: if it is already correct, move to the NEXT "
                             "unfinished field/step. In a dialog, fill the remaining fields "
                             "in ONE run_action_batch (Tab/click_element + type), then press "
                             "OK/Enter once. If a dropdown is wrong, focus it and use keyboard "
                             "(type first letters or arrow keys + Enter) instead of reopening "
                             "and scrolling it again.")}, None)
    if repeats == 1:
        return None, (f"LOOP WARNING: this repeats your recent action ({intent}). "
                      "Verify from the screenshot whether it already worked. If the value "
                      "is already correct, do not touch it again; move to the next field.")
    return None, None

def execute_action_batch(args, w, h, ctx=None):
    # One screenshot, many actions: model indha screenshot + user task vechu
    # adutha chunk full-a plan panni anuppum. Naama ellaathayum seivom,
    # screenshot kadaisila onnu dhaan. Screen maarina batch angaye nikkum,
    # meedhi action thappu edathula poda koodaadhu.
    actions = (args or {}).get("actions") or []
    if not isinstance(actions, list) or not actions:
        return {"status": "error", "message": "run_action_batch needs a non-empty actions list."}
    actions = actions[:24]
    print(f"[Batch] {len(actions)} action orey screenshot-la plan aachu", flush=True)
    results = []
    for i, item in enumerate(actions):
        if ctx is not None and ctx.stop_event.is_set():
            return {"status": "stopped", "output": "; ".join(results)}
        if not isinstance(item, dict):
            continue
        name = item.get("action") or item.get("name") or ""
        sub_args = {k: v for k, v in item.items()
                    if k not in ("action", "name", "stop_after")}
        if name == "type" and "text" not in sub_args and "content" in sub_args:
            sub_args["text"] = sub_args["content"]
        before = _foreground_signature()
        res = execute_action(_FakeFC(name, sub_args), w, h, ctx)
        status = res.get("status", "success") if isinstance(res, dict) else "success"
        results.append(f"{i + 1}.{name}:{status}")
        print(f"[Batch] {i + 1}/{len(actions)} {name}: {status}", flush=True)
        if status in ("error", "cancelled", "paused", "stopped"):
            detail = ""
            if isinstance(res, dict):
                detail = str(res.get("message") or res.get("output") or "")[:300]
            if status == "error" and any(k in detail for k in (
                    "LOOP BLOCKED", "Unsupported", "list-la illa",
                    "already ran this exact command")):
                # Block aana onna skip pannu, planned meedhi action
                # (adutha field, OK) nadakattum. Illana oru API call waste.
                print(f"[Batch] loop-block skip, meedhi continue", flush=True)
                continue
            return {"status": status,
                    "output": "; ".join(results) + (f" | {detail}" if detail else "")}
        if i == len(actions) - 1:
            break
        _intent = str(item.get("intent", "")).lower()
        _menu_click = ("menu" in _intent
                       or (name in ("click", "click_at")
                           and float(item.get("y", 999) or 999) <= 35))
        time.sleep(0.7 if _menu_click else 0.15)
        # Guard / screen change: meedhi action-a niruthu, screenshot paathu plan pannu
        msg = str(res.get("message") or "") if isinstance(res, dict) else ""
        if "Do not click the taskbar" in msg:
            return {"status": "success",
                    "output": "; ".join(results) + " | batch stopped: taskbar guard"}
        if item.get("stop_after"):
            remaining = [normalize_action_name(
                (x.get("action") or x.get("name") or ""))
                for x in actions[i + 1:] if isinstance(x, dict)]
            if remaining and all(n in ("type", "hotkey", "wait", "scroll")
                                 for n in remaining):
                print("[Batch] stop_after irundhaalum meedhi type/hotkey dhaan, continue",
                      flush=True)
            else:
                return {"status": "success",
                        "output": "; ".join(results) + " | batch stopped after screen-changing action, verify screenshot"}
        after = _foreground_signature()
        if before and after and after != before:
            same_app = bool(before[3] and before[3] == after[3])
            menu_change = "#32768" in (before[2], after[2])      # menu open/close
            dialog_change = (before[2] == "#32770") != (after[2] == "#32770")
            # File menu thirandha foreground menu window-ku maarum, title-um
            # maarum. Adha screen change-nu batch-a niruthina, adutha planned
            # menu item click nadakaama oru API call waste. Same app menu /
            # focus / title change-na continue; dialog open/close, vera app-na stop.
            next_item = actions[i + 1] if i + 1 < len(actions) else {}
            next_name = normalize_action_name(
                next_item.get("action") or next_item.get("name") or "") \
                if isinstance(next_item, dict) else ""
            remaining_names = [normalize_action_name(
                (x.get("action") or x.get("name") or ""))
                for x in actions[i + 1:] if isinstance(x, dict)]
            keyboard_only = bool(remaining_names) and all(
                n in ("type", "hotkey", "wait", "scroll")
                for n in remaining_names)
            if keyboard_only or (same_app and not dialog_change and (
                    menu_change or before[0] == after[0] or before[2] == after[2]
                    or next_name in ("type", "hotkey", "wait", "scroll",
                                     "click_element"))):
                print("[Batch] screen change irundhaalum planned batch continue",
                      flush=True)
            else:
                print(f"[Batch] screen maariduchu ({after[1]!r}), meedhi {len(actions) - i - 1} action niruthinen", flush=True)
                return {"status": "success",
                        "output": "; ".join(results) + f" | batch stopped: screen changed to {after[1]!r}, verify screenshot and replan"}
    return {"status": "success", "output": "Batch done: " + "; ".join(results)}

# ==========================================
# 11. Universal Action Execution
# ==========================================
def _execute_action_inner(fc, w, h, ctx=None):
    global CURRENT_APP
    wait_if_paused(ctx)
    if ctx is not None:
        m = re.search(r"\[step\s*(\d+)\]",
                      str((fc.args or {}).get("intent", "")), re.I)
        if m:
            ctx.attempted_steps.add(int(m.group(1)))
            ctx.explicit_steps.add(int(m.group(1)))
        elif normalize_action_name(fc.name) != "run_action_batch":
            # run_local_command-ku intent varadhu. Adhukaaga final gate
            # reject panni oru API call waste panna koodaadhu.
            for n in range(1, len(ctx.checklist) + 1):
                if n not in ctx.attempted_steps:
                    ctx.attempted_steps.add(n)
                    break
    if fc.name == "run_action_batch":
        return execute_action_batch(fc.args or {}, w, h, ctx)
    if ctx is not None and not getattr(ctx, "_loop_bypass", False):
        blocked, warning = _loop_guard(ctx, normalize_action_name(fc.name), fc.args or {})
        if blocked:
            return blocked
        if warning:
            ctx.loop_warning = warning
    if normalize_action_name(fc.name) == "click_element":
        number = int((fc.args or {}).get("number") or 0)
        elements = getattr(ctx, "ui_elements", []) if ctx is not None else []
        match = next((e for e in elements if e.get("n") == number), None)
        if not match:
            return {"status": "error",
                    "message": f"Element #{number} list-la illa. Screenshot paathu pudhu #number use pannu, illa click coordinates use pannu."}
        print(f"[Element] #{number} {match['type']} {match['name']!r} click", flush=True)
        ctx.last_element = match
        ctx.last_click_key = f"element:{number}:{match.get('type')}:{match.get('name')}"
        ctx._loop_bypass = True
        try:
            return execute_action(_FakeFC("click", {
                "x": match["x"], "y": match["y"],
                "intent": (fc.args or {}).get("intent") or f"click {match['name']}"}), w, h, ctx)
        finally:
            ctx._loop_bypass = False
    if normalize_action_name(fc.name) == "run_local_command":
        guard = guard_local_command(ctx, (fc.args or {}).get("command", ""))
        if guard:
            return guard
    # Background task-னா mouse-ஐ தொடாம window-க்கே message போகும்
    if ctx is not None and ctx.background:
        return execute_bg_action(fc, w, h, ctx)

    stop_event = ctx.stop_event if ctx is not None else STOP_EVENT
    if stop_event.is_set():
        return {"status": "stopped", "message": "User cancelled the action."}

    name = normalize_action_name(fc.name)
    args = fc.args or {}
    result = {"status": "success"}
    print(f"[Tool] {name} {args}", flush=True)
    intent = args.get("intent", "")
    bus.update_status.emit(f"🔧 {name}" + (f": {str(intent)[:60]}" if intent else ""))

    safety = args.get("safety_decision") or {}
    if isinstance(safety, dict) and safety.get("decision") == "require_confirmation":
        if not ask_user_confirmation_sync(f"இந்த action-ஐ செய்யலாமா?\n\n{name} {args}"):
            return {"status": "cancelled", "output": "User denied this action."}

    if name == "run_local_command":
        return execute_local_command(args.get("command", ""), args.get("timeout_seconds", 20))

    if name == "run_background_web":
        return execute_background_web(
            url=args.get("url", ""),
            search_query=args.get("search_query", "")
        )

    if name in ["click", "click_at"] and int(args.get("y", 0) or 0) >= 940:
        # Taskbar click = app minimize toggle. Target app already open-na
        # naamale munnaadi kondu vandhu, model-ku sollidrom.
        if ctx is not None and ctx.target_hwnd:
            bring_window_to_front(ctx.target_hwnd)
            print("[Guard] taskbar click thaduthen, app-a munnaadi kondu vandhen", flush=True)
            return {"status": "success",
                    "message": "Target app is already open and now in foreground. Do not click the taskbar icon. Continue inside the app."}

    if name in ["click", "click_at", "double_click", "double_click_at",
                "right_click", "right_click_at", "drag", "drag_and_drop",
                "type", "type_text_at", "hotkey", "scroll", "scroll_document"]:
        if not wait_for_target_window(ctx):
            if stop_event.is_set():
                return {"status": "stopped", "message": "User cancelled the action."}
            msg = f"Paused: வேறு ஆப் திறக்கப்பட்டுள்ளது! '{CURRENT_APP}' ஆப்பிற்கு மாறவும்."
            bus.update_status.emit(f"⚠️ {msg}")
            return {"status": "paused", "message": msg}

    if name in ["click", "click_at", "double_click", "double_click_at", "type", "type_text_at"]:
        if "x" in args and "y" in args:
            ax, ay = denormalize(args["x"], args["y"], w, h)
            bus.draw_highlight.emit(ax, ay, f"{name}")
            time.sleep(0.03)

    if stop_event.is_set():
        return {"status": "stopped", "message": "User cancelled the action."}

    try:
        if name in ["click", "click_at"]:
            ax, ay = denormalize(args["x"], args["y"], w, h)
            pyautogui.moveTo(ax, ay, duration=0.05)
            pyautogui.click()
            if ctx is not None and not getattr(ctx, "_loop_bypass", False):
                ctx.last_element = None
                ctx.last_click_key = (f"click:{int(float(args['x'])) // 25}:"
                                      f"{int(float(args['y'])) // 25}")

        elif name in ["double_click", "double_click_at"]:
            ax, ay = denormalize(args["x"], args["y"], w, h)
            pyautogui.moveTo(ax, ay, duration=0.05)
            pyautogui.doubleClick()

        elif name in ["right_click", "right_click_at"]:
            ax, ay = denormalize(args["x"], args["y"], w, h)
            pyautogui.moveTo(ax, ay, duration=0.05)
            pyautogui.rightClick()

        elif name in ["move", "mouse_move", "hover"]:
            ax, ay = denormalize(args["x"], args["y"], w, h)
            pyautogui.moveTo(ax, ay, duration=0.05)

        elif name in ["drag", "drag_and_drop"]:
            gx, gy, gdx, gdy = _drag_points(args)
            sx, sy = denormalize(gx, gy, w, h)
            dx, dy = denormalize(gdx, gdy, w, h)
            pyautogui.moveTo(sx, sy, duration=0.08)
            pyautogui.mouseDown(button="left")
            pyautogui.moveTo((sx + dx) // 2, (sy + dy) // 2, duration=0.3)
            pyautogui.moveTo(dx, dy, duration=0.35)
            time.sleep(0.15)
            pyautogui.mouseUp(button="left")

        elif name in ["type", "type_text_at"]:
            if "x" in args and "y" in args:
                ax, ay = denormalize(args["x"], args["y"], w, h)
                pyautogui.moveTo(ax, ay, duration=0.05)
                pyautogui.click()
                time.sleep(0.08)
            text = args.get("text", args.get("content", ""))
            last_el = getattr(ctx, "last_element", None) or {} if ctx is not None else {}
            if text and "x" not in args and last_el.get("type") in ("Edit", "ComboBox"):
                print(f"[Field] {last_el.get('name')!r} pazhaya value select panni replace panren", flush=True)
                pyautogui.hotkey("ctrl", "a")
                time.sleep(0.05)
            if text:
                pyperclip.copy(text)
                pyautogui.hotkey("ctrl", "v")
            if ctx is not None:
                ctx.last_element = None
            if args.get("press_enter", False) or args.get("enter", False):
                pyautogui.press("enter")

        elif name in ["hotkey", "key_combination", "press"]:
            raw_keys = (args.get("keys") or args.get("key")
                        or args.get("key_combination") or "")
            if isinstance(raw_keys, str):
                raw_keys = raw_keys.split("+")
            key_map = {
                "Super_L": "win", "Super_R": "win", "super": "win",
                "Control_L": "ctrl", "Control_R": "ctrl", "Return": "enter",
                "Alt_L": "alt", "Alt_R": "alt", "Shift_L": "shift", "Shift_R": "shift",
                "Escape": "esc", "Page_Down": "pagedown", "Page_Up": "pageup",
                "BackSpace": "backspace", "Delete": "delete", "Insert": "insert",
                "space": "space", "Space": "space",
            }
            mapped = [key_map.get(k.strip(), k.strip().lower()) for k in raw_keys if k.strip()]
            if len(mapped) == 1:
                pyautogui.press(mapped[0])
            elif mapped:
                pyautogui.hotkey(*mapped)

        elif name in ["scroll", "scroll_document"]:
            if "x" in args and "y" in args:
                ax, ay = denormalize(args["x"], args["y"], w, h)
                pyautogui.moveTo(ax, ay, duration=0.1)
            direction = args.get("direction", "down")
            pyautogui.scroll(-500 if direction == "down" else 500)

        elif name in ["wait", "wait_5_seconds"]:
            time.sleep(min(10, float(args.get("seconds", 1) or 1)))

        elif name in ["open_app", "open_web_browser"]:
            app = args.get("name") or args.get("app") or args.get("application") or ""
            if app and launch_any_app(str(app)):
                CURRENT_APP = str(app).lower()
                result = {"status": "success", "message": f"Opened {app}"}
            else:
                result = {"status": "error", "message": f"Could not open {app}"}

        else:
            # தெரியாத action-ஐ success-னு சொன்னா model அதே இடத்துல சுத்தும்
            result = {"status": "error", "message": f"Unsupported action: {name}. Use click, type, hotkey, drag, scroll, run_local_command or run_background_web."}

    except Exception as e:
        result = {"status": "error", "message": str(e)}

    if ctx is not None and result.get("status") == "success":
        ctx.executed_summary.append(f"{name}:{str(intent)[:50]}")
        if name in ("type", "type_text_at"):
            text_val = str(args.get("text", args.get("content", "")))
            if text_val and getattr(ctx, "last_click_key", None):
                ctx.field_values[ctx.last_click_key] = text_val
    print(f"[Tool result] {name}: {str(result)[:200]}", flush=True)
    return result



def execute_action(fc, w, h, ctx=None):
    result = _execute_action_inner(fc, w, h, ctx)
    if isinstance(result, dict) and (fc.args or {}).get("task_complete"):
        result = dict(result)
        result["task_complete"] = True
        result["summary"] = str((fc.args or {}).get("summary", ""))
        if ctx is not None:
            ctx.task_complete_summary = result["summary"]
    return result


# ==========================================
# 11b. Speed / API Limit Save (ella software-kum)
# ==========================================
_API_GATE_LOCK = threading.Lock()
_LAST_API_CALL_AT = [0.0]

def _part_has_screenshot(part):
    try:
        if getattr(part, "inline_data", None):
            return True
        fr = getattr(part, "function_response", None)
        if fr is not None and getattr(fr, "parts", None):
            return True
    except Exception:
        pass
    return False

def make_function_response_screenshot_part(img_bytes):
    # FunctionResponse.parts-kulla types.Part poda koodaadhu, adhu dhaan
    # "Type mismatch in Part.inline_data" warning. FunctionResponsePart dhaan sari.
    part_cls = getattr(types, "FunctionResponsePart", None)
    blob_cls = getattr(types, "FunctionResponseBlob", None)
    if part_cls is not None and blob_cls is not None:
        return part_cls(inline_data=blob_cls(mime_type="image/jpeg", data=img_bytes))
    return types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg")

def trim_contents_screenshots(contents, keep=SCREENSHOT_HISTORY):
    # Pazhaya screenshot ellaam ovvoru call-layum marupadiyum pogum.
    # Kadaisi `keep` screenshot mattum vechu, pazhasa text-a maathidu.
    positions = []
    for ci, content in enumerate(contents):
        for pi, part in enumerate(getattr(content, "parts", None) or []):
            if _part_has_screenshot(part):
                positions.append((ci, pi))
    if len(positions) <= keep:
        return 0
    removed = 0
    for ci, pi in positions[:-keep] if keep > 0 else positions:
        try:
            content = contents[ci]
            parts = list(content.parts or [])
            part = parts[pi]
            fr = getattr(part, "function_response", None)
            if fr is not None and getattr(fr, "parts", None):
                resp = dict(fr.response or {}) if isinstance(fr.response, dict) else {"output": str(fr.response)}
                resp["screenshot"] = "old screenshot removed to save API tokens"
                new_fr = types.FunctionResponse(
                    name=fr.name, id=getattr(fr, "id", None), response=resp)
                parts[pi] = types.Part(function_response=new_fr)
            else:
                parts[pi] = types.Part(
                    text="[Old screenshot removed to save API tokens. Use the latest screenshot.]")
            try:
                content.parts = parts
            except Exception:
                contents[ci] = types.Content(role=content.role, parts=parts)
            removed += 1
        except Exception as e:
            print(f"[History trim] {e}", flush=True)
    if removed:
        print(f"[History trim] {removed} pazhaya screenshot remove, kadaisi {keep} mattum", flush=True)
    return removed

def wait_api_gate(ctx=None):
    # Pala task onna odinaalum API call ellaam onna modhaama spacing.
    if API_MIN_INTERVAL <= 0:
        return
    with _API_GATE_LOCK:
        wait = _LAST_API_CALL_AT[0] + API_MIN_INTERVAL - time.time()
        while wait > 0:
            if ctx is not None and ctx.stop_event.is_set():
                break
            time.sleep(min(wait, 0.25))
            wait = _LAST_API_CALL_AT[0] + API_MIN_INTERVAL - time.time()
        _LAST_API_CALL_AT[0] = time.time()

def api_retry_wait(err, attempt):
    text = str(err)
    if "429" in text or "RESOURCE_EXHAUSTED" in text:
        base = [15, 30, 60][min(attempt, 2)]
        m = re.search(r"retry[^0-9]*(\d+(?:\.\d+)?)\s*s", text, re.I)
        if m:
            try:
                base = max(base, float(m.group(1)))
            except Exception:
                pass
        return min(90, base)
    return [1.5, 3, 6][min(attempt, 2)]

QUOTA_FALLBACK_MODELS = [
    "gemini-helium",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-2.5-pro",
    "gemini-2.5-flash-lite",
]

def task_model(ctx):
    return (getattr(ctx, "active_model", None) or current_model()) if ctx else current_model()

def next_quota_fallback(ctx):
    # Quota mudinja model-ku 90s wait panni marupadiyum fail aaga koodaadhu.
    # Indha task-ku mattum adutha model, neenga select panna model maaradhu.
    tried = getattr(ctx, "tried_models", set())
    for name in QUOTA_FALLBACK_MODELS:
        if name not in tried:
            return name
    return None


# ==========================================
# 11b. Gemini Live: screen + voice stream
# ==========================================
TASK_DONE_DECL = types.FunctionDeclaration(
    name="task_done",
    description=("Call ONLY when every checklist step is visibly done on "
                 "screen. Give a short summary in Tamil."),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "summary": types.Schema(type=types.Type.STRING,
                                    description="short Tamil summary"),
        },
        required=["summary"],
    ),
)

async def _live_once(model, task_prompt, ctx, chat=False, api_key=None):
    # Oru Live session: screen frame 1fps + mic voice stream pogum,
    # model tool call anuppum, naam execute panni response anuppuroam.
    # Screenshot-API round trip wait illa, connection open-laye irukkum.
    api_key = (api_key or CONFIG.get("api_key") or "").strip()
    live_client = genai.Client(
        api_key=api_key, http_options={"api_version": "v1beta"})
    checklist_text = "\n".join(
        f"[step {i + 1}] {item}" for i, item in enumerate(ctx.checklist))
    rulebook = APP_RULEBOOKS.get(ctx.app_name or "", "")
    if chat:
        system_text = (
            "You are DeskPilot, a friendly Tamil voice assistant on the "
            "user's Windows PC. The screen streams to you and the user "
            "speaks Tamil/Tanglish. Talk naturally like a live conversation: "
            "greet, listen, reply in Tamil. When the user asks to do "
            "something on the PC, DO it with tools: run_action_batch for "
            "GUI clicks/typing (coordinates 0-1000), run_local_command for "
            "opening apps/folders/files and script work, click_element for "
            "named UI elements. Speak BEFORE starting ('sari, open "
            "panren'), speak IMMEDIATELY when an app/folder opens or a step "
            "finishes ('open aayiduchu'), and speak when the whole task is "
            "done, then ask for the next command. NEVER stay silent after "
            "a tool result. After finishing one task, keep listening for "
            "the next spoken command; do not end the conversation. "
            "Call task_done after each finished task with a Tamil summary. "
            "VERIFY BEFORE CLAIMING: after a click, look at the next "
            "frames. Only say 'open aayiduchu' if the screen visibly "
            "changed to that app/profile/page. If the screen looks the "
            "same, say honestly 'open aagala, marupadiyum try panren' and "
            "try a DIFFERENT spot or method. Never argue with the user "
            "about what is on screen; the user is right. For named "
            "things on screen (Chrome profile names, folder names, "
            "buttons, video titles) use click_element with that exact "
            "name FIRST; coordinates only if click_element fails. "
            "If the user just chats, just chat, no tools.")
    else:
        system_text = (
        "You are DeskPilot, a fast Universal Windows desktop agent. "
        "The screen streams to you continuously as video frames and the "
        "user may speak corrections live. Work ONLY on this task, in "
        "checklist order, no extra work. Every action intent starts with "
        "[step N]. Use run_action_batch with 3-24 predictable actions. "
        "Coordinates are 0-1000 relative to the frame. End a batch after "
        "menu/dialog/OK actions with stop_after=true, then watch the next "
        "frames. Never repeat a finished step or redraw a drawn shape. "
        + ("GUI ONLY: run_local_command is FORBIDDEN. " if ctx.gui_only else
           "Use run_local_command only for file/system work or reliable "
           "automation, never to explore folders or DeskPilot files. ")
        + (rulebook + " " if rulebook else "")
        + "If a batch finishes the whole task set task_complete=true in "
          "that same batch. When every step is visibly done, call task_done. "
          "You MUST speak a short Tamil sentence BEFORE your first tool "
          "call, IMMEDIATELY when an app opens, and after each step. "
          "Never work silently.")
    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=system_text,
        tools=[types.Tool(function_declarations=[
            RUN_ACTION_BATCH_DECL, RUN_LOCAL_COMMAND_DECL,
            CLICK_ELEMENT_DECL, TASK_DONE_DECL])],
        output_audio_transcription=types.AudioTranscriptionConfig(),
        input_audio_transcription=types.AudioTranscriptionConfig(),
    )
    print(f"[Live] {model} connect panren...", flush=True)
    async with live_client.aio.live.connect(model=model, config=config) as session:
        print(f"[Live] connect aachu: {model}", flush=True)
        bus.update_status.emit(f"⚡ Live connect ஆச்சு ({model}), screen + voice stream ஆகுது")
        await session.send_realtime_input(
            text=("Vanakkam solli, enna vela seiyanum-nu Tamil-la kelu."
                  if chat else
                  f"TASK:\n{task_prompt}\n\nCHECKLIST:\n{checklist_text}"))
        done = {"flag": False, "summary": "", "tools": 0, "started": time.time(), "mic_last_loud": time.time(), "idle": False, "disconnect": False}
        loop = asyncio.get_running_loop()

        # Live model pesura Tamil audio-va speaker-la play pannu.
        # Gemini Live output: PCM 16-bit, 24000 Hz, mono.
        audio_q = queue_module.Queue(maxsize=200)
        def _audio_player():
            try:
                out = sd.OutputStream(samplerate=24000, channels=1, dtype="int16")
                out.start()
            except Exception as e:
                print(f"[Live audio] speaker open aagala: {e}", flush=True)
                return
            try:
                while not done["flag"] or not audio_q.empty():
                    try:
                        chunk = audio_q.get(timeout=0.3)
                    except Exception:
                        continue
                    if chunk:
                        done["playing_until"] = time.time() + len(chunk) / 48000.0 + 0.35
                        out.write(np.frombuffer(chunk, dtype=np.int16))
            except Exception as e:
                print(f"[Live audio] play pizhai: {e}", flush=True)
            finally:
                try:
                    out.stop(); out.close()
                except Exception:
                    pass
        threading.Thread(target=_audio_player, daemon=True).start()

        async def frame_sender():
            last_hash = ""
            while not done["flag"] and not ctx.stop_event.is_set():
                if chat and LIVE_CHAT_STOP.is_set():
                    done["flag"] = True
                    break
                while not LIVE_CHAT_INBOX.empty():
                    await session.send_realtime_input(
                        text="USER COMMAND: " + LIVE_CHAT_INBOX.get_nowait())
                if ctx.paused:
                    await asyncio.sleep(0.3)
                    continue
                try:
                    img, w, h = await loop.run_in_executor(
                        None, lambda: get_task_screenshot(
                            ctx, high_res=should_use_high_res(task_prompt)))
                    ctx._live_w, ctx._live_h = w, h
                    digest = hashlib.md5(img).hexdigest()
                    if digest != last_hash:
                        last_hash = digest
                        await session.send_realtime_input(
                            video=types.Blob(data=img,
                                             mime_type="image/jpeg"))
                except Exception as e:
                    print(f"[Live frame] {e}", flush=True)
                    if "1011" in str(e) or "keepalive" in str(e) or "closed" in str(e).lower():
                        done["flag"] = True
                        done["disconnect"] = True
                        break
                await asyncio.sleep(1.0)   # Live max 1 frame/sec

        async def mic_sender():
            # Voice-um stream: neenga naduvula pesi correction sollalaam.
            q = queue_module.Queue(maxsize=50)
            def _cb(indata, frames, t, status):
                try:
                    q.put_nowait(bytes(indata))
                except Exception:
                    pass
            try:
                stream = sd.InputStream(
                    samplerate=16000, channels=1, dtype="int16",
                    blocksize=1600, callback=_cb)
                stream.start()
            except Exception as e:
                print(f"[Live mic] mic open aagala, voice stream illa: {e}",
                      flush=True)
                return
            print("[Live mic] voice stream start", flush=True)
            try:
                while not done["flag"] and not ctx.stop_event.is_set():
                    if ctx.paused:
                        await asyncio.sleep(0.3)
                        continue
                    try:
                        chunk = await loop.run_in_executor(
                            None, lambda: q.get(timeout=0.5))
                    except Exception:
                        continue
                    try: peak = int(np.abs(np.frombuffer(chunk, dtype=np.int16)).max())
                    except Exception: peak = 0
                    if peak > 700: done["mic_last_loud"] = time.time()
                    if chat and time.time() - max(done.get("mic_last_loud", done.get("started", time.time())), done.get("playing_until", 0)) > 90:
                        print("[Live mic] 90s amaithi, idle sleep", flush=True)
                        done["flag"] = True; done["idle"] = True; break
                    if time.time() - done.get("mic_last_loud", 0) > 1.2: continue
                    if "duplex" not in model and time.time() < done.get("playing_until", 0): continue
                    try:
                        await session.send_realtime_input(audio=types.Blob(data=chunk, mime_type="audio/pcm;rate=16000"))
                    except Exception as e:
                        print(f"[Live mic] send fail: {e}", flush=True)
                        done["flag"] = True; done["disconnect"] = True; break
            finally:
                try:
                    stream.stop(); stream.close()
                except Exception:
                    pass

        async def receiver():
         while not done["flag"] and not ctx.stop_event.is_set():
          async for response in session.receive():
                    if ctx.stop_event.is_set() or done["flag"]:
                        break
                    content = getattr(response, "server_content", None)
                    if content is not None:
                        # Model turn-la varra audio chunk-a speaker queue-ku podu.
                        # User naduvula pesina (interrupted) pazhaya audio-va clear pannu.
                        if getattr(content, "interrupted", False):
                            while not audio_q.empty():
                                try: audio_q.get_nowait()
                                except Exception: break
                        turn = getattr(content, "model_turn", None)
                        for part in (getattr(turn, "parts", None) or []):
                            blob = getattr(part, "inline_data", None)
                            data = getattr(blob, "data", None) if blob else None
                            mime = (getattr(blob, "mime_type", "") or "") if blob else ""
                            if data and mime.startswith("audio/"):
                                try: audio_q.put_nowait(data)
                                except Exception: pass
                        for attr, who in (("input_transcription", "Neenga"),
                                          ("output_transcription", "Live")):
                            tr = getattr(content, attr, None)
                            text = (getattr(tr, "text", "") or "").strip() if tr else ""
                            if text:
                                print(f"[Live {who}] {text[:160]}", flush=True)
                                if who == "Live":
                                    bus.update_status.emit(f"⚡ {text[:90]}")
                    tool_call = getattr(response, "tool_call", None)
                    if not tool_call:
                        continue
                    responses = []
                    for fc in tool_call.function_calls or []:
                        if ctx.stop_event.is_set():
                            break
                        done["tools"] += 1
                        if fc.name == "task_done":
                            if not chat:
                                done["flag"] = True
                            done["summary"] = str((fc.args or {}).get("summary", ""))
                            responses.append(types.FunctionResponse(
                                name=fc.name, id=getattr(fc, "id", None),
                                response={"result": "ok"}))
                            continue
                        print(f"[Live tool] {fc.name} {str(fc.args)[:200]}",
                              flush=True)
                        res = await loop.run_in_executor(
                            None, lambda fc=fc: execute_action(
                                _FakeFC(fc.name, fc.args or {}),
                                getattr(ctx, "_live_w", 1920),
                                getattr(ctx, "_live_h", 1080), ctx))
                        responses.append(types.FunctionResponse(
                            name=fc.name, id=getattr(fc, "id", None),
                            response=res if isinstance(res, dict)
                            else {"result": str(res)}))
                        if (isinstance(res, dict) and res.get("task_complete")
                                and res.get("status") == "success"
                                and not chat):
                            done["flag"] = True
                            done["summary"] = str(res.get("summary", ""))
                    if responses:
                        await session.send_tool_response(
                            function_responses=responses)
                    if done["tools"] >= 80 and not chat:
                        print("[Live] 80 tool call aachu, niruthuren", flush=True)
                        done["flag"] = True
                        break

        async def watchdog():
            # Esc x2 kill / task_done vandha session-a udane close pannu.
            while not done["flag"] and not ctx.stop_event.is_set():
                await asyncio.sleep(0.2)

        bg_tasks = [asyncio.create_task(frame_sender()),
                    asyncio.create_task(mic_sender())]
        tasks = bg_tasks + [asyncio.create_task(receiver()),
                            asyncio.create_task(watchdog())]
        try:
            await asyncio.wait(tasks[2:], return_when=asyncio.FIRST_COMPLETED)
        finally:
            done["flag"] = True
            for t in tasks:
                t.cancel()
        # Kadaisi audio chunk-um pesi mudiyura varaikkum wait pannu
        for _ in range(60):
            if audio_q.empty():
                break
            await asyncio.sleep(0.25)
        await asyncio.sleep(0.4)
        if ctx.killed:
            print("[Live] Esc cut, session close", flush=True)
            return
        if done.get("idle"):
            return "idle"
        if done.get("disconnect"):
            print("[Live] connection cut aachu", flush=True)
            return "disconnect"
        summary = done["summary"] or "Live task முடிஞ்சது"
        bus.update_status.emit(f"✅ {summary[:90]} • Live {model}")
        if not chat:
            speak_async(summary, None)
        return "ok"


def run_live_chat():
    # Interactive Live: session open-laye irukkum, mic on, pesi command
    # kudutha vela seiyum, mudinjadhum aduthadhu kekkum. Checkbox OFF = stop.
    global LIVE_CHAT_RUNNING
    if LIVE_CHAT_RUNNING:
        return
    LIVE_CHAT_RUNNING = True
    LIVE_CHAT_STOP.clear()
    def _run():
        global LIVE_CHAT_RUNNING
        ctx = TaskContext("live chat", background=False)
        models = []
        order = (("gemini-live-duplex-1", "gemini-live-1") if DUPLEX_MODE
                 else (CONFIG.get("live_model"), "gemini-live-1", "gemini-4-live"))
        for m in order:
            if m and m not in models:
                models.append(m)
        print(f"[Live chat] duplex={DUPLEX_MODE} models={models}", flush=True)
        try:
            while not LIVE_CHAT_STOP.is_set():
                connected = False
                for model in models:
                    if LIVE_CHAT_STOP.is_set() or connected: break
                    for key in _api_keys():
                        if LIVE_CHAT_STOP.is_set(): break
                        try:
                            result = asyncio.run(_live_once(model, "", ctx, chat=True, api_key=key))
                            connected = True
                            if result == "idle":
                                bus.update_status.emit("😴 Live sleep: 90s pesala. 'Hey DeskPilot' sollunga illa Live off/on pannunga")
                                LIVE_CHAT_STOP.set()
                            elif result == "disconnect" and not LIVE_CHAT_STOP.is_set():
                                bus.update_status.emit("⚡ Live cut aachu, marupadiyum connect panren"); time.sleep(2)
                            break
                        except Exception as e:
                            print(f"[Live chat] {model} key...{key[-4:]} fail: {str(e)[:200]}", flush=True)
                            if "quota" in str(e).lower() or "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                                QUOTA_KEYS[key] = time.time()
                                bus.update_status.emit("⚠️ Oru API key quota mudinjiduchu, adutha key try panren"); continue
                            break
                if not connected:
                    break   # ella model-um fail, niruthu
        finally:
            LIVE_CHAT_RUNNING = False
            bus.update_status.emit("⚡ Live chat mudinjiduchu, mic off")
    threading.Thread(target=_run, daemon=True).start()

def run_live_agent_loop(task_prompt, ctx):
    # True = Live-laye mudinjiduchu. False = pazhaya screenshot vazhi.
    if ctx.background or is_open_only_task(task_prompt, ctx.app_name):
        return False
    ctx.app_state = existing_app_window(ctx.app_name) if ctx.app_name else None
    ctx.app_already_open = bool(ctx.app_state)
    if ctx.app_state:
        ctx.target_pid = ctx.app_state["pid"]
        ctx.target_hwnd = ctx.app_state["hwnd"]
        bring_window_to_front(ctx.target_hwnd)
    bus.set_agent_panel_visible.emit(False)
    time.sleep(0.35)
    if ctx.target_hwnd:
        bring_window_to_front(ctx.target_hwnd)
    models = []
    for m in (CONFIG.get("live_model"), "gemini-live-1", "gemini-4-live"):
        if m and m not in models:
            models.append(m)
    last_err = None
    try:
        for model in models:
            if ctx.stop_event.is_set():
                return True
            try:
                asyncio.run(_live_once(model, task_prompt, ctx))
                return True
            except Exception as e:
                last_err = e
                print(f"[Live] {model} fail: {str(e)[:220]}", flush=True)
                if ctx.stop_event.is_set():
                    return True
        print(f"[Live] ella model-um fail, pazhaya vazhi: {last_err}",
              flush=True)
        bus.update_status.emit(
            "⚠️ Live connect ஆகல, பழைய screenshot முறைல செய்றேன்")
        return False
    finally:
        bus.set_agent_panel_visible.emit(True)

# ==========================================
# 12. Universal Hybrid Agent Loop
# ==========================================
def run_agent_loop(task_prompt, ctx=None):
    global CURRENT_APP
    if ctx is None:
        ctx = TaskContext(task_prompt, background=False,
                          app_name=detect_app_in_task(task_prompt))
    ctx.started = True
    label = "🪟 BG" if ctx.background else "⚡"
    bus.update_status.emit(f"{label} {task_prompt}")
    speak_async("சரி, வேலைய ஆரம்பிக்கிறேன்", "Sari, velaya aarambikkiren")
    print(f"[Agent] {'background' if ctx.background else 'foreground'} task: {task_prompt}", flush=True)
    ctx.active_model = current_model()
    ctx.tried_models = {ctx.active_model}
    print(f"[Version] {VERSION}", flush=True)
    print(f"[Model] இப்ப work ஆகுற model: {current_model()} "
          f"thinking setting={current_thinking_setting()}", flush=True)
    if "lite" in current_model():
        print(f"[எச்சரிக்கை] {current_model()} computer use-க்கு weak-ஆ இருக்கலாம். "
              "Tool எடுத்துட்டு நின்னா 🔑 section-ல dropdown-ல பெரிய model choose பண்ணி பாருங்க.", flush=True)

    # PREFLIGHT: app already open-a, dialog open-a nu naamale check.
    # Human "open"nu solluvaanga, aana app already open-la irukkum.
    # Andha state-a model kitta guess panna vidaama naamale sollidrom.
    ctx.app_state = existing_app_window(ctx.app_name) if ctx.app_name else None
    ctx.app_already_open = bool(ctx.app_state)
    if ctx.app_state:
        ctx.target_pid = ctx.app_state["pid"]
        ctx.target_hwnd = ctx.app_state["hwnd"]
        print(f"[Preflight] {ctx.app_name} already open: "
              f"{ctx.app_state['title']!r} minimized={ctx.app_state['minimized']} "
              f"dialog={ctx.app_state['dialog']}", flush=True)
        bus.update_status.emit(
            f"✅ {ctx.app_name} ஏற்கனவே open-ல இருக்கு, அதுலயே வேலை செய்றேன்.")
        if not ctx.background:
            bring_window_to_front(ctx.target_hwnd)
            ctx.app_state["minimized"] = bool(user32.IsIconic(ctx.target_hwnd)) if user32 else False
            ctx.app_state["foreground"] = True
    elif ctx.app_name:
        print(f"[Preflight] {ctx.app_name} open-la illa", flush=True)

    if is_open_only_task(task_prompt, ctx.app_name):
        # Verum "open" mattum dhaan velai. API call-e thevai illa.
        if ctx.app_state:
            if not ctx.background and user32 is not None:
                try:
                    hwnd = ctx.app_state["hwnd"]
                    user32.ShowWindow(hwnd, 9 if ctx.app_state["minimized"] else 5)
                    user32.SetForegroundWindow(hwnd)
                except Exception:
                    pass
            CURRENT_APP = ctx.app_name
            return
        if ctx.background:
            if launch_background_app(ctx):
                bus.update_status.emit(f"✅ {ctx.app_name} background-ல open ஆச்சு.")
            else:
                bus.update_status.emit(f"⚠️ {ctx.app_name} open பண்ண முடியல.")
        elif launch_any_app(ctx.app_name):
            CURRENT_APP = ctx.app_name
            bus.update_status.emit(f"✅ {ctx.app_name} open ஆச்சு.")
        else:
            bus.update_status.emit(f"⚠️ {ctx.app_name} open பண்ண முடியல.")
        return

    if ctx.background:
        # நீங்க இப்ப வேலை பாக்கற window-ஐ ஞாபகம் வச்சுக்கோ, focus திரும்ப குடுக்க
        if user32 is not None:
            try:
                ctx.user_hwnd = user32.GetForegroundWindow()
            except Exception:
                ctx.user_hwnd = None
        if ctx.app_name:
            launch_background_app(ctx)
    elif try_instant_local(task_prompt):
        return

    if not ctx.background:
        bus.set_agent_panel_visible.emit(False)
        time.sleep(0.35)
        if ctx.target_hwnd:
            bring_window_to_front(ctx.target_hwnd)
    try:
        use_high_res = should_use_high_res(task_prompt)
        if ctx.background:
            app_hint = (f"The target application is '{ctx.app_name}'. " if ctx.app_name else "")
            bg_hint = (
                "BACKGROUND MODE: The screenshot shows ONLY the target application window, "
                "not the whole screen. Coordinates are relative to that window. Your clicks "
                "and typing are sent directly to that window without moving the user's mouse, "
                "because the user is working in another app. Prefer keyboard shortcuts "
                "(for example Ctrl+N for a new document, Ctrl+B for bold, Ctrl+T for character "
                "specs in PageMaker) over menu-bar clicks. Follow the PREFLIGHT STATE in the "
                "user message: if the app is ALREADY OPEN, never launch it again and never "
                "close the existing document. Only if it is not open, open it once with "
                "run_local_command using Start-Process -WindowStyle Minimized, then wait. "
                "Never ask the user to click, focus, or switch windows. "
            )
        else:
            app_hint = (
                f"The user is currently working inside '{CURRENT_APP}'. "
                f"Execute all follow-up commands inside '{CURRENT_APP}' unless the user says exit. "
                if CURRENT_APP else ""
            )
            bg_hint = ""

        config = types.GenerateContentConfig(
            system_instruction=(
                "You are a fast Universal Windows 10/11 desktop agent. Work on ANY software using vision, OS input, background PowerShell, and headless web browsing. "
                f"NEVER use Linux shortcuts. {app_hint}{bg_hint}"
                "For file/folder search, creating folders, copying/moving files, or system info, prefer `run_local_command` (PowerShell). "
                "For silent web research, searching without disturbing the user's mouse/screen, or reading webpage text, prefer `run_background_web`. "
                "To launch a GUI application with run_local_command, ALWAYS use Start-Process"
                + (" -WindowStyle Minimized" if ctx.background else "")
                + "; never invoke the .exe directly or PowerShell will block until the app closes. "
                "WORK LIKE A FAST HUMAN OPERATOR: look at the screen, understand the current state, "
                "choose the shortest reliable path, act, then verify. USER CONSTRAINT WINS: "
                "if the user says GUI only or no script, run_local_command is forbidden for "
                "the whole task, no exceptions. Never inspect DeskPilot files, config.json, "
                "API keys, python/cmd processes, and never explore folders during an app "
                "task; the screenshot and PREFLIGHT STATE already tell you the state. "
                "GUI-FIRST for PageMaker and design apps. Use scripts only for file/system "
                "work or reliable automation (Office COM, InDesign JSX) when the user did "
                "not forbid scripts and it is clearly faster and verifiable; never guess a "
                "PageMaker script. ONE SCREENSHOT, MANY ACTIONS: every screenshot you get, "
                "re-read the FULL user task, analyse what is already done and what comes next, "
                "then plan the next chunk and send it as ONE run_action_batch of 3 to 24 actions. "
                "Do NOT send a single click when the following actions are already predictable "
                "from this screenshot. Multiple clicks in one batch are good when all targets "
                "are visible now and the layout will not move (fields, checkboxes, toolbar "
                "buttons, text box then typing then formatting). End the batch right after an "
                "action that opens a menu/dropdown/dialog, presses OK/Cancel, or switches "
                "page/tab/window, and mark it stop_after=true. When a UI ELEMENTS #number list "
                "is given, use click_element with that number instead of pixel clicks for "
                "buttons, fields, checkboxes and dropdowns, also inside batches. DIALOG FORM RULE: "
                "first read the CURRENT value of every dropdown and field in the screenshot. If a "
                "value is already what the task asked for, do NOT open or change it again. Fill only "
                "the remaining fields, in ONE batch where predictable (click_element/Tab + type), "
                "then click OK or press Enter once. For a wrong dropdown, focus it and use the "
                "keyboard (type the first letters, or arrow keys + Enter); never repeatedly open, "
                "scroll and re-select the same dropdown. LONG LIST RULE: to find an item "
                "in a long command/option list, click one item in the list once, then press "
                "the first letter key of the wanted item (or type its first letters) to jump "
                "to it, then arrow keys. Do NOT scroll blindly more than twice, and do NOT "
                "change the category/Product Area dropdown back and forth: pick the category "
                "ONCE, search the list, only if the item is truly absent try the other "
                "category once. Then verify the next screenshot "
                "and plan the next chunk. Prefer keyboard shortcuts over menu clicks. "
                "STATE FIRST (human errors are normal): the screenshot and PREFLIGHT STATE win "
                "over the task wording. If the user says open but the app/document/dialog is "
                "already open, that part is already done, work from the current state. If a "
                "dialog is open, handle the dialog first. If a save-changes prompt appears, "
                "never discard unsaved work unless the user clearly said so. If the app is "
                "minimized or behind another window, that does not mean it is closed. "
                "DESIGN PROGRESS RULE: Once a Document Setup dialog OK is pressed and the page "
                "is visible, document setup is DONE. Never reopen Document Setup unless the page "
                "size or orientation is visibly wrong; move to the next design element. Identify "
                "the PAGE edges (white page rectangle and margin guides) in the screenshot, not "
                "the screen edges: borders and text go inside the page. Do NOT undo or delete a "
                "drawn shape just because it is imperfect. Only remove it if it is clearly the "
                "wrong tool result (a line instead of a rectangle) or it covers other content. "
                "At most ONE undo/delete correction per element, then move on and finish all "
                "remaining elements; verify and fix alignment at the end. If an 'Adobe Online' "
                "or similar popup appears, click Cancel once and continue. Never run echo or "
                "placeholder commands. "
                "SAFETY & SELF-CORRECTION: Verify the screenshot or command output at each checkpoint. "
                "If a click opens the wrong screen, a typo happens, or a command fails, immediately self-correct using Ctrl+Z (Undo), Esc, Alt+Left (Back), or an adjusted command. "
                "If an action returns status='paused', status='stopped', or status='cancelled', stop calling tools immediately. "
                "Prefer Copy-Item over destructive deletes; never permanently delete user files unless explicitly asked. "
                "NO WASTE CALL RULE: every API call must move the task forward. "
                "Never send wait or take_screenshot as your only action; DeskPilot "
                "waits for the screen to settle and sends the next screenshot "
                "automatically. Never repeat a command or action already done. "
                "Drive letters, labels and Desktop/Documents paths are in LOCAL "
                "CONTEXT; never run commands to discover them. If a value is "
                "already correct in the screenshot or UI ELEMENTS, do not touch "
                "that field again. Fill dialog fields in ONE batch and press "
                "OK/Create once. UNIVERSAL RULE FOR EVERY SOFTWARE: open "
                "windows, foreground window, drives, desktop items and "
                "Explorer folder/selected file are in LOCAL CONTEXT; never "
                "discover them with commands or clicks. done_state in each "
                "tool result lists finished steps/actions/field values; "
                "never redo them. If a batch or command finishes the ENTIRE "
                "task, set task_complete=true with a short Tamil summary in "
                "that SAME call, so no final confirmation call is wasted. "
                "When the goal is already complete in the screenshot, stop "
                "calling tools and give a brief confirmation."
            ),
            # நாமளே tool loop ஓட்டுறோம். AFC on-ல இருந்தா SDK warning குடுக்கும்.
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            tools=[
                types.Tool(function_declarations=[RUN_LOCAL_COMMAND_DECL, RUN_BACKGROUND_WEB_DECL, RUN_ACTION_BATCH_DECL, CLICK_ELEMENT_DECL]),
                types.Tool(
                    computer_use=types.ComputerUse(
                        environment=types.Environment.ENVIRONMENT_DESKTOP
                    )
                ),
            ]
        )

        img_bytes, w, h = wait_screen_stable(ctx, high_res=use_high_res,
                                             max_wait=2.0)
        preflight_text = ""
        if ctx.app_name and getattr(ctx, "app_already_open", False):
            st = ctx.app_state or {}
            preflight_text = (
                f"\nPREFLIGHT STATE (checked by DeskPilot, trust this over task wording): "
                f"{ctx.app_name} is ALREADY OPEN. Window title: {st.get('title')!r}, "
                f"minimized={st.get('minimized')}, dialog_open={st.get('dialog')}. "
                "If the user said 'open', that is already done. Do NOT launch the app again, "
                "do NOT run Start-Process for it, do NOT close the existing document. "
                "Work from the visible state. If a new document is needed use Ctrl+N. "
                "If a dialog is visible, handle that dialog first. "
                "DeskPilot has already brought this window to the foreground. "
                "Do NOT click its taskbar icon, that would minimize it again."
            )
        elif ctx.app_name:
            preflight_text = (
                f"\nPREFLIGHT STATE (checked by DeskPilot): {ctx.app_name} was NOT open "
                "when the task started. Open it once if needed, then wait and verify. "
                "Do not launch it repeatedly."
            )
        if ctx.background:
            title = win_title(ctx.target_hwnd) if ctx.target_hwnd else ""
            ui_context = (f"\nBackground target window: {title!r} ({w}x{h}). "
                          "The screenshot is only this window.")
        else:
            ui_context = format_ui_elements(get_active_ui_elements(60, ctx))

        checklist_text = (
            "\n\nTASK CHECKLIST (prompt-la irukardhu mattum dhaan velai, "
            "extra velai seiyaadha, order maathaadha):\n"
            + "\n".join(f"[step {i + 1}] {item}"
                         for i, item in enumerate(ctx.checklist))
            + "\nOvvoru action intent-um [step N]-la start aaganum, "
              "endha step seira nu theriyanum. Ore step-a marupadiyum "
              "seiyaadha. Ella step-um screenshot-la verify panna apram "
              "mattum final answer kodu, final-la ovvoru step-um "
              "mudinjidha nu sollu."
        )
        print(f"[Checklist] {ctx.checklist}", flush=True)
        rulebook = APP_RULEBOOKS.get(ctx.app_name or "", "")
        contents = [
            types.Content(
                role="user",
                parts=[
                    types.Part(text=task_prompt + checklist_text
                               + ("\n\n" + rulebook if rulebook else "")
                               + preflight_text + local_system_context(task_prompt)
                               + ui_context),
                    types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                ],
            )
        ]

        last_sent_img_hash = hashlib.md5(img_bytes).hexdigest()
        max_steps = task_max_steps(task_prompt, ctx.background)
        print(f"[Steps] indha task-ku max {max_steps} step", flush=True)
        for step in range(max_steps):
            wait_if_paused(ctx)
            if ctx.stop_event.is_set():
                bus.update_status.emit("🛑 நிறுத்தப்பட்டது.")
                break

            function_calls = []
            model_parts = []
            trim_contents_screenshots(contents)
            thinking_level = resolve_thinking_level(model=task_model(ctx), step=step)
            print(f"[Agent] step {step + 1}/{max_steps} model-கிட்ட கேக்கிறேன்... "
                  f"(API call #{ctx.api_calls + 1}, thinking={thinking_level or 'default'})",
                  flush=True)

            # Panel task full-a hide-laye irukkum. Ovvoru step-um
            # show/hide panna blink aagum, screenshot-layum varum.
            for attempt in range(8):
                try:
                    config.thinking_config = make_thinking_config(model=task_model(ctx), step=step)
                    wait_api_gate(ctx)
                    ctx.api_calls += 1
                    _api_started = time.time()
                    model_parts, function_calls, _streamed = stream_model_response(
                        task_model(ctx), contents, config)
                    print(f"[Timing] API {int((time.time() - _api_started) * 1000)}ms "
                          f"(streaming, {len(function_calls)} tool call)", flush=True)
                    break
                except Exception as api_err:
                    err_text = str(api_err)
                    if note_thinking_error(task_model(ctx), thinking_level, api_err):
                        thinking_level = resolve_thinking_level(model=task_model(ctx), step=step)
                        continue
                    if "401" in err_text or "UNAUTHENTICATED" in err_text:
                        raise api_err
                    is_limit = "429" in err_text or "RESOURCE_EXHAUSTED" in err_text
                    if is_limit:
                        _tried = getattr(ctx, "tried_keys", None)
                        if _tried is None:
                            _tried = ctx.tried_keys = {(CONFIG.get("api_key") or "").strip()}
                        _next_key = next((k for k in _api_keys() if k not in _tried), None)
                        if _next_key:
                            _tried.add(_next_key)
                            globals()["client"] = genai.Client(api_key=_next_key)
                            print(f"[Quota] adutha API key...{_next_key[-4:]}-ku maaruren, adhe model", flush=True)
                            bus.update_status.emit("🔑 Quota முடிஞ்சது, அடுத்த API key-ல தொடருது")
                            continue
                        fallback = next_quota_fallback(ctx)
                        print(f"[Quota] {task_model(ctx)} quota mudinjuduchu", flush=True)
                        if fallback:
                            ctx.tried_models.add(fallback)
                            ctx.active_model = fallback
                            print(f"[Quota] wait pannaama indha task mattum {fallback}-ku maaruren", flush=True)
                            bus.update_status.emit(f"🔁 Quota முடிஞ்சது, இந்த task மட்டும் {fallback}-ல தொடருது")
                            continue
                        raise RuntimeError(
                            "Ella model quota-vum mudinjuduchu. Konja neram kalichu try pannunga, "
                            "illa 🔑-la vera API key podunga.")
                    max_attempts = 3
                    if attempt < max_attempts - 1:
                        print(f"[API retry] attempt {attempt + 1} fail: {err_text[:140]}", flush=True)
                        wait_s = api_retry_wait(api_err, attempt)
                        if is_limit:
                            bus.update_status.emit(f"⏳ API limit, {int(wait_s)}s wait பண்றேன்...")
                            print(f"[API limit] {wait_s}s wait, apram retry", flush=True)
                        slept = 0.0
                        while slept < wait_s and not ctx.stop_event.is_set():
                            time.sleep(min(0.5, wait_s - slept))
                            slept += 0.5
                    else:
                        raise api_err

            if (not ctx.background and ctx.target_hwnd
                    and not _target_is_foreground(ctx)):
                bring_window_to_front(ctx.target_hwnd)
            if ctx.stop_event.is_set():
                bus.update_status.emit("🛑 நிறுத்தப்பட்டது.")
                break

            if model_parts:
                contents.append(types.Content(role="model", parts=model_parts))

            if not function_calls:
                final_text = "".join(
                    p.text for p in model_parts if getattr(p, "text", None)
                ).strip()
                missing = [i + 1 for i in range(len(ctx.checklist))
                           if (i + 1) not in ctx.attempted_steps]
                if missing and ctx.final_rejects < 1 and step < max_steps - 1:
                    ctx.final_rejects += 1
                    print(f"[Final gate] checklist step {missing} innum "
                          f"seiyala, final-a reject panninen", flush=True)
                    contents.append(types.Content(role="user", parts=[
                        types.Part(text=(
                            f"CHECKLIST INCOMPLETE: step {missing} innum "
                            "seiyala. Mudinjiduchunu sollaadha. Screenshot-la "
                            "state paathu adutha unfinished step-a [step N] "
                            "intent-oda seiyu. Seidha step-a marupadiyum "
                            "seiyaadha."))]))
                    continue
                if ctx.background:
                    bus.update_status.emit(
                        f"✅ BG முடிந்தது: {final_text[:60] or task_prompt[:60]}"
                        + (f" ({ctx.app_name} window-ல பாருங்க)" if ctx.app_name else "")
                        + f" • API {ctx.api_calls} call • {current_model()}"
                    )
                else:
                    bus.update_status.emit(f"✅ முடிந்தது! {final_text[:60]} • API {ctx.api_calls} call • {current_model()}")
                speak_async(final_text or "முடிஞ்சது. அடுத்த வேலை சொல்லுங்க",
                            None if final_text else
                            "Mudinjudhu. Adutha velai sollunga")
                break

            # Ella action-um mudichitu orey screenshot. Ovvoru action-kum
            # screenshot anuppina token-um time-um waste.
            executed = []
            for fc in function_calls:
                if ctx.stop_event.is_set():
                    break
                res = execute_action(fc, w, h, ctx)
                executed.append((fc, res))
                if isinstance(res, dict) and res.get("status") in (
                        "stopped", "cancelled", "paused"):
                    break
            slow_names = {"open_app", "open_web_browser", "run_local_command",
                          "drag", "drag_and_drop", "run_action_batch"}
            wait_for_target_window(ctx)
            new_img, w, h = wait_screen_stable(
                ctx, high_res=use_high_res,
                max_wait=4.0 if any(fc.name in slow_names
                                     for fc, _ in executed) else 2.5)
            new_hash = hashlib.md5(new_img).hexdigest()
            screen_unchanged = (new_hash == last_sent_img_hash)
            # UNIVERSAL NO-WASTE: velai mudinja batch-oda task-a mudichidu.
            # "Mudinjudhu" solla model-ku innoru API call poda koodaadhu.
            _outputs = " ".join(str(r.get("output", "")) if isinstance(r, dict)
                                 else "" for _, r in executed)
            _all_success = bool(executed) and all(
                isinstance(r, dict) and r.get("status") == "success"
                for _, r in executed)
            _complete_flag = any(isinstance(r, dict) and r.get("task_complete")
                                 for _, r in executed)
            _explicit_all = bool(ctx.checklist) and set(
                range(1, len(ctx.checklist) + 1)) <= ctx.explicit_steps
            _fg = _foreground_signature()
            _dialog_open = bool(_fg and _fg[2] in ("#32770", "#32768"))
            _intents = []
            _batch_actions = 0
            for _fc, _r in executed:
                _args = _fc.args or {}
                _intents.append(str(_args.get("intent", "")).lower())
                for _item in _args.get("actions") or []:
                    if isinstance(_item, dict):
                        _batch_actions += 1
                        _intents.append(str(_item.get("intent", "")).lower())
            _finalizing = (
                _batch_actions >= 3
                or any(k in " ".join(_intents) for k in (
                    "ok", "create", "save", "export", "enter", "done",
                    "finish", "final", "open"))
                or any(_fc.name == "run_local_command" for _fc, _ in executed))
            if (_all_success and not _dialog_open
                    and "batch stopped" not in _outputs
                    and (_complete_flag
                         or (_explicit_all and _finalizing))):
                summary = (ctx.task_complete_summary
                           or f"{task_prompt[:60]} முடிஞ்சது")
                print(f"[No-waste] task complete, final call save panninen "
                      f"(API {ctx.api_calls})", flush=True)
                bus.update_status.emit(
                    f"✅ முடிந்தது! {summary[:60]} • API {ctx.api_calls} call"
                    f" • {current_model()}")
                speak_async(summary, "Mudinjudhu. Adutha velai sollunga")
                break
            ctx.unchanged_streak = (ctx.unchanged_streak + 1
                                    if screen_unchanged else 0)
            if not screen_unchanged:
                last_sent_img_hash = new_hash
            response_parts = []
            for idx, (fc, res) in enumerate(executed):
                res_out = dict(res) if isinstance(res, dict) else {
                    "status": "success", "output": str(res)}
                is_last = (idx == len(executed) - 1)
                if is_last and screen_unchanged:
                    res_out["screen"] = "unchanged since last screenshot"
                    if ctx.unchanged_streak >= 2:
                        res_out["rule"] = (
                            "Last actions changed NOTHING on screen. Do NOT "
                            "repeat the same menu click or guessed shortcut. "
                            "Use the RULEBOOK shortcut, or click_element "
                            "from UI ELEMENTS, or a different visible "
                            "control. Check the checklist: which step is "
                            "actually unfinished?")
                if is_last and not ctx.background:
                    res_out["ui_elements"] = format_ui_elements(
                        get_active_ui_elements(60, ctx))
                if is_last:
                    res_out["done_state"] = (
                        f"steps attempted={sorted(ctx.attempted_steps)} "
                        f"explicit={sorted(ctx.explicit_steps)} "
                        f"of {len(ctx.checklist)}; "
                        f"actions done={ctx.executed_summary[-12:]}; "
                        f"field values={ctx.field_values}; "
                        f"foreground={win_title(user32.GetForegroundWindow())!r} "
                        "Do NOT redo anything in done_state. "
                        "If this batch finishes the whole task next time, "
                        "set task_complete=true in that same batch.")
                if is_last and getattr(ctx, "loop_warning", None):
                    res_out["loop_warning"] = ctx.loop_warning
                    ctx.loop_warning = None
                if is_last:
                    if len(executed) == 1 and executed[0][0].name != "run_action_batch":
                        ctx.single_action_streak = getattr(ctx, "single_action_streak", 0) + 1
                    else:
                        ctx.single_action_streak = 0
                    if ctx.single_action_streak >= 1:
                        res_out["batch_reminder"] = (
                            "You sent a single action. Your NEXT "
                            "response must be ONE run_action_batch with 3-24 predictable actions, "
                            "unless the next action opens a dialog/menu/dropdown or needs a new "
                            "screenshot to decide.")
                        ctx.single_action_streak = 0
                # Computer use: screenshot function_response-க்கு உள்ளே போகணும்,
                # வெளியே தனி part-ஆ போட்டா model-க்கு அடுத்த screen தெரியாது.
                # Kadaisi response-la mattum screenshot, mathadhellam text.
                try:
                    if is_last and not screen_unchanged:
                        fr = types.FunctionResponse(
                            name=fc.name,
                            id=getattr(fc, "id", None),
                            response=res_out,
                            parts=[make_function_response_screenshot_part(new_img)],
                        )
                    else:
                        fr = types.FunctionResponse(
                            name=fc.name,
                            id=getattr(fc, "id", None),
                            response=res_out,
                        )
                    response_parts.append(types.Part(function_response=fr))
                except Exception as fr_err:
                    print(f"[FunctionResponse fallback] {fr_err}", flush=True)
                    response_parts.append(types.Part.from_function_response(name=fc.name, response=res_out))
                    if is_last and not screen_unchanged:
                        response_parts.append(types.Part.from_bytes(data=new_img, mime_type="image/jpeg"))

            if ctx.stop_event.is_set():
                bus.update_status.emit("🛑 நிறுத்தப்பட்டது.")
                break

            contents.append(types.Content(role="user", parts=response_parts))
        else:
            bus.update_status.emit(f"⏸ {max_steps} step முடிஞ்சது, இன்னும் முடியல. தொடர சொல்லுங்க: {task_prompt[:50]}")

    except Exception as e:
        err_msg = str(e)
        print(f"[Agent பிழை] {err_msg}", flush=True)
        if "401" in err_msg or "UNAUTHENTICATED" in err_msg:
            bus.update_status.emit("❌ API Key தவறு! 🔑 பட்டனை அழுத்திப் புதிய Key போடவும்.")
        else:
            bus.update_status.emit(f"பிழை: {err_msg[:80]}")
        speak_async("அய்யோ, ஒரு பிழை வந்துடுச்சு. Panel-ல பாருங்க",
                    "Ayyo, oru pizhai vandhuduchu. Panel-la paarunga")
    finally:
        if ctx.background:
            restore_user_focus(ctx)
        else:
            bus.set_agent_panel_visible.emit(True)


_INSTANCE_MUTEX = None

if __name__ == "__main__":
    if os.name == "nt" and kernel32 is not None:
        _INSTANCE_MUTEX = kernel32.CreateMutexW(None, False, "DeskPilotSingleInstance")
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            print("[DeskPilot] already oru instance oditu iruku. "
                  "Tray-la irukura pazhaya DeskPilot-a close pannitu marupadiyum run pannunga.",
                  flush=True)
            sys.exit(0)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    load_or_ask_api_key()
    threading.Thread(target=scan_installed_apps, daemon=True).start()
    threading.Thread(target=ensure_playwright_chromium, daemon=True).start()

    if keyboard is not None:
        try:
            if STOP_HOTKEY.lower() in ("esc", "escape"):
                keyboard.on_press_key("esc", on_esc_press, suppress=False)
            else:
                keyboard.add_hotkey(STOP_HOTKEY, lambda: trigger_stop(f"{STOP_HOTKEY} மூலம் cut"))
            keyboard.add_hotkey(TOGGLE_HOTKEY, lambda: bus.toggle_bar.emit())
        except Exception as e:
            print(f"[Hotkey பிழை]: {e}", flush=True)

    overlay = OverlayWindow()
    overlay.show()
    bar = ControlBar()
    if not START_MINIMIZED:
        bar.show()

    threading.Thread(target=start_offline_wake_word_loop, args=(bar,), daemon=True).start()
    threading.Thread(target=scheduler_loop, daemon=True).start()
    _sched = [x for x in load_schedules() if x.get("enabled", True)]
    if _sched:
        bus.update_status.emit(f"⏰ {len(_sched)} scheduled task ON-ல இருக்கு.")
    sys.exit(app.exec())