import asyncio
import difflib
import json
import math
import os
import queue
import re
import tempfile
import threading
import time

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

import cv2
import numpy as np
from PIL import Image, ImageTk

# ---------- optional voice libraries (the app still opens without them) ----------
try:
    import sounddevice as sd
except Exception as e:                       # PortAudio missing, etc.
    sd = None
    print("sounddevice not available:", e)

try:
    from faster_whisper import WhisperModel, decode_audio
except Exception as e:
    WhisperModel = decode_audio = None
    print("faster-whisper not available:", e)

try:
    import edge_tts
except Exception as e:
    edge_tts = None
    print("edge-tts not available:", e)

try:
    import openwakeword
    from openwakeword.model import Model as WakeModel
except Exception as e:
    openwakeword = WakeModel = None
    print("openwakeword not available:", e)


# ================= SETTINGS =================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DIAGRAM_DIR = os.path.join(BASE_DIR, "diagrams")   # put your own images here
FOLDER_FILE = os.path.join(BASE_DIR, "linked_folder.txt")   # remembers your folder choice

# restore a previously linked picture folder
if os.path.exists(FOLDER_FILE):
    try:
        with open(FOLDER_FILE, encoding="utf-8") as _f:
            _saved = _f.read().strip()
        if os.path.isdir(_saved):
            DIAGRAM_DIR = _saved
    except Exception as e:
        print("Could not read linked folder:", e)

WAKE_WORD = "hey_jarvis"        # built-in openwakeword model ("hey_mycroft", "alexa" also work)
WAKE_PHRASE = "Hey Jarvis"      # what the app tells the user to say
WAKE_THRESHOLD = 0.5            # raise to 0.6-0.7 if it triggers by itself
WHISPER_SIZE = "small"          # "base" = faster, "medium" = more accurate
MIC_RATE = 16000
MIC_BLOCK = 1280                # 80 ms - the block size openwakeword expects

VOICES = {                       # edge-tts voices per language
    "en": "en-US-AriaNeural",
    "ar": "ar-AE-FatimaNeural",
    "hi": "hi-IN-SwaraNeural",
    "ur": "ur-PK-UzmaNeural",
    "fr": "fr-FR-DeniseNeural",
    "es": "es-ES-ElviraNeural",
}

NUMBERS = {w: i for i, w in enumerate(
    "one two three four five six seven eight nine ten".split(), 1)}

# ================= THEME =================

BG = "#0f1117"
PANEL = "#171a23"
CARD = "#1e2230"
BORDER = "#2a2f42"
TEXT = "#e6e8ef"
MUTED = "#7d8499"
ACCENT = "#6c8cff"
ACCENT_HOVER = "#869fff"
GREEN = "#22c55e"
RED = "#ef4444"
IDLE = "#3a3f52"
CANVAS_BG = "#0b0d12"

RESAMPLE = getattr(Image, "LANCZOS", None) or Image.Resampling.LANCZOS


# ================= SPOKEN PHRASES =================

PHRASES = {
    "en": {
        "ready": "TouchSight is ready. Say {wake}, then ask for a diagram.",
        "ready_nowake": "TouchSight is ready. Press space, then ask for a diagram.",
        "loaded": "The diagram is ready: {name}. Explore it with your finger.",
        "uploaded": "The {name} has been successfully uploaded.",
        "not_found": "Sorry, I could not find that diagram. You can say: {options}.",
        "didnt_hear": "Sorry, I did not catch that. Please try again.",
        "help": "Say show me, then a diagram name. For example: {options}. Say describe to hear about the diagram.",
        "describe": "This is {name}. It has {n} shapes.",
        "upload": "Opening the file picker for a helper.",
        "no_image": "No diagram is loaded yet.",
    },
    "ar": {
        "ready": "تاتش سايت جاهز. قل {wake}، ثم اطلب رسمًا توضيحيًا.",
        "ready_nowake": "تاتش سايت جاهز. اضغط زر المسافة، ثم اطلب رسمًا توضيحيًا.",
        "loaded": "الرسم جاهز: {name}. استكشفه بإصبعك.",
        "uploaded": "تم رفع الصورة {name} بنجاح.",
        "not_found": "عذرًا، لم أجد هذا الرسم. يمكنك أن تقول: {options}.",
        "didnt_hear": "عذرًا، لم أفهم ذلك. حاول مرة أخرى.",
        "help": "قل أرني، ثم اسم الرسم. مثلًا: {options}. قل صف، لتسمع وصف الرسم.",
        "describe": "هذا {name}. فيه {n} أشكال.",
        "upload": "أفتح نافذة اختيار الملفات للمساعد.",
        "no_image": "لا يوجد رسم محمّل بعد.",
    },
    "hi": {
        "ready": "टचसाइट तैयार है। {wake} कहें, फिर कोई चित्र माँगें।",
        "ready_nowake": "टचसाइट तैयार है। स्पेस दबाएँ, फिर कोई चित्र माँगें।",
        "loaded": "चित्र तैयार है: {name}। अपनी उंगली से इसे छूकर देखें।",
        "uploaded": "{name} छवि सफलतापूर्वक अपलोड हो गई है।",
        "not_found": "माफ़ कीजिए, वह चित्र नहीं मिला। आप कह सकते हैं: {options}।",
        "didnt_hear": "माफ़ कीजिए, मैं समझ नहीं पाया। फिर से कोशिश करें।",
        "help": "मुझे दिखाओ कहें, फिर चित्र का नाम। जैसे: {options}। चित्र के बारे में सुनने के लिए वर्णन करो कहें।",
        "describe": "यह {name} है। इसमें {n} आकृतियाँ हैं।",
        "upload": "सहायक के लिए फ़ाइल चुनने की विंडो खोल रहा हूँ।",
        "no_image": "अभी कोई चित्र लोड नहीं है।",
    },
    "ur": {
        "ready": "ٹچ سائٹ تیار ہے۔ {wake} کہیں، پھر کوئی تصویر مانگیں۔",
        "ready_nowake": "ٹچ سائٹ تیار ہے۔ اسپیس دبائیں، پھر کوئی تصویر مانگیں۔",
        "loaded": "تصویر تیار ہے: {name}۔ اپنی انگلی سے اسے چھو کر دیکھیں۔",
        "uploaded": "تصویر {name} کامیابی سے اپ لوڈ ہو گئی ہے۔",
        "not_found": "معاف کیجیے، وہ تصویر نہیں ملی۔ آپ کہہ سکتے ہیں: {options}۔",
        "didnt_hear": "معاف کیجیے، میں سمجھ نہیں سکا۔ دوبارہ کوشش کریں۔",
        "help": "مجھے دکھاؤ کہیں، پھر تصویر کا نام۔ جیسے: {options}۔ تصویر کے بارے میں سننے کے لیے بیان کرو کہیں۔",
        "describe": "یہ {name} ہے۔ اس میں {n} شکلیں ہیں۔",
        "upload": "مددگار کے لیے فائل چننے کی ونڈو کھول رہا ہوں۔",
        "no_image": "ابھی کوئی تصویر لوڈ نہیں ہے۔",
    },
    "fr": {
        "ready": "TouchSight est prêt. Dites {wake}, puis demandez un schéma.",
        "ready_nowake": "TouchSight est prêt. Appuyez sur espace, puis demandez un schéma.",
        "loaded": "Le schéma est prêt : {name}. Explorez-le avec votre doigt.",
        "uploaded": "L'image {name} a été téléchargée avec succès.",
        "not_found": "Désolé, je n'ai pas trouvé ce schéma. Vous pouvez dire : {options}.",
        "didnt_hear": "Désolé, je n'ai pas compris. Réessayez.",
        "help": "Dites montre-moi, puis le nom d'un schéma. Par exemple : {options}. Dites décris pour entendre une description.",
        "describe": "Voici {name}. Il contient {n} formes.",
        "upload": "J'ouvre le sélecteur de fichiers pour un assistant.",
        "no_image": "Aucun schéma n'est encore chargé.",
    },
    "es": {
        "ready": "TouchSight está listo. Di {wake} y luego pide un diagrama.",
        "ready_nowake": "TouchSight está listo. Pulsa espacio y luego pide un diagrama.",
        "loaded": "El diagrama está listo: {name}. Explóralo con tu dedo.",
        "uploaded": "La imagen {name} se ha subido correctamente.",
        "not_found": "Lo siento, no encontré ese diagrama. Puedes decir: {options}.",
        "didnt_hear": "Lo siento, no te entendí. Inténtalo de nuevo.",
        "help": "Di muéstrame y luego el nombre de un diagrama. Por ejemplo: {options}. Di describe para escuchar una descripción.",
        "describe": "Esto es {name}. Tiene {n} formas.",
        "upload": "Abriendo el selector de archivos para un ayudante.",
        "no_image": "Todavía no hay ningún diagrama cargado.",
    },
}


def phrase(lang, key, **kw):
    table = PHRASES.get(lang, PHRASES["en"])
    return table.get(key, PHRASES["en"][key]).format(**kw)


def local_name(names, lang):
    """names = {"en": "...", "ar": "..."} -> the best one for this language."""
    if isinstance(names, str):
        return names
    return names.get(lang) or names.get("en") or next(iter(names.values()), "")


def _clean(s):
    return " ".join(re.sub(r"[\W_]+", " ", s.lower()).split())


# ================= BUILT-IN DIAGRAMS =================
# Each returns (rgb image array, list of touchable parts).
# A part = {"name": {lang: text}, "rect": [x1, y1, x2, y2]}  or
#          {"name": {...}, "ellipse": [cx, cy, ax, ay]}

def _blank(w=800, h=600):
    return np.full((h, w, 3), 255, np.uint8)


def draw_plant_cell():
    img, k = _blank(), (0, 0, 0)
    cv2.rectangle(img, (60, 50), (740, 550), k, 8)              # cell wall
    cv2.rectangle(img, (85, 75), (715, 525), k, 4)              # membrane
    cv2.ellipse(img, (480, 310), (170, 150), 0, 0, 360, k, 5)   # vacuole
    cv2.circle(img, (230, 220), 75, k, 6)                       # nucleus
    cv2.circle(img, (230, 220), 24, k, 5)                       # nucleolus
    chloro = [(200, 440), (340, 480), (640, 140), (650, 470)]
    for c in chloro:
        cv2.ellipse(img, c, (45, 22), 0, 0, 360, k, 5)

    chloro_name = {"en": "Chloroplast", "ar": "بلاستيدة خضراء", "hi": "हरितलवक",
                   "ur": "کلوروپلاسٹ", "fr": "Chloroplaste", "es": "Cloroplasto"}
    parts = [
        {"name": {"en": "Cell wall", "ar": "جدار الخلية", "hi": "कोशिका भित्ति",
                  "ur": "خلیے کی دیوار", "fr": "Paroi cellulaire", "es": "Pared celular"},
         "rect": [60, 50, 740, 550]},
        {"name": {"en": "Cytoplasm", "ar": "السيتوبلازم", "hi": "कोशिका द्रव्य",
                  "ur": "سائٹوپلازم", "fr": "Cytoplasme", "es": "Citoplasma"},
         "rect": [85, 75, 715, 525]},
        {"name": {"en": "Vacuole", "ar": "الفجوة العصارية", "hi": "रिक्तिका",
                  "ur": "ویکیول", "fr": "Vacuole", "es": "Vacuola"},
         "ellipse": [480, 310, 170, 150]},
        {"name": {"en": "Nucleus", "ar": "النواة", "hi": "केंद्रक",
                  "ur": "مرکزہ", "fr": "Noyau", "es": "Núcleo"},
         "ellipse": [230, 220, 75, 75]},
        {"name": {"en": "Nucleolus", "ar": "النوية", "hi": "केंद्रिका",
                  "ur": "مرکزچہ", "fr": "Nucléole", "es": "Nucléolo"},
         "ellipse": [230, 220, 24, 24]},
    ] + [{"name": chloro_name, "ellipse": [c[0], c[1], 45, 22]} for c in chloro]
    return img, parts


AXIS_PARTS = [
    {"name": {"en": "x axis", "ar": "المحور السيني", "hi": "x अक्ष", "ur": "x محور",
              "fr": "l'axe des x", "es": "el eje x"}, "rect": [40, 288, 760, 312]},
    {"name": {"en": "y axis", "ar": "المحور الصادي", "hi": "y अक्ष", "ur": "y محور",
              "fr": "l'axe des y", "es": "el eje y"}, "rect": [388, 30, 412, 570]},
]


def _graph(fn, x_min, x_max, x_scale, y_scale):
    img, k = _blank(), (0, 0, 0)
    cv2.line(img, (40, 300), (760, 300), k, 3)
    cv2.line(img, (400, 30), (400, 570), k, 3)
    xs = np.linspace(x_min, x_max, 400)
    pts = np.stack([400 + xs * x_scale, 300 - fn(xs) * y_scale], axis=1)
    pts = np.clip(pts, 0, [799, 599]).astype(np.int32)
    cv2.polylines(img, [pts], False, k, 8, cv2.LINE_AA)
    return img, [dict(p) for p in AXIS_PARTS]


def draw_parabola():
    return _graph(lambda x: x ** 2, -1.9, 1.9, 190, 75)


def draw_sine():
    return _graph(np.sin, -2 * math.pi, 2 * math.pi, 350 / (2 * math.pi), 180)


def draw_line():
    return _graph(lambda x: x, -1.4, 1.4, 190, 190)


BUILTINS = [
    {"keywords": ["plant cell", "cell"], "draw": draw_plant_cell,
     "title": {"en": "plant cell", "ar": "الخلية النباتية", "hi": "पादप कोशिका",
               "ur": "پودے کا خلیہ", "fr": "la cellule végétale", "es": "la célula vegetal"}},
    {"keywords": ["parabola", "x squared", "x square", "x²", "quadratic"], "draw": draw_parabola,
     "title": {"en": "parabola, y equals x squared", "ar": "قطع مكافئ، ص تساوي س تربيع",
               "hi": "परवलय, y बराबर x का वर्ग", "ur": "قطع مکافی، y برابر x کا مربع",
               "fr": "la parabole, y égale x au carré", "es": "la parábola, y igual a x al cuadrado"}},
    {"keywords": ["sine", "sin wave", "sinusoid", "wave"], "draw": draw_sine,
     "title": {"en": "sine wave", "ar": "موجة جيبية", "hi": "ज्या तरंग", "ur": "سائن لہر",
               "fr": "la courbe sinusoïdale", "es": "la onda senoidal"}},
    {"keywords": ["straight line", "linear", "y equals x", "y = x"], "draw": draw_line,
     "title": {"en": "straight line, y equals x", "ar": "خط مستقيم، ص تساوي س",
               "hi": "सीधी रेखा, y बराबर x", "ur": "سیدھی لکیر، y برابر x",
               "fr": "la droite, y égale x", "es": "la recta, y igual a x"}},
]


def folder_diagrams():
    """Images in the linked folder become voice-loadable. plant_cell.png -> 'plant cell'.
    An optional plant_cell.json next to it can hold a title and touchable parts."""
    found = []
    if not os.path.isdir(DIAGRAM_DIR):
        return found
    for fname in sorted(os.listdir(DIAGRAM_DIR)):
        stem, ext = os.path.splitext(fname)
        if ext.lower() not in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
            continue
        entry = {"keywords": [stem.replace("_", " ").replace("-", " ").lower()],
                 "path": os.path.join(DIAGRAM_DIR, fname),
                 "title": {"en": stem.replace("_", " ")}, "parts": []}
        meta = os.path.join(DIAGRAM_DIR, stem + ".json")
        if os.path.exists(meta):
            try:
                with open(meta, encoding="utf-8") as f:
                    data = json.load(f)
                entry["title"] = data.get("title", entry["title"])
                entry["parts"] = data.get("parts", [])
                entry["keywords"] += [k.lower() for k in data.get("keywords", [])]
            except Exception as e:
                print("Could not read", meta, e)
        found.append(entry)
    return found


def _find_by_keyword(text_en):
    """Pick the diagram whose keyword appears in the (English) request.
    The longest matching keyword wins, so 'plant cell' beats 'cell'."""
    text = " " + text_en.lower().replace(",", " ").replace(".", " ") + " "
    best, best_len = None, 0
    for entry in folder_diagrams() + BUILTINS:
        for kw in entry["keywords"]:
            if f" {kw} " in text or (len(kw) > 4 and kw in text):
                if len(kw) > best_len:
                    best, best_len = entry, len(kw)
    return best


def find_diagram(text_en):
    text = _clean(text_en)
    pics = folder_diagrams()
    names = [(_clean(k), p) for p in pics for k in p["keywords"]]
    names = [(k, p) for k, p in names if len(k) > 1]

    # 1. the exact name was said (longest name wins)
    hits = [(len(k), p) for k, p in names if f" {k} " in f" {text} "]
    if hits:
        return max(hits, key=lambda h: h[0])[1]

    # 2. "picture 3" / "number three"
    m = re.search(r"\b(?:picture|image|photo|pic|number) (?:number )?(\w+)", text)
    if m:
        word = m.group(1)
        n = int(word) if word.isdecimal() else NUMBERS.get(word, 0)
        if 1 <= n <= len(pics):
            return pics[n - 1]

    # 3. close enough (small mishearings)
    words, best, score = text.split(), None, 0.8
    for k, p in names:
        size = len(k.split())
        for i in range(len(words) - size + 1):
            r = difflib.SequenceMatcher(None, k, " ".join(words[i:i + size])).ratio()
            if r >= score:
                best, score = p, r

    # 4. otherwise try keywords / the built-in diagrams
    return best or _find_by_keyword(text_en)


def part_at(parts, x, y):
    """The smallest part that contains the point (so inner parts win)."""
    hit, hit_area = None, float("inf")
    for p in parts:
        if "rect" in p:
            x1, y1, x2, y2 = p["rect"]
            inside = x1 <= x <= x2 and y1 <= y <= y2
            area = (x2 - x1) * (y2 - y1)
        elif "ellipse" in p:
            cx, cy, ax, ay = p["ellipse"]
            inside = ((x - cx) / ax) ** 2 + ((y - cy) / ay) ** 2 <= 1
            area = math.pi * ax * ay
        else:
            continue
        if inside and area < hit_area:
            hit, hit_area = p, area
    return hit


# ================= SOUND: TONES (replaces vibration on a laptop) =================

class TonePlayer:
    """Short stereo beeps: pitch = height on screen, left/right ear = x position."""
    RATE = 44100

    def __init__(self):
        self.buf = np.zeros((0, 2), np.float32)
        self.lock = threading.Lock()
        self.stream = None
        if sd is None:
            return
        try:
            self.stream = sd.OutputStream(samplerate=self.RATE, channels=2,
                                          dtype="float32", callback=self._callback)
            self.stream.start()
        except Exception as e:
            print("Tone output failed:", e)
            self.stream = None

    def _callback(self, outdata, frames, time_info, status):
        with self.lock:
            n = min(frames, len(self.buf))
            outdata[:n] = self.buf[:n]
            outdata[n:] = 0
            self.buf = self.buf[n:]

    def play(self, freq, pan=0.5, dur=0.08, vol=0.25):
        if self.stream is None:
            return
        t = np.arange(int(self.RATE * dur)) / self.RATE
        env = np.clip(np.minimum(t, dur - t) / 0.01, 0, 1)        # soft start/end, no clicks
        wave = (np.sin(2 * np.pi * freq * t) * env * vol).astype(np.float32)
        angle = min(max(pan, 0.0), 1.0) * math.pi / 2
        stereo = np.stack([wave * math.cos(angle), wave * math.sin(angle)], axis=1)
        with self.lock:
            if len(self.buf) < self.RATE * 0.05:                   # don't pile up beeps
                self.buf = np.concatenate([self.buf, stereo])

    def close(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()


# ================= SOUND: SPEECH (edge-tts) =================

class Speaker:
    """Speaks text in a background thread. Audio is cached, so part names
    are instant the second time."""
    RATE = 24000

    def __init__(self):
        self.q = queue.Queue()
        self.cache = {}
        self.tmp = tempfile.mkdtemp(prefix="touchsight_")
        self.enabled = edge_tts is not None and sd is not None and decode_audio is not None
        if not self.enabled:
            print("Speech is off (needs edge-tts, sounddevice and faster-whisper installed).")
        threading.Thread(target=self._worker, daemon=True).start()

    def say(self, text, lang="en"):
        print(f"[say/{lang}] {text}")
        if not self.enabled or not text:
            return
        key = (text, lang)
        if key in self.cache:
            self._play(self.cache[key])
        else:
            self.stop()
            self.q.put((text, lang, True))

    def prepare(self, texts, lang="en"):
        """Make audio ahead of time (e.g. all part names of a new diagram)."""
        if self.enabled:
            for t in texts:
                if (t, lang) not in self.cache:
                    self.q.put((t, lang, False))

    def stop(self):
        if sd is not None:
            try:
                sd.stop()
            except Exception:
                pass

    def _play(self, audio):
        try:
            sd.play(audio, self.RATE)
        except Exception as e:
            print("Playback error:", e)

    def _worker(self):
        loop = asyncio.new_event_loop()
        n = 0
        while True:
            text, lang, play = self.q.get()
            key = (text, lang)
            try:
                if key not in self.cache:
                    n += 1
                    path = os.path.join(self.tmp, f"speech_{n % 50}.mp3")
                    voice = VOICES.get(lang, VOICES["en"])
                    loop.run_until_complete(edge_tts.Communicate(text, voice).save(path))
                    # faster-whisper's decoder (PyAV) turns the mp3 into samples
                    self.cache[key] = decode_audio(path, sampling_rate=self.RATE)
                if play:
                    self._play(self.cache[key])
            except Exception as e:
                print("Speech error (is the internet on?):", e)


# ================= VOICE INPUT: wake word + faster-whisper =================

class VoiceListener(threading.Thread):
    """Listens on the laptop mic. On the wake word (or SPACE) it records one
    command, transcribes it, and hands (english_text, language) to the app."""

    def __init__(self, events):
        super().__init__(daemon=True)
        self.events = events                 # queue read by the Tk main loop
        self.trigger = threading.Event()     # set by SPACE / Talk button
        self.running = True
        self.model = None
        self.wake = None

    def post(self, kind, *args):
        self.events.put((kind, args))

    def run(self):
        if sd is None or WhisperModel is None:
            self.post("voice_status", "Voice off: install sounddevice + faster-whisper", False)
            return

        self.post("voice_status", "Loading speech model… (first run downloads it)", False)
        try:
            self.model = WhisperModel(WHISPER_SIZE, device="cpu", compute_type="int8")
        except Exception as e:
            self.post("voice_status", f"Speech model failed: {e}", False)
            return

        if WakeModel is not None:
            try:
                try:
                    openwakeword.utils.download_models([WAKE_WORD])
                except Exception as e:
                    print("Wake word download skipped:", e)
                self.wake = WakeModel(wakeword_models=[WAKE_WORD], inference_framework="onnx")
            except Exception as e:
                print("Wake word off:", e)
                self.wake = None

        self.post("voice_ready", self.wake is not None)

        try:
            with sd.InputStream(samplerate=MIC_RATE, channels=1, dtype="int16",
                                blocksize=MIC_BLOCK) as stream:
                while self.running:
                    block, _ = stream.read(MIC_BLOCK)
                    block = block[:, 0]

                    fired = False
                    if self.trigger.is_set():
                        self.trigger.clear()
                        fired = True
                    elif self.wake is not None:
                        scores = self.wake.predict(block)
                        fired = max(scores.values(), default=0) >= WAKE_THRESHOLD

                    if fired:
                        self.post("listening")
                        audio = self.record_command(stream)
                        if self.wake is not None:
                            self.wake.reset()
                        self.post("voice_status", "Thinking…", True)
                        text, lang = self.transcribe(audio)
                        self.post("command", text, lang)
        except Exception as e:
            self.post("voice_status", f"Microphone error: {e}", False)

    def record_command(self, stream):
        """Record until ~1 s of silence after speech (max 8 s, gives up after 4 s of nothing)."""
        blocks, noise = [], []
        started, silent_blocks = False, 0
        per_sec = MIC_RATE // MIC_BLOCK                     # 12.5 blocks per second
        for i in range(8 * per_sec):
            block, _ = stream.read(MIC_BLOCK)
            block = block[:, 0].copy()
            blocks.append(block)
            rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))
            if i < 4:                                       # first 0.3 s = room noise
                noise.append(rms)
                continue
            threshold = max(400.0, 3.0 * (sum(noise) / len(noise)))
            if rms > threshold:
                started, silent_blocks = True, 0
            elif started:
                silent_blocks += 1
                if silent_blocks > per_sec:                 # ~1 s quiet -> done
                    break
            elif i > 4 * per_sec:                           # nobody spoke
                break
        return np.concatenate(blocks)

    def detect_supported_language(self, samples):
        """Pick the most likely language among the six the app supports
        (English, French, Spanish, Urdu, Hindi, Arabic). Returns None if
        detection is not possible, so the caller can fall back to Whisper's own guess."""
        try:
            result = self.model.detect_language(samples)
            all_probs = result[2]
            if isinstance(all_probs, dict):
                all_probs = all_probs.items()
            supported = [(code, p) for code, p in all_probs if code in PHRASES]
            if supported:
                return max(supported, key=lambda cp: cp[1])[0]
        except Exception as e:
            print("Language detection fallback:", e)
        return None

    def transcribe(self, audio):
        """task='translate' -> English text for matching, plus the detected language."""
        try:
            samples = audio.astype(np.float32) / 32768.0
            lang = self.detect_supported_language(samples)
            kwargs = {"language": lang} if lang else {}
            segments, info = self.model.transcribe(samples, task="translate",
                                                   beam_size=1, vad_filter=True, **kwargs)
            text = " ".join(s.text for s in segments).strip()
            return text, (lang or info.language)
        except Exception as e:
            print("Transcribe error:", e)
            return "", "en"


# ================= STATUS CARD WIDGET =================

class StatusCard(tk.Frame):
    """A small card with a glowing dot, a title and a state label."""

    def __init__(self, parent, title, active_color):
        super().__init__(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        self.active_color = active_color
        self.title = title

        self.dot = tk.Canvas(self, width=22, height=22, bg=CARD, highlightthickness=0)
        self.dot.pack(side="left", padx=(14, 10), pady=16)
        self.circle = self.dot.create_oval(3, 3, 19, 19, fill=IDLE, outline="")

        text_box = tk.Frame(self, bg=CARD)
        text_box.pack(side="left", fill="x", expand=True)

        self.title_label = tk.Label(text_box, text=title, bg=CARD, fg=TEXT,
                                    font=("Segoe UI", 12, "bold"), anchor="w")
        self.title_label.pack(fill="x")

        self.state_label = tk.Label(text_box, text="Idle", bg=CARD, fg=MUTED,
                                    font=("Segoe UI", 9), anchor="w")
        self.state_label.pack(fill="x")

    def set_active(self, active):
        if active:
            self.dot.itemconfig(self.circle, fill=self.active_color)
            self.state_label.config(text="Active", fg=self.active_color)
            self.config(highlightbackground=self.active_color)
        else:
            self.set_idle()

    def set_idle(self):
        self.dot.itemconfig(self.circle, fill=IDLE)
        self.state_label.config(text="Idle", fg=MUTED)
        self.config(highlightbackground=BORDER)


# ================= MAIN APP =================

class BoundaryDetector:

    def __init__(self, root):

        self.root = root
        self.root.title("TouchSight")
        self.root.geometry("1350x850")
        self.root.minsize(1000, 650)
        self.root.configure(bg=BG)

        self.image = None
        self.photo = None
        self.original_array = None

        self.boundary_mask = None
        self.contours = []

        self.x_offset = 0
        self.y_offset = 0
        self.scale = 1.0
        self._resize_job = None

        self.show_preview = tk.BooleanVar(value=True)
        self.auto_update = tk.BooleanVar(value=True)
        self.contour_mode = tk.StringVar(value="All contours")

        # TouchSight state
        self.lang = "en"
        self.title = {"en": "diagram"}
        self.parts = []
        self.current_part = None
        self.was_on_line = False
        self.last_tone = 0.0

        self.setup_styles()
        self.build_ui()
        self.build_settings_window()
        self.draw_placeholder()

        # audio + voice
        self.tones = TonePlayer()
        self.speaker = Speaker()
        self.events = queue.Queue()
        self.listener = VoiceListener(self.events)
        self.listener.start()

        self.root.bind("<space>", lambda e: self.start_talking())
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(100, self.poll_events)

    # ================= STYLES =================

    def setup_styles(self):

        style = ttk.Style()
        style.theme_use("clam")

        style.configure("Accent.TButton", background=ACCENT, foreground="white",
                        font=("Segoe UI", 10, "bold"), padding=(18, 9),
                        borderwidth=0, focusthickness=0)
        style.map("Accent.TButton", background=[("active", ACCENT_HOVER), ("pressed", ACCENT)])

        style.configure("Ghost.TButton", background=CARD, foreground=TEXT,
                        font=("Segoe UI", 10), padding=(16, 9), borderwidth=1,
                        bordercolor=BORDER, focusthickness=0)
        style.map("Ghost.TButton", background=[("active", BORDER)])

        style.configure("Dark.TCheckbutton", background=BG, foreground=TEXT,
                        font=("Segoe UI", 10), focusthickness=0)
        style.map("Dark.TCheckbutton", background=[("active", BG)],
                  indicatorcolor=[("selected", ACCENT), ("!selected", CARD)])

        style.configure("Panel.TCheckbutton", background=PANEL, foreground=TEXT,
                        font=("Segoe UI", 10), focusthickness=0)
        style.map("Panel.TCheckbutton", background=[("active", PANEL)],
                  indicatorcolor=[("selected", ACCENT), ("!selected", CARD)])

        style.configure("Dark.Horizontal.TScale", background=CARD, troughcolor=PANEL,
                        bordercolor=CARD, lightcolor=CARD, darkcolor=CARD)

        style.configure("Dark.TMenubutton", background=CARD, foreground=TEXT,
                        font=("Segoe UI", 10), padding=(10, 5),
                        bordercolor=BORDER, arrowcolor=TEXT)

    # ================= UI =================

    def build_ui(self):

        # ---------- HEADER ----------
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=22, pady=(18, 8))

        tk.Label(header, text="TouchSight", font=("Segoe UI", 20, "bold"),
                 fg=TEXT, bg=BG).pack(side="left")
        tk.Label(header, text=f"  say “{WAKE_PHRASE}” or press SPACE, then ask for a diagram",
                 font=("Segoe UI", 10), fg=MUTED, bg=BG).pack(side="left", pady=(8, 0))

        # ---------- BODY ----------
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=22, pady=(0, 18))

        # ================= LEFT PANEL =================
        left = tk.Frame(body, bg=PANEL, width=260, highlightthickness=1,
                        highlightbackground=BORDER)
        left.pack(side="left", fill="y", padx=(0, 18))
        left.pack_propagate(False)
        self.left_panel = left

        tk.Label(left, text="LIVE STATUS", font=("Segoe UI", 10, "bold"),
                 fg=MUTED, bg=PANEL).pack(anchor="w", padx=18, pady=(20, 12))

        self.green_box = StatusCard(left, "ON LINE", GREEN)
        self.green_box.pack(fill="x", padx=16, pady=6)

        self.red_box = StatusCard(left, "OFF LINE", RED)
        self.red_box.pack(fill="x", padx=16, pady=6)

        # Settings button now sits where the TOUCHING card used to be
        self.settings_btn = ttk.Button(left, text="⚙  Settings", style="Ghost.TButton",
                                       takefocus=False, command=self.toggle_settings)
        self.settings_btn.pack(fill="x", padx=16, pady=(14, 6))

        # the TOUCHING reading keeps working, just one step lower
        reading_card = tk.Frame(left, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        reading_card.pack(fill="x", padx=16, pady=(8, 6))

        tk.Label(reading_card, text="TOUCHING", font=("Segoe UI", 8, "bold"),
                 fg=MUTED, bg=CARD).pack(anchor="w", padx=14, pady=(10, 0))
        self.reading = tk.Label(reading_card, text="—", font=("Segoe UI", 16, "bold"),
                                fg=TEXT, bg=CARD, wraplength=200, justify="left")
        self.reading.pack(anchor="w", padx=14, pady=(0, 10))

        # Upload Image lives here (replaces the old position label)
        ttk.Button(left, text="Upload Image", style="Ghost.TButton", takefocus=False,
                   command=self.upload_image).pack(fill="x", padx=16, pady=(14, 4))

        self.info_label = tk.Label(left, text="No image loaded", font=("Segoe UI", 9),
                                   fg=MUTED, bg=PANEL, wraplength=220, justify="center")
        self.info_label.pack(pady=4)

        # voice card
        voice_card = tk.Frame(left, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        voice_card.pack(fill="x", padx=16, pady=(14, 6))

        tk.Label(voice_card, text="VOICE", font=("Segoe UI", 8, "bold"),
                 fg=MUTED, bg=CARD).pack(anchor="w", padx=14, pady=(10, 0))
        self.voice_status = tk.Label(voice_card, text="Starting…", font=("Segoe UI", 10),
                                     fg=TEXT, bg=CARD, wraplength=210, justify="left")
        self.voice_status.pack(anchor="w", padx=14)
        self.heard_label = tk.Label(voice_card, text="", font=("Segoe UI", 9),
                                    fg=MUTED, bg=CARD, wraplength=210, justify="left")
        self.heard_label.pack(anchor="w", padx=14, pady=(2, 8))
        ttk.Button(voice_card, text="🎤  Talk  (Space)", style="Accent.TButton",
                   takefocus=False, command=self.start_talking).pack(fill="x", padx=12, pady=(0, 12))

        ttk.Button(left, text="Reset Status", style="Ghost.TButton", takefocus=False,
                   command=self.reset_status).pack(side="bottom", fill="x", padx=16, pady=18)

        # ================= RIGHT PANEL =================
        right = tk.Frame(body, bg=BG)
        right.pack(side="right", fill="both", expand=True)

        # ---------- CANVAS (takes the whole right side, no toolbar row any more) ----------
        canvas_frame = tk.Frame(right, bg=CANVAS_BG, highlightthickness=1,
                                highlightbackground=BORDER)
        canvas_frame.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(canvas_frame, bg=CANVAS_BG, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=2, pady=2)

        # mouse AND touchscreen (a finger drag arrives as Button-1 + B1-Motion)
        self.canvas.bind("<Motion>", self.check_position)
        self.canvas.bind("<Button-1>", self.canvas_press)
        self.canvas.bind("<B1-Motion>", self.check_position)
        self.canvas.bind("<ButtonRelease-1>", self.finger_up)
        self.canvas.bind("<Leave>", self.mouse_leave)
        self.canvas.bind("<Configure>", self.on_canvas_resize)

    # ================= SETTINGS WINDOW =================

    def build_settings_window(self):
        """A landscape floating window (three columns).
        It is created once and only hidden/shown, so the slider values are kept."""
        win = tk.Toplevel(self.root)
        win.title("TouchSight Settings")
        win.configure(bg=PANEL)
        win.resizable(False, False)
        win.transient(self.root)
        win.protocol("WM_DELETE_WINDOW", self.hide_settings)
        win.withdraw()
        self.settings_win = win

        pad = tk.Frame(win, bg=PANEL)
        pad.pack(fill="both", expand=True, padx=18, pady=16)

        cols = []
        for i in range(3):
            c = tk.Frame(pad, bg=PANEL)
            c.grid(row=0, column=i, sticky="n", padx=(0 if i == 0 else 16, 0))
            cols.append(c)
        col_img, col_det, col_files = cols

        # --- column 1: image options + process ---
        self._section(col_img, "IMAGE")
        ttk.Checkbutton(col_img, text="Show boundary preview", variable=self.show_preview,
                        command=self.render_image, style="Panel.TCheckbutton",
                        takefocus=False).pack(anchor="w", pady=2)
        ttk.Checkbutton(col_img, text="Auto update", variable=self.auto_update,
                        style="Panel.TCheckbutton", takefocus=False).pack(anchor="w", pady=2)

        mode_row = tk.Frame(col_img, bg=PANEL)
        mode_row.pack(fill="x", pady=(8, 0))
        tk.Label(mode_row, text="Contour mode", font=("Segoe UI", 9),
                 fg=MUTED, bg=PANEL).pack(side="left", padx=(0, 8))
        menu = ttk.OptionMenu(mode_row, self.contour_mode, "All contours",
                              "Largest contour", "All contours",
                              command=lambda _v: self.auto_process())
        menu.configure(style="Dark.TMenubutton", width=15, takefocus=False)
        menu.pack(side="right")

        ttk.Button(col_img, text="Process Image", style="Accent.TButton", takefocus=False,
                   command=self.detect_boundaries).pack(fill="x", pady=(18, 0))

        # --- column 2: detection sliders ---
        self._section(col_det, "DETECTION")
        self.low_scale = self.create_slider(col_det, "Lower Edge Threshold", 20, 150, 40)
        self.high_scale = self.create_slider(col_det, "Upper Edge Threshold", 60, 300, 120)
        self.thickness_scale = self.create_slider(col_det, "Line Detection Thickness", 1, 20, 7)
        self.area_scale = self.create_slider(col_det, "Minimum Contour Area", 0, 5000, 0)

        # --- column 3: files ---
        self._section(col_files, "PICTURES & FILES")
        ttk.Button(col_files, text="＋  Add Picture", style="Accent.TButton", takefocus=False,
                   command=self.add_picture).pack(fill="x", pady=3)
        ttk.Button(col_files, text="Link Folder", style="Ghost.TButton", takefocus=False,
                   command=self.link_folder).pack(fill="x", pady=3)
        ttk.Button(col_files, text="Save Result", style="Ghost.TButton", takefocus=False,
                   command=self.save_result).pack(fill="x", pady=3)

        ttk.Button(pad, text="Close", style="Ghost.TButton", takefocus=False,
                   command=self.hide_settings).grid(row=1, column=0, columnspan=3,
                                                    sticky="ew", pady=(16, 0))

    @staticmethod
    def _section(parent, text):
        tk.Label(parent, text=text, font=("Segoe UI", 9, "bold"),
                 fg=MUTED, bg=PANEL).pack(anchor="w", pady=(14, 6))

    def toggle_settings(self):
        if self.settings_win.winfo_viewable():
            self.hide_settings()
        else:
            self.show_settings()

    def show_settings(self):
        win = self.settings_win
        win.update_idletasks()
        # open the window to the right of the Settings button, over the image area
        x = self.left_panel.winfo_rootx() + self.left_panel.winfo_width() + 20
        y = self.settings_btn.winfo_rooty()
        win.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        win.deiconify()
        win.lift()
        self.canvas.focus_set()

    def hide_settings(self):
        self.settings_win.withdraw()
        self.canvas.focus_set()

    # ================= SLIDERS =================

    def create_slider(self, parent, label, minimum, maximum, default):

        frame = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        frame.pack(fill="x", pady=4)

        head = tk.Frame(frame, bg=CARD)
        head.pack(fill="x", padx=12, pady=(10, 0))

        tk.Label(head, text=label, fg=TEXT, bg=CARD, font=("Segoe UI", 9)).pack(side="left")

        value_label = tk.Label(head, text=str(default), fg=ACCENT, bg=CARD,
                               font=("Consolas", 10, "bold"))
        value_label.pack(side="right")

        def on_move(v):
            value_label.config(text=str(int(float(v))))

        slider = ttk.Scale(frame, from_=minimum, to=maximum, orient="horizontal",
                           style="Dark.Horizontal.TScale", command=on_move, length=280)
        slider.set(default)
        slider.pack(fill="x", padx=12, pady=(6, 12))
        slider.bind("<ButtonRelease-1>", lambda e: self.auto_process())
        slider.get_int = lambda: int(float(slider.get()))
        return slider

    # ================= PLACEHOLDER =================

    def draw_placeholder(self):

        self.canvas.delete("all")
        w = max(self.canvas.winfo_width(), 1)
        h = max(self.canvas.winfo_height(), 1)

        self.canvas.create_text(w // 2, h // 2 - 12, text="No diagram yet",
                                fill=TEXT, font=("Segoe UI", 18, "bold"))
        self.canvas.create_text(w // 2, h // 2 + 18,
                                text=f"Say “{WAKE_PHRASE}… show me a plant cell”, or upload an image",
                                fill=MUTED, font=("Segoe UI", 11))

    # ================= VOICE EVENTS =================

    def start_talking(self):
        self.listener.trigger.set()

    def poll_events(self):
        """Handle messages from the voice thread on the Tk main thread."""
        try:
            while True:
                kind, args = self.events.get_nowait()
                if kind == "voice_status":
                    text, ok = args
                    self.voice_status.config(text=text, fg=TEXT if ok else MUTED)
                elif kind == "voice_ready":
                    has_wake = args[0]
                    self.voice_status.config(
                        text=f"Say “{WAKE_PHRASE}” or press Space" if has_wake
                        else "Press Space or Talk to speak", fg=GREEN)
                    key = "ready" if has_wake else "ready_nowake"
                    self.speaker.say(phrase("en", key, wake=WAKE_PHRASE), "en")
                elif kind == "listening":
                    self.speaker.stop()
                    self.tones.play(880, 0.5, dur=0.15, vol=0.35)      # "I'm listening" beep
                    self.voice_status.config(text="Listening…", fg=ACCENT)
                elif kind == "command":
                    self.handle_command(*args)
        except queue.Empty:
            pass
        self.root.after(100, self.poll_events)

    def options_text(self):
        names = [local_name(b["title"], self.lang) for b in BUILTINS]
        names += [local_name(d["title"], self.lang) for d in folder_diagrams()]
        return ", ".join(names[:6])

    def handle_command(self, text_en, lang):
        self.lang = lang if lang in PHRASES else "en"
        self.heard_label.config(text=f"Heard ({lang}): {text_en}" if text_en else "Heard nothing")
        self.voice_status.config(text=f"Say “{WAKE_PHRASE}” or press Space", fg=GREEN)

        t = text_en.lower()
        if not t:
            self.speaker.say(phrase(self.lang, "didnt_hear"), self.lang)
            return

        # "list the pictures" / "what pictures do you have"
        if re.search(r"\b(list|what|which)\b.*\b(pictures|images|photos)\b", _clean(text_en)):
            names = [f"{i}, {local_name(p['title'], 'en')}"
                     for i, p in enumerate(folder_diagrams(), 1)]
            self.speaker.say(". ".join(names) or "The folder has no pictures.", "en")
            return

        if "help" in t or "what can" in t:
            self.speaker.say(phrase(self.lang, "help", options=self.options_text()), self.lang)
        elif any(w in t for w in ("describe", "what is this", "what's this", "explain")):
            self.describe()
        elif any(w in t for w in ("upload", "browse", "open a file", "choose a file")):
            self.speaker.say(phrase(self.lang, "upload"), self.lang)
            self.root.after(600, self.upload_image)
        elif t.strip(" .!") in ("stop", "quiet", "be quiet", "shut up", "silence"):
            self.speaker.stop()
        else:
            entry = find_diagram(t)
            if entry:
                self.load_diagram(entry)
            else:
                self.speaker.say(phrase(self.lang, "not_found", options=self.options_text()),
                                 self.lang)

    def describe(self):
        if self.image is None:
            self.speaker.say(phrase(self.lang, "no_image"), self.lang)
            return
        n = len(self.parts) if self.parts else len(self.contours)
        self.speaker.say(phrase(self.lang, "describe",
                                name=local_name(self.title, self.lang), n=n), self.lang)

    # ================= LOADING DIAGRAMS =================

    def set_image(self, rgb_array, title, parts):
        img = Image.fromarray(rgb_array)
        img.thumbnail((2000, 2000))
        scale = img.width / rgb_array.shape[1]
        if scale != 1:                                  # keep part coordinates matching
            parts = [self._scale_part(p, scale) for p in parts]
        self.image = img
        self.original_array = np.array(img)
        self.title, self.parts = title, parts
        self.current_part = None
        self.detect_boundaries(silent=True)

    @staticmethod
    def _scale_part(p, s):
        q = dict(p)
        for key in ("rect", "ellipse"):
            if key in q:
                q[key] = [v * s for v in q[key]]
        return q

    def announce_uploaded(self, title):
        """Spoken confirmation, in the language of the user's last voice command,
        with the real picture name inserted. Only called after a successful load."""
        name = local_name(title, self.lang)
        self.speaker.say(phrase(self.lang, "uploaded", name=name), self.lang)

    def load_diagram(self, entry):
        try:
            if "draw" in entry:
                arr, parts = entry["draw"]()
            else:
                arr = np.array(Image.open(entry["path"]).convert("RGB"))
                parts = entry.get("parts", [])
            self.set_image(arr, entry["title"], parts)
        except Exception as e:
            print("Load error:", e)
            self.speaker.say(phrase(self.lang, "didnt_hear"), self.lang)
            return

        # the image is loaded and shown -> now confirm it, in the user's language
        self.announce_uploaded(self.title)
        # make every part name ready so touching is instant
        names = sorted({local_name(p["name"], self.lang) for p in self.parts})
        self.speaker.prepare(names, self.lang)

    # ================= IMAGE UPLOAD =================

    def upload_image(self):

        path = filedialog.askopenfilename(
            filetypes=[("Image Files", "*.png *.jpg *.jpeg *.bmp *.webp")])
        if not path:
            return
        try:
            arr = np.array(Image.open(path).convert("RGB"))
            stem = os.path.splitext(os.path.basename(path))[0]
            parts, title = [], {"en": stem.replace("_", " ")}
            meta = os.path.splitext(path)[0] + ".json"      # optional labels file
            if os.path.exists(meta):
                with open(meta, encoding="utf-8") as f:
                    data = json.load(f)
                parts, title = data.get("parts", []), data.get("title", title)
            self.set_image(arr, title, parts)
        except Exception as e:
            messagebox.showerror("Image Error", str(e))
            return
        self.announce_uploaded(title)

    # ================= LINKED FOLDER / ADD PICTURE =================

    def link_folder(self):
        global DIAGRAM_DIR
        path = filedialog.askdirectory(title="Choose your picture folder",
                                       parent=self.settings_win)
        self.canvas.focus_set()
        if not path:
            return
        DIAGRAM_DIR = path
        with open(FOLDER_FILE, "w", encoding="utf-8") as f:
            f.write(path)
        count = len(folder_diagrams())
        self.info_label.config(text=f"Folder linked:\n{count} pictures")
        self.speaker.say(f"Folder linked with {count} pictures.", "en")

    def add_picture(self):
        path = filedialog.askopenfilename(
            title="Choose a picture to add", parent=self.settings_win,
            filetypes=[("Image Files", "*.png *.jpg *.jpeg *.bmp *.webp")])
        if not path:
            self.canvas.focus_set()
            return

        guess = os.path.splitext(os.path.basename(path))[0].replace("_", " ").replace("-", " ")
        name = simpledialog.askstring(
            "Name your picture",
            "Name (you will say: show me <this name>):",
            initialvalue=guess, parent=self.settings_win)
        self.canvas.focus_set()          # so SPACE talks instead of re-pressing a button
        if not name:
            return

        name = " ".join(re.sub(r"[^\w\s]", " ", name).split()).lower()
        if len(name) < 2:
            messagebox.showwarning("Name too short",
                                   "Please use a name with at least 2 letters.",
                                   parent=self.settings_win)
            return

        os.makedirs(DIAGRAM_DIR, exist_ok=True)
        dest = os.path.join(DIAGRAM_DIR, name.replace(" ", "_") + ".png")
        if os.path.exists(dest) and not messagebox.askyesno(
                "Replace?", f"A picture called “{name}” already exists. Replace it?",
                parent=self.settings_win):
            return
        try:
            Image.open(path).convert("RGB").save(dest)
        except Exception as e:
            messagebox.showerror("Image Error", str(e), parent=self.settings_win)
            return

        # open it right away and announce it
        entry = next((e for e in folder_diagrams() if e.get("path") == dest), None)
        if entry:
            self.hide_settings()
            self.load_diagram(entry)

    # ================= EDGE DETECTION =================

    def auto_process(self):
        if self.auto_update.get() and self.image is not None:
            self.detect_boundaries(silent=True)

    def detect_boundaries(self, silent=False):

        if self.image is None:
            if not silent:
                messagebox.showwarning("No Image", "Please upload an image first.",
                                       parent=self.settings_win)
            return

        gray = cv2.cvtColor(self.original_array, cv2.COLOR_RGB2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)

        low = self.low_scale.get_int()
        high = max(self.high_scale.get_int(), low + 1)
        edges = cv2.Canny(blurred, low, high)

        kernel = np.ones((5, 5), np.uint8)
        closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel, iterations=2)

        contours, _ = cv2.findContours(closed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        minimum_area = self.area_scale.get_int()
        self.contours = [c for c in contours if cv2.contourArea(c) >= minimum_area]

        height, width = gray.shape
        self.boundary_mask = np.zeros((height, width), dtype=np.uint8)

        if not self.contours:
            self.render_image()
            self.reset_status()
            self.info_label.config(text="No contours detected.\nAdjust your settings.")
            return

        if self.contour_mode.get() == "Largest contour":
            selected = [max(self.contours, key=cv2.contourArea)]
        else:
            selected = self.contours

        thickness = self.thickness_scale.get_int()
        cv2.drawContours(self.boundary_mask, selected, -1, 255, thickness=thickness)

        self.info_label.config(text=(
            f"{local_name(self.title, 'en')}\n"
            f"{self.image.width} × {self.image.height} px\n"
            f"{len(selected)} of {len(self.contours)} contours used"
            + (f"\n{len(self.parts)} labelled parts" if self.parts else "")))

        self.render_image()
        self.reset_status()

    # ================= IMAGE PREVIEW =================

    def render_image(self):

        if self.image is None:
            return

        display = self.original_array.copy()
        if self.show_preview.get() and self.boundary_mask is not None:
            overlay = display.copy()
            overlay[self.boundary_mask > 0] = (0, 255, 255)
            display = cv2.addWeighted(display, 0.75, overlay, 0.25, 0)

        final_image = Image.fromarray(display)

        canvas_width = max(self.canvas.winfo_width(), 1)
        canvas_height = max(self.canvas.winfo_height(), 1)
        img_w, img_h = final_image.size

        # fit the WHOLE image inside the canvas (never cropped), small safety margin
        self.scale = max(0.01, min((canvas_width - 20) / img_w, (canvas_height - 20) / img_h))
        new_w = max(1, int(img_w * self.scale))
        new_h = max(1, int(img_h * self.scale))

        final_image = final_image.resize((new_w, new_h), RESAMPLE)
        self.photo = ImageTk.PhotoImage(final_image)

        self.canvas.delete("all")
        self.x_offset = (canvas_width - new_w) // 2
        self.y_offset = (canvas_height - new_h) // 2

        self.canvas.create_rectangle(self.x_offset - 2, self.y_offset - 2,
                                     self.x_offset + new_w + 1, self.y_offset + new_h + 1,
                                     outline=BORDER, width=1)
        self.canvas.create_image(self.x_offset, self.y_offset, anchor="nw", image=self.photo)

    # ================= RESIZE HANDLING =================

    def on_canvas_resize(self, event):
        if self._resize_job is not None:
            self.root.after_cancel(self._resize_job)
        self._resize_job = self.root.after(60, self._do_resize)

    def _do_resize(self):
        self._resize_job = None
        if self.image is not None:
            self.render_image()
        else:
            self.draw_placeholder()

    # ================= FINGER / MOUSE TRACKING =================

    def canvas_press(self, event):
        self.canvas.focus_set()
        self.check_position(event)

    def check_position(self, event):

        if self.image is None or self.boundary_mask is None:
            return

        fx = (event.x - self.x_offset) / self.scale
        fy = (event.y - self.y_offset) / self.scale
        height, width = self.boundary_mask.shape

        if not (0 <= fx < width and 0 <= fy < height):
            self.update_status(False)
            self.set_part(None)
            return

        x, y = int(fx), int(fy)

        on_line = self.boundary_mask[y, x] > 0
        self.update_status(on_line)

        # 3D sound map: pitch from height, left/right ear from x
        now = time.time()
        if on_line and (not self.was_on_line or now - self.last_tone > 0.12):
            freq = 300 + (1 - y / height) * 700          # 300 Hz bottom -> 1000 Hz top
            self.tones.play(freq, pan=x / width)
            self.last_tone = now
        self.was_on_line = on_line

        self.set_part(part_at(self.parts, x, y))

    def set_part(self, part):
        if part is self.current_part:
            return
        self.current_part = part
        if part is None:
            self.reading.config(text="—", fg=TEXT)
            return
        name = local_name(part["name"], self.lang)
        self.reading.config(text=name, fg=ACCENT)
        self.speaker.say(name, self.lang)

    def finger_up(self, event):
        self.was_on_line = False

    # ================= STATUS INDICATORS =================

    def update_status(self, inside):
        if inside:
            self.green_box.set_active(True)
            self.red_box.set_idle()
        else:
            self.red_box.set_active(True)
            self.green_box.set_idle()

    def reset_status(self):
        self.red_box.set_idle()
        self.green_box.set_idle()
        self.reading.config(text="—", fg=TEXT)
        self.current_part = None
        self.was_on_line = False

    def mouse_leave(self, event):
        if self.image is not None:
            self.update_status(False)
            self.set_part(None)
            self.was_on_line = False

    # ================= SAVE RESULT =================

    def save_result(self):

        if self.image is None or self.boundary_mask is None:
            messagebox.showwarning("Nothing to save", "Process an image first.",
                                   parent=self.settings_win)
            return

        path = filedialog.asksaveasfilename(defaultextension=".png",
                                            filetypes=[("PNG Image", "*.png")],
                                            parent=self.settings_win)
        self.canvas.focus_set()
        if not path:
            return

        overlay = self.original_array.copy()
        overlay[self.boundary_mask > 0] = (0, 255, 255)
        Image.fromarray(overlay).save(path)

        mask_path = path.rsplit(".", 1)[0] + "_mask.png"
        Image.fromarray(self.boundary_mask).save(mask_path)

        # printable raised-line version: thick black lines on white
        print_path = path.rsplit(".", 1)[0] + "_print.png"
        printable = np.full_like(self.boundary_mask, 255)
        printable[self.boundary_mask > 0] = 0
        Image.fromarray(printable).save(print_path)

        messagebox.showinfo("Saved", f"Saved:\n{path}\n{mask_path}\n{print_path}",
                            parent=self.settings_win)

    # ================= CLOSE =================

    def on_close(self):
        self.listener.running = False
        self.speaker.stop()
        self.tones.close()
        self.root.destroy()


# ================= RUN APPLICATION =================

if __name__ == "__main__":
    root = tk.Tk()
    app = BoundaryDetector(root)
    root.mainloop()