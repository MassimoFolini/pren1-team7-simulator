"""Lokale Spracherkennung mit Vosk (offline), Grammatik auf die Befehle (MS2: «Vosk mit Grammatik auf 4 Wörter + [unk]»)."""
from __future__ import annotations

import json
import threading
from pathlib import Path

SAMPLE_RATE = 16000
UTT_MAX_S = 6.0          # so viel Ton der laufenden Äusserung wird für die Nachprüfung aufbewahrt


class VoiceRecognizer:
    """Grammatik auf die Befehlswörter + [unk]; Einzelwort mit Konfidenz >= min_conf wird angenommen.

    Grenzfälle (check_conf <= Konfidenz < min_conf) werden nachgeprüft: Dieselbe Äusserung wird OHNE Grammatik erneut
    dekodiert. Ein echtes Einzelwort ergibt dort höchstens zwei kurze Wörter über ungefähr die Dauer des Befehlsworts
    (z. B. «such» -> «du», «somit»); ein in die Grammatik gepresster Satz ergibt mehrere Wörter über eine deutlich längere
    Zeit (z. B. «guten tag zusammen» -> «such» 0.74). Grund: «such» erreicht beim Testsprecher je nach Schnitt nur 0.6-0.7,
    die Schwelle 0.85 lässt sich aber nicht pauschal senken, weil «Guten Tag zusammen» als «such» mit 0.67-0.74 erkannt wird.

    Pause vor dem Befehl (min_gap_s): Vosk zerlegt Wortketten nicht immer gleich («sitz hier brav hier» manchmal in
    «sitz hier brav» + «hier»). Ein einzelnes Wort, das fast ohne Pause auf das vorige folgt, gehört zur Kette und wird verworfen.
    """

    def __init__(self, model_dir: str | Path, words: list[str], min_conf: float, check_conf: float = 0.5,
                 check_max_words: int = 2, check_slack_s: float = 0.45, min_gap_s: float = 0.6):
        from vosk import KaldiRecognizer, Model, SetLogLevel   # lazy: optionale Abhängigkeit
        SetLogLevel(-1)
        self.model = Model(str(model_dir))
        self.words = [w.lower() for w in words]
        self.min_conf = min_conf
        self.check_conf, self.check_max_words, self.check_slack_s = check_conf, check_max_words, check_slack_s
        self.min_gap_s = min_gap_s
        self._last_end: float | None = None   # Ende des letzten Worts (Zeit im Tonstrom des Erkenners)
        self._KR = KaldiRecognizer
        self.lock = threading.Lock()
        self.rec = self._new()
        self.audio_s = 0.0
        self.last_text = ""
        self._utt = bytearray()           # Ton seit dem letzten Ergebnis (für die Nachprüfung)
        self.last_check: dict | None = None

    def _free_decode(self, pcm: bytes) -> list[dict]:
        r = self._KR(self.model, SAMPLE_RATE)          # ohne Grammatik: volles Vokabular des Modells
        r.SetWords(True)
        r.AcceptWaveform(pcm + bytes(SAMPLE_RATE))     # 0.5 s Stille
        return json.loads(r.FinalResult()).get("result", [])

    def _verify(self, w: dict, pcm: bytes) -> tuple[bool, str]:
        free = self._free_decode(pcm)
        span = (free[-1]["end"] - free[0]["start"]) if free else 0.0
        dur = float(w.get("end", 0.0)) - float(w.get("start", 0.0))
        heard = " ".join(x["word"] for x in free)
        self.last_check = {"word": w.get("word"), "free": heard, "span": round(span, 2), "dur": round(dur, 2)}
        if len(free) > self.check_max_words:
            return False, f"zu unsicher, Nachprüfung: {len(free)} Wörter «{heard}»"
        if span > dur + self.check_slack_s:
            return False, f"zu unsicher, Nachprüfung: {span:.1f} s Sprache «{heard}»"
        return True, ""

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
            self._utt += pcm
            if len(self._utt) > UTT_MAX_S * SAMPLE_RATE * 2:
                del self._utt[: len(self._utt) - int(UTT_MAX_S * SAMPLE_RATE * 2)]
            if self.rec.AcceptWaveform(pcm):
                utt, self._utt = bytes(self._utt), bytearray()
                r = json.loads(self.rec.Result())
                text = r.get("text", "").strip()
                res = r.get("result", [])
                # Der Schiedsrichter spricht ein EINZELNES Befehlswort. Sätze oder Gerede (Vosk presst sie in die enge Grammatik)
                # werden verworfen: genau ein Wort, kein [unk], Konfidenz über der Schwelle.
                single = len(res) == 1 and text == res[0].get("word", "")
                gap = (float(res[0].get("start", 0.0)) - self._last_end) if res and self._last_end is not None else None
                if res:
                    self._last_end = float(res[-1].get("end", 0.0))
                for w in res:
                    word = w.get("word", "")
                    if word in self.words:
                        conf = float(w.get("conf", 0.0))
                        why = "" if single else "mehrere Wörter/Gerede"
                        if single and gap is not None and gap < self.min_gap_s:
                            why = f"Teil einer Wortkette ({gap:.1f} s Pause)"
                        elif single and conf < self.min_conf:
                            why = "zu unsicher"
                            if conf >= self.check_conf:
                                _, why = self._verify(w, utt)
                        events.append({"word": word.upper().replace("Ü", "UE"), "conf": conf, "text": text,
                                       "accepted": not why, "why": why})
                if text:
                    self.last_text = text
        return {"events": events, "text": text}

    def reset(self) -> None:
        with self.lock:
            self.rec = self._new()
            self._utt = bytearray()
            self._last_end = None
