#!/usr/bin/env python3
"""Diagnose: Warum waren PLATZ (Gesten) und SUCH (Sprache) schwach? Grundlage der Anpassungen in vision/gesture.py und vision/voice.py (27.11.2026).

  python tools/analyze_weak.py gesture Gestenerkennung-Test.mp4 --t0 23 --t1 46 --out results/weak
  python tools/analyze_weak.py voice   Wortbefehl-Test.m4a --out results/weak
"""
from __future__ import annotations

import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1] / "src"))   # ohne PYTHONPATH aus dem Repo startbar

import argparse
import json
import math
from pathlib import Path

from pren_sim.config import Config


# ----------------------------------------------------------------------------------------- gesture
def gesture(a):
    import cv2
    import numpy as np
    from pren_sim.vision.gesture import CURL, EXT, HandDetector
    det = HandDetector()
    cap = cv2.VideoCapture(a.file)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(a.t0 * fps))
    step = max(1, round(fps / 10))
    idx = int(a.t0 * fps)
    rows, shots = [], []
    print(f"thresholds: extended > {EXT}, curled < {CURL}, direction >= 0.55")
    print(f"{'t':>6} {'label':<6} {'conf':>4}  {'idx':>5} {'mid':>5} {'rng':>5} {'pnk':>5}  {'up':>5} {'down':>5} n_ext  failing")
    while idx <= a.t1 * fps:
        ok = cap.grab()
        if not ok:
            break
        if idx % step == 0:
            ok, fr = cap.retrieve()
            fr = cv2.resize(fr, (640, int(fr.shape[0] * 640 / fr.shape[1])), interpolation=cv2.INTER_AREA)
            g = det.detect(fr, video=True)
            t = idx / fps
            if g["hand"]:
                i = g["info"]
                fail = []
                if not i["idx"] > EXT:
                    fail.append(f"idx not extended ({i['idx']:.2f})")
                for k in ("mid", "rng", "pnk"):
                    if not i[k] < CURL:
                        fail.append(f"{k} not curled ({i[k]:.2f})")
                if i["down"] < 0.55 and i["up"] < 0.55:
                    fail.append(f"direction ({i['down']:.2f})")
                print(f"{t:6.2f} {g['label'] or '-':<6} {g['conf']:4.2f}  {i['idx']:5.2f} {i['mid']:5.2f} {i['rng']:5.2f} {i['pnk']:5.2f}"
                      f"  {i['up']:5.2f} {i['down']:5.2f} {i['n_ext']:>5}  {'; '.join(fail) if not g['label'] or g['label'] != 'PLATZ' else ''}")
                rows.append({"t": t, "label": g["label"], **{k: i[k] for k in ("idx", "mid", "rng", "pnk", "up", "down", "n_ext")}})
                if len(shots) < 18 and (not shots or t - shots[-1][0] >= a.shot_every):
                    im = fr.copy()
                    h, w = im.shape[:2]
                    for x, y in g["landmarks"]:
                        cv2.circle(im, (int(x * w), int(y * h)), 3, (0, 255, 0), -1)
                    lm = g["landmarks"]
                    xs, ys = [p[0] * w for p in lm], [p[1] * h for p in lm]
                    cx, cy, r = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(max(xs) - min(xs), max(ys) - min(ys)) * 0.8 + 40
                    x0, y0 = int(max(0, cx - r)), int(max(0, cy - r))
                    crop = im[y0:int(min(h, cy + r)), x0:int(min(w, cx + r))]
                    crop = cv2.resize(crop, (240, 240))
                    txt = [f"{t:.1f}s {g['label'] or '-'}", f"i{i['idx']:.2f} m{i['mid']:.2f}", f"r{i['rng']:.2f} p{i['pnk']:.2f}", f"dn {i['down']:.2f}"]
                    for k, s in enumerate(txt):
                        cv2.putText(crop, s, (4, 18 + 18 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
                        cv2.putText(crop, s, (4, 18 + 18 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
                    shots.append((t, crop))
            else:
                print(f"{t:6.2f} (no hand)")
        idx += 1
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if shots:
        ims = [s[1] for s in shots]
        while len(ims) % 6:
            ims.append(np.zeros_like(ims[0]))
        sheet = np.vstack([np.hstack(ims[k:k + 6]) for k in range(0, len(ims), 6)])
        cv2.imwrite(str(out / "platz_crops.jpg"), sheet)
    json.dump(rows, open(out / "platz_rows.json", "w"))
    if rows:
        n = len(rows)
        print(f"\nhand frames: {n}; PLATZ {sum(r['label'] == 'PLATZ' for r in rows)}, AUF {sum(r['label'] == 'AUF' for r in rows)}, "
              f"SITZ {sum(r['label'] == 'SITZ' for r in rows)}, none {sum(not r['label'] for r in rows)}")
        for k, cond in (("idx", lambda v: v > EXT), ("mid", lambda v: v < CURL), ("rng", lambda v: v < CURL), ("pnk", lambda v: v < CURL),
                        ("down", lambda v: v >= 0.55)):
            vals = sorted(r[k] for r in rows)
            print(f"  {k:<4} ok in {sum(cond(v) for v in vals):3d}/{n}   median {vals[n // 2]:.2f}  range {vals[0]:.2f}..{vals[-1]:.2f}")


# ----------------------------------------------------------------------------------------- voice
def load_pcm(path):
    import av
    import numpy as np
    c = av.open(path)
    rs = av.AudioResampler(format="s16", layout="mono", rate=16000)
    parts = []
    for fr in c.decode(c.streams.audio[0]):
        parts += [o.to_ndarray().reshape(-1) for o in rs.resample(fr)]
    parts += [o.to_ndarray().reshape(-1) for o in rs.resample(None)]
    return np.concatenate(parts).astype(np.int16)


def segments(x, rate=16000, win=0.02, pad=0.25, min_gap=0.6, min_len=0.12):
    """Energy-based utterance segmentation."""
    import numpy as np
    n = int(rate * win)
    fr = x[: len(x) // n * n].astype(np.float32).reshape(-1, n)
    db = 20 * np.log10(np.sqrt((fr ** 2).mean(1)) + 1e-3)
    noise = np.percentile(db, 20)
    thr = max(noise + 15, np.percentile(db, 97) - 28)     # relativ zur Sprachlautstärke (saubere Aufnahmen: Hall/Atmen nicht mitzählen)
    on = db > thr
    segs, start, last = [], None, None
    for i, v in enumerate(on):
        if v:
            if start is None:
                start = i
            last = i
        elif start is not None and (i - last) * win > min_gap:
            segs.append((start, last)); start = None
    if start is not None:
        segs.append((start, last))
    out = []
    for s, e in segs:
        if (e - s + 1) * win >= min_len:
            peak = float(db[s:e + 1].max())
            out.append((max(0.0, s * win - pad), min(len(x) / rate, (e + 1) * win + pad), (e - s + 1) * win, peak - noise))
    return out, noise


def voice(a):
    import numpy as np
    from vosk import KaldiRecognizer, Model, SetLogLevel
    SetLogLevel(-1)
    cfg = Config()
    model = Model(str(Path(a.model)))
    words = [w.lower() for w in cfg.vision.voice_words]
    x = load_pcm(a.file)
    segs, noise = segments(x)
    print(f"{len(segs)} utterances, noise floor {noise:.0f} dBFS, min_conf {cfg.vision.voice_min_conf}")
    print(f"{'t':>6} {'len':>4} {'SNR':>4}  {'grammar':<26} {'free (no grammar)':<28} alternatives (grammar)")
    res = []
    for t0, t1, speech_len, snr in segs:
        pcm = x[int(t0 * 16000):int(t1 * 16000)].tobytes() + bytes(16000)
        g = KaldiRecognizer(model, 16000, json.dumps(words + ["[unk]"], ensure_ascii=False)); g.SetWords(True)
        g.AcceptWaveform(pcm); rg = json.loads(g.FinalResult())
        f = KaldiRecognizer(model, 16000); f.SetWords(True)
        f.AcceptWaveform(pcm); rf = json.loads(f.FinalResult())
        al = KaldiRecognizer(model, 16000, json.dumps(words + ["[unk]"], ensure_ascii=False)); al.SetMaxAlternatives(4)
        al.AcceptWaveform(pcm); ra = json.loads(al.FinalResult())
        gtxt = " ".join(f"{w['word']}:{w['conf']:.2f}" for w in rg.get("result", [])) or "-"
        ftxt = " ".join(f"{w['word']}:{w['conf']:.2f}" for w in rf.get("result", [])) or "-"
        alts = ", ".join(f"{x2['text'] or '∅'}({x2['confidence']:.0f})" for x2 in ra.get("alternatives", [])[:4])
        print(f"{t0:6.1f} {speech_len:4.2f} {snr:4.0f}  {gtxt:<26} {ftxt:<28} {alts}")
        res.append({"t0": t0, "t1": t1, "len": speech_len, "snr": snr, "grammar": rg.get("result", []), "free": rf.get("result", []),
                    "alts": ra.get("alternatives", [])})
        if a.save_such and any(w["word"] == "such" for w in rg.get("result", [])):
            import wave
            out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
            with wave.open(str(out / f"such_{t0:06.1f}.wav"), "wb") as wf:
                wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(16000)
                wf.writeframes(x[int(t0 * 16000):int(t1 * 16000)].tobytes())
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out / "voice_utts.json", "w"), ensure_ascii=False)
    # summary per word (single-word utterances in grammar mode)
    print("\nsingle-word utterances, grammar confidence per word:")
    by = {}
    for r in res:
        if len(r["grammar"]) == 1:
            w = r["grammar"][0]
            by.setdefault(w["word"], []).append((round(w["conf"], 2), r["len"], round(r["snr"])))
    for w, v in by.items():
        print(f"  {w:<11} n={len(v):2d}  conf {[c for c, _, _ in v]}  len {[round(l, 2) for _, l, _ in v]}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=["gesture", "voice"])
    p.add_argument("file")
    p.add_argument("--t0", type=float, default=0)
    p.add_argument("--t1", type=float, default=1e9)
    p.add_argument("--shot-every", type=float, default=0.8)
    p.add_argument("--model", default=str(Path(__file__).resolve().parents[1] / "models" / "vosk-model-small-de-0.15"))
    p.add_argument("--save-such", action="store_true")
    p.add_argument("--out", default="results/weak")
    a = p.parse_args()
    (gesture if a.kind == "gesture" else voice)(a)


if __name__ == "__main__":
    main()
