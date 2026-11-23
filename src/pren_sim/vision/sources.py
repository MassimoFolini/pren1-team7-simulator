"""Quellen am SERVER selbst: Kamera (z. B. Pi-Kamera/USB-Kamera), Videodatei oder Mikrofon.

So greift der Simulator auf dem Raspberry Pi auf die Kamera/das Mikrofon des Pi zu und nicht auf die des Laptops, dessen Browser die
Oberfläche anzeigt (die Browser-Kamera gehört immer dem Gerät, auf dem der Browser läuft).
Kamera- und Mikrofonzugriff wurden bisher nicht an echter Hardware getestet; die Videodatei-Quelle schon.
"""
from __future__ import annotations

import threading
import time


class CaptureSource(threading.Thread):
    """Liest Bilder von einer Kamera (kind='camera', source=Index) oder einer Videodatei (kind='video', source=Pfad)."""

    def __init__(self, host, kind: str, source, fps: float = 10.0, want=("gesture", "bone"), inject=("gesture",)):
        super().__init__(daemon=True, name=f"source-{kind}")
        self.host, self.kind, self.source = host, kind, source
        self.fps, self.want, self.inject = fps, set(want), set(inject)
        self.jpeg: bytes | None = None
        self.fps_real = 0.0
        self.error = ""
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def _annotate(self, img, res):
        import cv2
        h, w = img.shape[:2]
        g = res.get("gesture") or {}
        if g.get("hand"):
            pts = [(int(x * w), int(y * h)) for x, y in g["landmarks"]]
            from .gesture import CONN
            for a, b in CONN:
                cv2.line(img, pts[a], pts[b], (80, 220, 120), 2)
            cv2.putText(img, f"{g.get('label')} {g.get('conf', 0):.2f}" if g.get("label") else "Hand", (8, 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (80, 220, 120), 2)
        for b in res.get("bone") or []:
            x, y, bw, bh = [int(v) for v in (b["bbox"][0] * w, b["bbox"][1] * h, b["bbox"][2] * w, b["bbox"][3] * h)]
            cv2.rectangle(img, (x, y), (x + bw, y + bh), (60, 200, 255), 2)
            cv2.putText(img, f"Knochen {b['conf']:.2f} {b['dist']:.1f}m", (x, max(12, y - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (60, 200, 255), 1)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok:
            self.jpeg = buf.tobytes()

    def run(self) -> None:
        try:
            import cv2
            cap = cv2.VideoCapture(int(self.source) if self.kind == "camera" else str(self.source))
            if not cap.isOpened():
                self.error = "Quelle lässt sich nicht öffnen"
                return
            period, n, t_fps = 1.0 / self.fps, 0, time.time()
            while not self._stop:
                t0 = time.time()
                ok, frame = cap.read()
                if not ok:
                    if self.kind == "video":
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)      # Video wiederholen
                        continue
                    self.error = "keine Bilder von der Kamera"
                    time.sleep(0.5)
                    continue
                try:
                    res = self.host.vision.analyze(frame, self.want, src="server", video=True)
                    self.host.apply_vision(res, self.inject)
                    self._annotate(frame, res)
                except Exception as e:      # noqa: BLE001
                    self.error = repr(e)
                n += 1
                if time.time() - t_fps >= 2.0:
                    self.fps_real, n, t_fps = n / (time.time() - t_fps), 0, time.time()
                time.sleep(max(0.0, period - (time.time() - t0)))
            cap.release()
        except Exception as e:      # noqa: BLE001
            self.error = repr(e)


class MicSource(threading.Thread):
    """Liest das Mikrofon des Servers (sounddevice, 16 kHz mono) und füttert die Vosk-Erkennung."""

    kind = "mic"

    def __init__(self, host, device=None):
        super().__init__(daemon=True, name="source-mic")
        self.host, self.source, self.device = host, device if device is not None else "default", device
        self.fps_real, self.error, self.jpeg = 0.0, "", None
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        try:
            import queue

            import sounddevice as sd
            q: queue.Queue = queue.Queue()
            with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=4800, device=self.device,
                                   callback=lambda data, frames, t, status: q.put(bytes(data))):
                while not self._stop:
                    try:
                        pcm = q.get(timeout=0.5)
                    except queue.Empty:
                        continue
                    r = self.host.vision.feed_audio(pcm)
                    self.host.apply_voice(r)
        except Exception as e:      # noqa: BLE001
            self.error = repr(e)
