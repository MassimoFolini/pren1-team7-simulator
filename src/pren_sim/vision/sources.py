"""Quellen am SERVER selbst: Kamera (z. B. Pi-Kamera/USB-Kamera), Videodatei oder Mikrofon.

So greift der Simulator auf dem Raspberry Pi auf die Kamera/das Mikrofon des Pi zu und nicht auf die des Laptops, dessen Browser die
Oberfläche anzeigt (die Browser-Kamera gehört immer dem Gerät, auf dem der Browser läuft).
Getestet: Pi-Kamera (rpicam-vid) am Raspberry Pi 4 und die Videodatei-Quelle. Das Mikrofon am Server ist noch nicht an echter Hardware getestet.
"""
from __future__ import annotations

import shutil
import subprocess
import threading
import time

PI_CAMERA_NAMES = ("pi", "rpicam", "csi")


class RpicamCapture:
    """Pi-Kamera (CSI, libcamera) über `rpicam-vid` als Rohbild-Strom (YUV420) – mit derselben Schnittstelle wie cv2.VideoCapture.

    Nötig, weil cv2.VideoCapture(0) an einer CSI-Kamera auf Pi 4/5 keine brauchbaren Bilder liefert (libcamera-Stack) und
    picamera2 nur für das System-Python (3.13 unter Trixie) existiert, MediaPipe auf dem Pi 4 aber Python 3.12 braucht.
    Ein Lesethread behält nur das neueste Bild: Ist die Erkennung langsamer als die Kamera, entsteht keine Verzögerung.
    """

    def __init__(self, width: int = 640, height: int = 480, fps: float = 15.0):
        self.w, self.h = width, height
        self.frame_bytes = width * height * 3 // 2
        self.proc = None
        self._latest = None
        self._seq = 0
        self._cond = threading.Condition()
        exe = shutil.which("rpicam-vid") or shutil.which("libcamera-vid")
        if not exe:
            return
        self.proc = subprocess.Popen(
            [exe, "-t", "0", "-n", "--codec", "yuv420", "--width", str(width), "--height", str(height),
             "--framerate", str(fps), "-o", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        threading.Thread(target=self._reader, daemon=True, name="rpicam-reader").start()

    def _reader(self) -> None:
        buf = bytearray()
        out = self.proc.stdout
        while True:
            chunk = out.read(self.frame_bytes - len(buf))
            if not chunk:
                break
            buf += chunk
            if len(buf) == self.frame_bytes:
                with self._cond:
                    self._latest, self._seq = bytes(buf), self._seq + 1
                    self._cond.notify_all()
                buf = bytearray()
        with self._cond:
            self._latest = None
            self._cond.notify_all()

    def isOpened(self) -> bool:  # noqa: N802 - Schnittstelle von cv2.VideoCapture
        return self.proc is not None and self.proc.poll() is None

    def read(self):
        import cv2
        import numpy as np
        with self._cond:
            seen = self._seq
            self._cond.wait_for(lambda: self._seq != seen or not self.isOpened(), timeout=2.0)
            data = self._latest if self._seq != seen else None
        if data is None:
            return False, None
        yuv = np.frombuffer(data, np.uint8).reshape(self.h * 3 // 2, self.w)
        return True, cv2.cvtColor(yuv, cv2.COLOR_YUV2BGR_I420)

    def release(self) -> None:
        if self.isOpened():
            self.proc.terminate()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def open_capture(kind: str, source):
    """Videodatei, Kameraindex (USB/V4L2) oder Pi-Kamera ('pi')."""
    import cv2
    if kind == "camera" and str(source).lower() in PI_CAMERA_NAMES:
        return RpicamCapture()
    if kind == "camera":
        return cv2.VideoCapture(int(source))
    return cv2.VideoCapture(str(source))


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
            cap = open_capture(self.kind, self.source)
            if not cap.isOpened():
                self.error = ("Pi-Kamera: rpicam-vid fehlt oder startet nicht (rpicam-hello --list-cameras prüfen)"
                              if isinstance(cap, RpicamCapture) else "Quelle lässt sich nicht öffnen")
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
    """Liest das Mikrofon des Servers (sounddevice, mono) und füttert die Vosk-Erkennung mit 16 kHz.

    Viele USB-Headsets nehmen nur mit 44.1/48 kHz auf: Dann wird mit der Geräte-Abtastrate aufgenommen und auf 16 kHz umgerechnet.
    device: None = Standardgerät, Zahl = Index aus `python -m sounddevice`, sonst Teil des Gerätenamens (z. B. "USB").
    """

    kind = "mic"
    RATE = 16000

    def __init__(self, host, device=None):
        super().__init__(daemon=True, name="source-mic")
        if isinstance(device, str) and device.isdigit():
            device = int(device)
        self.host, self.source, self.device = host, device if device is not None else "default", device
        self.fps_real, self.error, self.jpeg = 0.0, "", None
        self.rate_in = self.RATE
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def _pick(self, sd):
        """Gewähltes Gerät, sonst das erste Gerät mit Eingang (USB bevorzugt). Pi OS Lite: Das ALSA-Standardgerät ist der
        Kopfhörerausgang ohne Eingang, ein USB-Headset bekommt eine andere Kartennummer."""
        if self.device is not None:
            return self.device
        ins = [(i, d["name"]) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]
        ins = [x for x in ins if x[1] not in ("default", "sysdefault")] or ins
        usb = [i for i, n in ins if "usb" in n.lower()]
        return usb[0] if usb else (ins[0][0] if ins else None)

    def _open(self, sd, q, dev):
        cb = lambda data, frames, t, status: q.put(bytes(data))  # noqa: E731
        try:
            sd.check_input_settings(device=dev, channels=1, dtype="int16", samplerate=self.RATE)
            self.rate_in = self.RATE
        except Exception:       # noqa: BLE001 - Gerät kann kein 16 kHz: mit seiner eigenen Rate aufnehmen
            self.rate_in = int(sd.query_devices(dev, "input")["default_samplerate"])
        return sd.RawInputStream(samplerate=self.rate_in, channels=1, dtype="int16",
                                 blocksize=int(self.rate_in * 0.3), device=dev, callback=cb)

    def _to_16k(self, pcm: bytes) -> bytes:
        if self.rate_in == self.RATE:
            return pcm
        import numpy as np
        x = np.frombuffer(pcm, np.int16).astype(np.float32)
        n_out = int(round(len(x) * self.RATE / self.rate_in))
        y = np.interp(np.linspace(0, len(x) - 1, n_out), np.arange(len(x)), x)
        return y.astype(np.int16).tobytes()

    def run(self) -> None:
        """Wartet auf ein Mikrofon (z. B. Headset erst nach dem Start angesteckt) und verbindet neu, wenn es abgezogen wird."""
        import queue
        try:
            import sounddevice as sd
        except Exception as e:      # noqa: BLE001
            self.error = repr(e)
            return
        said = ""
        while not self._stop:
            try:
                sd._terminate()          # Geräteliste neu einlesen (PortAudio kennt sonst nur die Geräte beim Start)
                sd._initialize()
                dev = self._pick(sd)
                if dev is None:
                    self.source, self.error = "–", "kein Mikrofon gefunden: USB-Headset anstecken (wird automatisch erkannt)"
                    if said != self.error:
                        print(self.error, flush=True)
                        said = self.error
                    time.sleep(3)
                    continue
                q: queue.Queue = queue.Queue()
                with self._open(sd, q, dev) as stream:
                    name = sd.query_devices(dev, "input")["name"]
                    self.source = f"{name} @ {self.rate_in} Hz" + ("" if self.rate_in == self.RATE else " -> 16 kHz")
                    self.error, said = "", ""
                    print(f"Mikrofon: {self.source}", flush=True)
                    quiet = 0
                    while not self._stop:
                        try:
                            pcm = q.get(timeout=0.5)
                        except queue.Empty:
                            quiet += 1
                            if quiet >= 6 and not stream.active:      # 3 s nichts und Strom gestoppt: Gerät abgezogen
                                raise RuntimeError("Mikrofon getrennt")
                            continue
                        quiet = 0
                        r = self.host.vision.feed_audio(self._to_16k(pcm))
                        self.host.apply_voice(r)
            except Exception as e:      # noqa: BLE001
                self.error = repr(e)
                if said != self.error:
                    print(f"Mikrofon-Fehler: {self.error} (neuer Versuch alle 3 s)", flush=True)
                    said = self.error
                time.sleep(3)
