"""Knochenerkennung per Farbsegmentierung (Plan B aus MS2) auf echten Bildern.

Eingabe: ein Kamerabild (BGR). Ausgabe: Peilung (links positiv), Distanz (aus der scheinbaren Länge des 21-cm-Knochens), Konfidenz.
Die Farbe des echten Knochens ist nicht bekannt: Bereich in der Konfiguration (vision.bone_hsv_low/high, OpenCV-HSV: H 0-179) oder
im Oberfläche per Klick auf den Knochen kalibrieren. Auf knochenfarbenem Boden versagt dieses Verfahren – das ist gewollt sichtbar (Risiko).
"""
from __future__ import annotations

import math

from ..config import VisionConfig


def detect(bgr, vc: VisionConfig, hfov_deg: float = 66.0, bone_len: float = 0.21) -> list[dict]:
    import cv2
    import numpy as np
    h0, w0 = bgr.shape[:2]
    sc = min(1.0, vc.process_width / w0)
    im = cv2.resize(bgr, (max(8, int(w0 * sc)), max(8, int(h0 * sc))), interpolation=cv2.INTER_AREA) if sc < 1.0 else bgr
    h, w = im.shape[:2]
    hsv = cv2.cvtColor(cv2.GaussianBlur(im, (3, 3), 0), cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array(vc.bone_hsv_low, np.uint8), np.array(vc.bone_hsv_high, np.uint8))
    k = np.ones((3, 3), np.uint8)
    mask = cv2.morphologyEx(cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k), cv2.MORPH_OPEN, k)
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    # Pylonen (Spielfeldecken, FAQ 8) sind stark gesättigtes Orange; ihre Schattenseiten liegen im Knochen-Farbbereich -> Umgebung sperren
    pyl = cv2.dilate(cv2.inRange(hsv, np.array([5, 190, 50], np.uint8), np.array([26, 255, 255], np.uint8)), np.ones((9, 9), np.uint8))
    f_px = (w / 2) / math.tan(math.radians(hfov_deg / 2))
    min_area = vc.min_area * (w / 640.0) ** 2
    out = []
    for c in cnts:
        area = cv2.contourArea(c)
        if area < min_area:
            continue
        (cx, cy), (rw, rh), _ = cv2.minAreaRect(c)
        long_, short = max(rw, rh), min(rw, rh)
        sc_w = w / 640.0
        if short < 3.0 * sc_w or long_ < 8 * sc_w:      # dünne Linien (Bodenraster, Klebeband-Kanten) sind kein Knochen
            continue
        aspect = long_ / short
        if not (vc.min_aspect <= aspect <= vc.max_aspect):
            continue
        fill = area / max(1.0, rw * rh)
        cm = np.zeros(mask.shape, np.uint8)
        cv2.drawContours(cm, [c], -1, 255, -1)
        if cv2.countNonZero(cv2.bitwise_and(cm, pyl)) > 0.1 * area:
            continue
        if fill < 0.25:
            continue
        # Kontrast zur Umgebung: Rasterlinien/Klebeband-Kanten haben fast die Bodenfarbe, ein Knochen hebt sich deutlich ab
        ring = cv2.dilate(cm, np.ones((11, 11), np.uint8)) & ~cv2.dilate(cm, np.ones((3, 3), np.uint8))
        if cv2.countNonZero(ring) < 8:
            continue
        inner = np.median(im[cm > 0], axis=0)
        outer = np.median(im[ring > 0], axis=0)
        contrast = float(np.linalg.norm(inner - outer))
        if contrast < vc.min_contrast:
            continue
        # Distanz: (1) Bodenebene – der Knochen liegt am Boden, Kamerahöhe/-neigung sind bekannt (unabhängig von der Lage des Knochens);
        #          (2) aus der scheinbaren Länge (21 cm) – nur Rückfall, wird bei schräg liegendem Knochen zu gross geschätzt.
        d_size = bone_len * f_px / long_
        ang = math.radians(vc.cam_pitch_deg) + math.atan((cy - h / 2) / f_px)
        # Der Knochen liegt am Boden: Blobs über dem Horizont (z. B. Hand/Gesicht des Schiedsrichters mit knochenähnlicher Hautfarbe)
        # oder weiter als max_dist entfernt können kein Knochen im Suchbereich sein.
        if ang <= 0.035:
            continue
        d_ground = vc.cam_height / math.tan(ang)
        if d_ground > vc.max_dist:
            continue
        dist = d_ground
        conf = 0.45 + 0.2 * min(1.0, area / 60.0) + 0.2 * min(1.0, fill / 0.65) + 0.14 * (1.0 if 2.0 <= aspect <= 5.0 else 0.4)
        x, y, bw, bh = cv2.boundingRect(c)
        out.append({
            "bearing": -math.atan((cx - w / 2) / f_px),
            "dist": dist, "dist_size": d_size,
            "conf": min(0.99, conf),
            "bbox": [x / w, y / h, bw / w, bh / h],
            "area": float(area), "aspect": float(aspect), "fill": float(fill), "contrast": contrast,
        })
    out.sort(key=lambda d: -d["area"] * d["conf"])
    return out[:5]


def calibrate(bgr, nx: float, ny: float, vc: VisionConfig, radius: int = 5) -> list[int]:
    """Farbbereich aus der Stelle (nx, ny in 0..1) im Bild bestimmen (Klick auf den Knochen)."""
    import cv2
    import numpy as np
    h, w = bgr.shape[:2]
    x, y = int(nx * w), int(ny * h)
    patch = bgr[max(0, y - radius):y + radius + 1, max(0, x - radius):x + radius + 1]
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    med = np.median(hsv, axis=0)
    lo = [max(0, int(med[0]) - 10), max(0, int(med[1]) - 55), max(0, int(med[2]) - 70)]
    hi = [min(179, int(med[0]) + 10), min(255, int(med[1]) + 55), 255]
    vc.bone_hsv_low, vc.bone_hsv_high = lo, hi
    return [int(m) for m in med]
