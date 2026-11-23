"""Lokale Spracherkennung mit Vosk (offline), Grammatik auf die Befehle (MS2: «Vosk mit Grammatik auf 4 Wörter + [unk]»)."""
from __future__ import annotations

import json
import threading
from pathlib import Path

SAMPLE_RATE = 16000


class VoiceRecognizer:
    def __init__(self, model_dir: str | Path, words: list[str], min_conf: float):
        from vosk import KaldiRecognizer, Model, SetLogLevel   # lazy: optionale Abhängigkeit
        SetLogLevel(-1)
        self.model = Model(str(model_dir))
        self.words = [w.lower() for w in words]
        self.min_conf = min_conf
        self._KR = KaldiRecognizer
        self.lock = threading.Lock()
        self.rec = self._new()
        self.audio_s = 0.0
        self.last_text = ""

    def _new(self):
        # ensure_ascii=False: Umlaute (Kunststück) müssen als echte Zeichen ankommen
        r = self._KR(self.model, SAMPLE_RATE, json.dumps(self.words + ["[unk]"], ensure_ascii=False))
        r.SetWords(True)
        return r

    def feed(self, pcm: bytes) -> dict:
        """16 kHz, mono, int16 little endian. Rückgabe: erkannte Befehle (Wort, Konfidenz) + Text der Äusserung."""
        events: list[dict] = []
        text = ""
        with self.lock:
            self.audio_s += len(pcm) / 2 / SAMPLE_RATE
            if self.rec.AcceptWaveform(pcm):
                r = json.loads(self.rec.Result())
                text = r.get("text", "").strip()
                res = r.get("result", [])
                # Der Schiedsrichter spricht ein EINZELNES Befehlswort. Sätze oder Gerede (Vosk presst sie in die enge Grammatik)
                # werden verworfen: genau ein Wort, kein [unk], Konfidenz über der Schwelle.
                single = len(res) == 1 and text == res[0].get("word", "")
                for w in res:
                    word = w.get("word", "")
                    if word in self.words:
                        conf = float(w.get("conf", 0.0))
                        why = "" if single else "mehrere Wörter/Gerede"
                        if single and conf < self.min_conf:
                            why = "zu unsicher"
                        events.append({"word": word.upper().replace("Ü", "UE"), "conf": conf, "text": text,
                                       "accepted": not why, "why": why})
                if text:
                    self.last_text = text
        return {"events": events, "text": text}

    def reset(self) -> None:
        with self.lock:
            self.rec = self._new()
