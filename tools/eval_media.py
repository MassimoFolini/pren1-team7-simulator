#!/usr/bin/env python3
"""Messwerkzeug: die echte Erkennung des Simulators (pren_sim.vision, derselbe Code wie im Live-Betrieb) über Testaufnahmen laufen lassen.

Ergebnis je Aufnahme: Zeitachse + Zusammenfassung (Konsole), CSV und bei Videos ein Kontaktbogen mit eingezeichneten Ergebnissen.
Verwendet für die Messungen in docs/MESSUNGEN.md (Raspberry Pi 4, 27.11. und 02.12.2026).

  python tools/eval_media.py video <datei.mp4> --want gesture|bone [--fps 10] [--width 640] [--out DIR]
  python tools/eval_media.py audio <datei.m4a|wav> [--out DIR]

Pakete: wie die echte Erkennung (pip install -e ".[vision]") und zusätzlich «av» (PyAV) zum Lesen von Audiodateien.
Datenschutz: Kontaktbögen zeigen die Testperson – nicht ins Repo einchecken.
"""
from __future__ import annotations

import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1] / "src"))   # ohne PYTHONPATH aus dem Repo startbar

import argparse
import csv
import json
import math
import time
from collections import Counter
from pathlib import Path

from pren_sim.config import Config
from pren_sim.vision.service import VisionService


def fmt(t: float) -> str:
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


def annotate(cv2, img, res):
    g = res.get("gesture")
    if g and g.get("hand"):
        h, w = img.shape[:2]
        for x, y in g["landmarks"]:
            cv2.circle(img, (int(x * w), int(y * h)), 3, (0, 255, 0), -1)
        cv2.putText(img, f"{g['label'] or '-'} {g['conf']:.2f}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
    for b in res.get("bone", []) or []:
        h, w = img.shape[:2]
        x, y, bw, bh = [int(v) for v in (b["bbox"][0] * w, b["bbox"][1] * h, b["bbox"][2] * w, b["bbox"][3] * h)]
        cv2.rectangle(img, (x, y), (x + bw, y + bh), (60, 200, 255), 2)
        cv2.putText(img, f"bone {b['conf']:.2f} {b['dist']:.1f}m", (x, max(14, y - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (60, 200, 255), 1)


def run_video(a, v: VisionService, out: Path):
    import cv2
    import numpy as np
    cap = cv2.VideoCapture(a.file)
    if not cap.isOpened():
        raise SystemExit(f"cannot open {a.file}")
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    dur = n_total / src_fps if n_total else 0
    step = max(1, round(src_fps / a.fps))
    want = set(a.want.split(","))
    print(f"{a.file}: {W}x{H} @ {src_fps:.1f} fps, {dur:.1f} s, {n_total} frames; every {step}. frame, want={want}", flush=True)
    rows, thumbs, ms = [], [], []
    next_thumb, idx, t_start = 0.0, 0, time.time()
    while True:
        ok = cap.grab()
        if not ok:
            break
        if idx % step == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            t = idx / src_fps
            if a.width and frame.shape[1] > a.width:
                frame = cv2.resize(frame, (a.width, int(frame.shape[0] * a.width / frame.shape[1])), interpolation=cv2.INTER_AREA)
            t0 = time.perf_counter()
            res = v.analyze(frame, want, src="file", video=True)
            ms.append((time.perf_counter() - t0) * 1000)
            row = {"t": round(t, 2)}
            if "gesture" in want:
                g = res["gesture"]
                row.update(hand=int(bool(g.get("hand"))), label=g.get("label") or "", conf=round(g.get("conf", 0.0), 2),
                           n_ext=(g.get("info") or {}).get("n_ext", ""), up=round((g.get("info") or {}).get("up", 0), 2))
            if "bone" in want:
                bs = res["bone"] or []
                best = max(bs, key=lambda b: b["conf"]) if bs else None
                row.update(n_bone=len(bs), bone_conf=round(best["conf"], 2) if best else "",
                           bone_dist=round(best["dist"], 2) if best else "",
                           bone_bearing_deg=round(math.degrees(best["bearing"]), 1) if best else "")
            rows.append(row)
            if t >= next_thumb:
                im = frame.copy()
                annotate(cv2, im, res)
                cv2.putText(im, fmt(t), (10, im.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                thumbs.append(cv2.resize(im, (320, int(im.shape[0] * 320 / im.shape[1]))))
                next_thumb = t + a.thumb_every
            if len(rows) % 100 == 0:
                print(f"  .. {fmt(t)} / {fmt(dur)}  ({time.time() - t_start:.0f} s wall)", flush=True)
        idx += 1
    cap.release()
    stem = Path(a.file).stem
    with open(out / f"{stem}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    if thumbs:
        cols = 6
        h0 = max(t.shape[0] for t in thumbs)
        thumbs = [cv2.copyMakeBorder(t, 0, h0 - t.shape[0], 0, 0, cv2.BORDER_CONSTANT) for t in thumbs]
        while len(thumbs) % cols:
            thumbs.append(np.zeros_like(thumbs[0]))
        sheet = np.vstack([np.hstack(thumbs[i:i + cols]) for i in range(0, len(thumbs), cols)])
        cv2.imwrite(str(out / f"{stem}_sheet.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 75])

    # ---- summary: segments of constant result
    print(f"\nanalysed {len(rows)} frames in {time.time() - t_start:.0f} s wall; avg {sum(ms) / len(ms):.0f} ms/frame "
          f"(gesture {v.t_gesture.avg} ms, bone {v.t_bone.avg} ms, last 30)")
    key = (lambda r: r["label"] if r["hand"] else "(no hand)") if "gesture" in want else (lambda r: "BONE" if r["n_bone"] else "-")
    segs, cur = [], None
    for r in rows:
        k = key(r)
        if cur and cur["k"] == k:
            cur["t1"] = r["t"]; cur["n"] += 1
            cur["c"].append(r.get("conf") or r.get("bone_conf") or 0)
        else:
            cur = {"k": k, "t0": r["t"], "t1": r["t"], "n": 1, "c": [r.get("conf") or r.get("bone_conf") or 0]}
            segs.append(cur)
    # merge flicker shorter than min_seg frames into neighbours for readability
    print(f"\nsegments (>= {a.min_seg} frames):")
    for s in segs:
        if s["n"] >= a.min_seg:
            c = [x for x in s["c"] if x != ""]
            avg = sum(c) / len(c) if c else 0
            extra = ""
            if "bone" in want and s["k"] == "BONE":
                d = [r["bone_dist"] for r in rows if s["t0"] <= r["t"] <= s["t1"] and r["bone_dist"] != ""]
                extra = f"  dist {min(d):.2f}-{max(d):.2f} m" if d else ""
            print(f"  {fmt(s['t0'])} - {fmt(s['t1'])}  {s['k']:<10} {s['n']:4d} fr  avg conf {avg:.2f}{extra}")
    print("\nframe counts:", dict(Counter(key(r) for r in rows)))
    print(f"\nwritten: {out / (stem + '.csv')}, {out / (stem + '_sheet.jpg')}")


def run_audio(a, v: VisionService, out: Path):
    import av
    import numpy as np
    c = av.open(a.file)
    st = c.streams.audio[0]
    rs = av.AudioResampler(format="s16", layout="mono", rate=16000)
    pcm = bytearray()
    for fr in c.decode(st):
        for o in rs.resample(fr):
            pcm += o.to_ndarray().astype(np.int16).tobytes()
    for o in rs.resample(None):
        pcm += o.to_ndarray().astype(np.int16).tobytes()
    dur = len(pcm) / 2 / 16000
    pcm += bytes(2 * 16000)          # 1 s silence so the last utterance ends like on a live mic
    print(f"{a.file}: {dur:.1f} s audio, words={v.vc.voice_words}, min_conf={v.vc.voice_min_conf}", flush=True)
    rec = v._voice_rec()
    chunk, rows, t_start = 4800 * 2, [], time.time()
    pos = 0
    def handle(r, t):
        if r["text"]:
            print(f"  {fmt(t)}  heard: {r['text']!r}")
        for e in r["events"]:
            mark = "ACCEPT" if e["accepted"] else f"reject ({e['why']})"
            print(f"  {fmt(t)}    -> {e['word']:<12} conf {e['conf']:.2f}  {mark}")
            rows.append({"t": round(t, 2), "word": e["word"], "conf": round(e["conf"], 3), "accepted": int(e["accepted"]),
                         "why": e["why"], "text": e["text"]})
    while pos < len(pcm):
        r = v.feed_audio(bytes(pcm[pos:pos + chunk]))
        pos += chunk
        handle(r, pos / 2 / 16000)
    fin = json.loads(rec.rec.FinalResult())
    if fin.get("text"):
        print(f"  {fmt(dur)}  heard (final): {fin['text']!r}  {[(w['word'], round(w['conf'], 2)) for w in fin.get('result', [])]}")
    wall = time.time() - t_start
    print(f"\n{dur:.1f} s audio in {wall:.1f} s wall (RTF {wall / dur:.3f})")
    acc = Counter(r["word"] for r in rows if r["accepted"])
    rej = Counter(r["word"] for r in rows if not r["accepted"])
    print("accepted:", dict(acc), " rejected:", dict(rej))
    stem = Path(a.file).stem
    if rows:
        with open(out / f"{stem}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(f"written: {out / (stem + '.csv')}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=["video", "audio"])
    p.add_argument("file")
    p.add_argument("--want", default="gesture")
    p.add_argument("--fps", type=float, default=10.0)
    p.add_argument("--width", type=int, default=640)
    p.add_argument("--thumb-every", type=float, default=5.0)
    p.add_argument("--min-seg", type=int, default=5)
    p.add_argument("--out", default="results")
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    v = VisionService(Config())
    (run_video if a.kind == "video" else run_audio)(a, v, out)


if __name__ == "__main__":
    main()
