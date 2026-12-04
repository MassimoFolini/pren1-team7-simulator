"""Gestenerkennung: MediaPipe Hand Landmarker (21 Handpunkte) + einfache Regeln für AUF, PLATZ, SITZ (Aufgabenstellung Folie 6).

    AUF   = Zeigefinger (bzw. «L») zeigt nach oben
    PLATZ = Zeigefinger zeigt zum Boden
    SITZ  = offene Hand (Handfläche vor der Brust nach oben): mindestens drei lange Finger gestreckt

Die Regeln arbeiten auf den metrischen «World»-Punkten (unabhängig von der Verkürzung im Bild).
"""
from __future__ import annotations

import math
import threading
import time
from pathlib import Path

MODEL = Path(__file__).resolve().parent / "assets" / "hand_landmarker.task"
EXT = 1.15     # Verhältnis (Fingerspitze : PIP-Gelenk) zum Handgelenk: darüber = gestreckt
CURL = 1.05    # darunter = gekrümmt
# Ein-Finger-Gesten (AUF/PLATZ): Der Zeigefinger gilt auch als gestreckt, wenn er deutlich weiter absteht als die gekrümmten
# Finger. Grund: Bei PLATZ (Handrücken zur Kamera, Finger nach unten) schätzt MediaPipe die Tiefe schlecht und der Zeigefinger
# erscheint verkürzt (Verhältnis 1.00-1.15 statt 1.30 wie bei AUF), obwohl er gerade ist (Messung Pi 4, Testvideo 27.11.2026).
IDX_REL_MIN = 1.00
IDX_GAP = 0.35
CONN = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11), (11, 12), (9, 13),
        (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]


def _d(a, b) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _ratio(w, tip: int, pip: int) -> float:
    return _d(w[tip], w[0]) / max(1e-6, _d(w[pip], w[0]))


def classify(lm, wl, score: float, vw: float = 4.0, vh: float = 3.0) -> dict:
    """lm: 21x(x, y, z) normierte Bildpunkte; wl: 21x(x, y, z) in Metern; score: Handerkennungs-Konfidenz.
    Rückgabe: {label | None, conf 0..1, info{...}}"""
    r = {"idx": _ratio(wl, 8, 6), "mid": _ratio(wl, 12, 10), "rng": _ratio(wl, 16, 14), "pnk": _ratio(wl, 20, 18)}
    vx, vy = (lm[8][0] - lm[5][0]) * vw, (lm[8][1] - lm[5][1]) * vh
    vl = math.hypot(vx, vy) or 1e-6
    up, down = -vy / vl, vy / vl                                         # Richtung des Zeigefingers im Bild
    a = [wl[5][i] - wl[0][i] for i in range(3)]
    b = [wl[17][i] - wl[0][i] for i in range(3)]
    n = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    palm_v = abs(n[1]) / (math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2) or 1e-6)      # 1 = Handfläche waagerecht
    ext = {k: v > EXT for k, v in r.items()}
    curl = {k: v < CURL for k, v in r.items()}
    n_ext = sum(ext.values())
    label, q = None, 0.0
    idx_ext = ext["idx"] or (r["idx"] > IDX_REL_MIN and r["idx"] - max(r["mid"], r["rng"], r["pnk"]) >= IDX_GAP)
    if idx_ext and curl["mid"] and curl["rng"] and curl["pnk"]:          # nur der Zeigefinger
        if up >= 0.55:
            label, q = "AUF", min(1.0, (up - 0.55) / 0.45)
        elif down >= 0.55:
            label, q = "PLATZ", min(1.0, (down - 0.55) / 0.45)
    elif n_ext >= 3:                                                   # offene Hand (mind. 3 von 4 Fingern gestreckt)
        label = "SITZ"
        q = min(1.0, 0.5 * (n_ext - 2) / 2 + 0.5 * palm_v)
    conf = 0.0
    if label:
        conf = max(0.0, min(0.99, (score or 0.8) * (0.78 + 0.22 * q)))
    return {"label": label, "conf": conf,
            "info": {**r, "up": up, "down": down, "palm_v": palm_v, "n_ext": n_ext}}


class HandDetector:
    def __init__(self):
        import mediapipe as mp
        from mediapipe.tasks.python import vision
        self.mp, self.vision = mp, vision
        buf = MODEL.read_bytes()
        base = mp.tasks.BaseOptions(model_asset_buffer=buf)

        def make(mode):
            return vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
                base_options=base, running_mode=mode, num_hands=1,
                min_hand_detection_confidence=0.45, min_hand_presence_confidence=0.45, min_tracking_confidence=0.45))
        self._video = make(vision.RunningMode.VIDEO)
        self._image = make(vision.RunningMode.IMAGE)
        self._ts = 0
        self.lock = threading.Lock()

    def detect(self, bgr, video: bool = True) -> dict:
        import cv2
        h, w = bgr.shape[:2]
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        img = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)
        with self.lock:
            if video:
                self._ts = max(self._ts + 1, int(time.monotonic() * 1000))
                res = self._video.detect_for_video(img, self._ts)
            else:
                res = self._image.detect(img)
        if not res.hand_landmarks:
            return {"hand": False, "label": None, "conf": 0.0, "landmarks": [], "info": None}
        lm = [(p.x, p.y, p.z) for p in res.hand_landmarks[0]]
        wl = [(p.x, p.y, p.z) for p in res.hand_world_landmarks[0]]
        score = res.handedness[0][0].score if res.handedness and res.handedness[0] else 0.8
        out = classify(lm, wl, score, w, h)
        out.update({"hand": True, "landmarks": [(round(x, 4), round(y, 4)) for x, y, _ in lm], "score": round(score, 2)})
        return out
