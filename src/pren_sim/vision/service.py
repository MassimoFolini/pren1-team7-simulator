"""VisionService: lädt die Erkennungs-Bausteine bei Bedarf, misst Rechenzeiten (für die Pi-Leistungsbeurteilung) und verbindet sie mit dem Simulator."""
from __future__ import annotations

import importlib.util
import threading
import time
from collections import deque
from pathlib import Path

from ..config import Config

ROOT = Path(__file__).resolve().parents[3]


def _have(m: str) -> bool:
    return importlib.util.find_spec(m) is not None


class Timing:
    def __init__(self, n: int = 30):
        self.v: deque = deque(maxlen=n)

    def add(self, ms: float) -> None:
        self.v.append(ms)

    @property
    def avg(self) -> float | None:
        return round(sum(self.v) / len(self.v), 1) if self.v else None


class VisionService:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.vc = cfg.vision
        self._hand = None
        self._voice = None
        self._lock = threading.Lock()
        self.last_img = {}                 # Quelle -> letztes BGR-Bild (für die Kalibrierung)
        self.t_gesture, self.t_bone, self.t_voice = Timing(), Timing(), Timing()
        self.frames = 0
        self.audio_in_s = 0.0
        self.last_voice = {"text": "", "t": 0.0}
        self.level = 0.0
        self.errors: dict[str, str] = {}
        self.last_result: dict = {}        # letztes Bildergebnis (ohne Landmarken) für die Live-Seite
        self.voice_log: deque = deque(maxlen=20)   # letzte Äusserungen mit Befehlen (angenommen/verworfen)

    # ------------------------------------------------------------------ Verfügbarkeit
    def model_path(self) -> Path:
        p = Path(self.vc.vosk_model)
        return p if p.is_absolute() else ROOT / p

    def status(self) -> dict:
        cv = _have("cv2") and _have("numpy")
        mp = _have("mediapipe") and cv
        vosk = _have("vosk")
        vm = self.model_path().is_dir()
        return {
            "bone": {"available": cv, "hint": "" if cv else "pip install numpy opencv-python-headless"},
            "gesture": {"available": mp, "hint": "" if mp else "pip install mediapipe numpy opencv-python-headless"},
            "voice": {"available": vosk and vm, "model": str(self.model_path()),
                      "hint": "" if vosk and vm else ("pip install vosk" if not vosk else "python -m pren_sim fetch-models")},
            "timing_ms": {"gesture": self.t_gesture.avg, "bone": self.t_bone.avg, "voice": self.t_voice.avg},
            "frames": self.frames, "audio_s": round(self.audio_in_s, 1), "level": round(self.level, 3),
            "last_voice": self.last_voice["text"], "errors": self.errors,
            "bone_hsv": [self.vc.bone_hsv_low, self.vc.bone_hsv_high],
            "live": {"result": self.last_result, "voice_log": list(self.voice_log)},
        }

    # ------------------------------------------------------------------ Bild
    def _hand_det(self):
        with self._lock:
            if self._hand is None:
                from .gesture import HandDetector
                self._hand = HandDetector()
            return self._hand

    def analyze(self, bgr, want: set, src: str = "cam", video: bool = True) -> dict:
        """Ein Kamerabild auswerten. want ⊆ {'gesture', 'bone'}."""
        from . import bone as bone_mod
        out: dict = {"w": int(bgr.shape[1]), "h": int(bgr.shape[0])}
        self.last_img[src] = bgr
        self.frames += 1
        if "gesture" in want:
            try:
                t0 = time.perf_counter()
                out["gesture"] = self._hand_det().detect(bgr, video=video)
                self.t_gesture.add((time.perf_counter() - t0) * 1000)
            except Exception as e:      # noqa: BLE001 - dem Bediener anzeigen statt abstürzen
                self.errors["gesture"] = repr(e)
                out["gesture"] = {"hand": False, "error": repr(e)}
        if "bone" in want:
            try:
                t0 = time.perf_counter()
                out["bone"] = bone_mod.detect(bgr, self.vc, self.cfg.robot.camera_fov_deg, self.cfg.field.bone_length)
                self.t_bone.add((time.perf_counter() - t0) * 1000)
            except Exception as e:      # noqa: BLE001
                self.errors["bone"] = repr(e)
                out["bone"] = []
        out["ms"] = {"gesture": self.t_gesture.avg, "bone": self.t_bone.avg}
        g = out.get("gesture") or {}
        self.last_result = {
            "t": time.time(), "src": src,
            "gesture": {k: g.get(k) for k in ("hand", "label", "conf", "score")} if "gesture" in out else None,
            "bone": [{k: round(float(b[k]), 3) for k in ("conf", "dist", "bearing")} for b in out["bone"]] if "bone" in out else None,
        }
        return out

    def analyze_jpeg(self, data: bytes, want: set, src: str = "cam", video: bool = True) -> dict:
        import cv2
        import numpy as np
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Bild nicht lesbar")
        return self.analyze(img, want, src, video)

    def calibrate(self, src: str, nx: float, ny: float) -> list:
        from . import bone as bone_mod
        img = self.last_img.get(src)
        if img is None:
            raise ValueError("noch kein Bild von dieser Quelle")
        return bone_mod.calibrate(img, nx, ny, self.vc)

    # ------------------------------------------------------------------ Ton
    def _voice_rec(self):
        with self._lock:
            if self._voice is None:
                from .voice import VoiceRecognizer
                self._voice = VoiceRecognizer(self.model_path(), list(self.vc.voice_words), self.vc.voice_min_conf)
            return self._voice

    def feed_audio(self, pcm: bytes) -> dict:
        import array
        a = array.array("h")
        a.frombytes(pcm[: len(pcm) // 2 * 2])
        if a:
            self.level = min(1.0, (sum(x * x for x in a) / len(a)) ** 0.5 / 8000.0)
        self.audio_in_s += len(pcm) / 2 / 16000
        t0 = time.perf_counter()
        r = self._voice_rec().feed(pcm)
        self.t_voice.add((time.perf_counter() - t0) * 1000)
        if r["text"]:
            self.last_voice = {"text": r["text"], "t": time.time()}
            self.voice_log.append({"t": time.time(), "text": r["text"],
                                   "events": [{k: e[k] for k in ("word", "conf", "accepted", "why")} for e in r["events"]]})
        return r
