"""Tests der ECHTEN Erkennung (Sprache, Gesten, Knochen). Werden übersprungen, wenn die optionalen Pakete/Modelle fehlen.

    pip install -e ".[vision]"  und  python -m pren_sim fetch-models
Testdaten: tests/data (Handfotos von MediaPipe, Sim-Kamerabilder mit wahrer Knochenlage, mit Windows-Stimme erzeugte Sprachaufnahmen).
"""
import importlib.util
import json
import math
import sys
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DATA = ROOT / "tests" / "data"


def have(*mods):
    return all(importlib.util.find_spec(m) is not None for m in mods)


@unittest.skipUnless(have("cv2", "numpy"), "opencv/numpy fehlen")
class KnochenBild(unittest.TestCase):
    """Farbsegmentierung auf Bildern der 3D-Roboterkamera (640x480, 66°)."""

    @classmethod
    def setUpClass(cls):
        import cv2
        from pren_sim.config import VisionConfig
        from pren_sim.vision import bone
        cls.cv2, cls.vc, cls.bone = cv2, VisionConfig(), bone
        cls.truth = {t["n"]: t for t in json.loads((DATA / "simcam" / "truth.json").read_text())}

    def detect(self, n):
        return self.bone.detect(self.cv2.imread(str(DATA / "simcam" / f"t{n}.jpg")), self.vc)

    def sichtbar(self, t):
        return abs(t["brg"]) < 30 and 0.3 < t["dist"] < 5.0

    def test_sichtbarer_knochen_wird_gefunden_mit_peilung_und_distanz(self):
        n_vis = 0
        for n, t in self.truth.items():
            if not self.sichtbar(t):
                continue
            n_vis += 1
            d = self.detect(n)
            self.assertTrue(d, f"Bild {n}: Knochen bei {t['dist']} m nicht gefunden")
            self.assertLess(abs(math.degrees(d[0]["bearing"]) - t["brg"]), 3.0, f"Peilung Bild {n}")
            self.assertLess(abs(d[0]["dist"] - t["dist"]) / t["dist"], 0.35, f"Distanz Bild {n}")
        self.assertGreaterEqual(n_vis, 8)

    def test_keine_fehlalarme_ohne_knochen(self):
        """Pylonen, Rasterlinien, Klebeband, Hand/Gesicht des Schiedsrichters dürfen nicht als Knochen gelten."""
        for n, t in self.truth.items():
            if self.sichtbar(t):
                continue
            if 0.3 <= t["dist"] and abs(t["brg"]) < 33:
                continue          # am Bildrand, nicht eindeutig
            self.assertEqual(self.detect(n), [], f"Fehlalarm in Bild {n}")

    def test_kalibrierung_auf_geklickte_farbe(self):
        img = self.cv2.imread(str(DATA / "simcam" / "t16.jpg"))
        from pren_sim.config import VisionConfig
        vc = VisionConfig()
        med = self.bone.calibrate(img, 307 / 640, 262 / 480, vc)
        self.assertTrue(10 <= med[0] <= 25 and med[1] > 80)          # braun-orange, gesättigt
        self.assertTrue(self.bone.detect(img, vc))


@unittest.skipUnless(have("mediapipe", "cv2", "numpy"), "mediapipe fehlt")
class GestenFoto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import cv2
        from pren_sim.vision.gesture import HandDetector
        cls.cv2, cls.det = cv2, HandDetector()

    def gest(self, name):
        return self.det.detect(self.cv2.imread(str(DATA / name)), video=False)

    def test_zeigefinger_hoch_ist_auf(self):
        r = self.gest("pointing_up.jpg")
        self.assertEqual(r["label"], "AUF")
        self.assertGreater(r["conf"], 0.6)             # über der Brain-Schwelle

    def test_offene_hand_ist_sitz(self):
        r = self.gest("woman_hands.jpg")
        self.assertEqual(r["label"], "SITZ")
        self.assertGreater(r["conf"], 0.6)             # war der Fehler: SITZ blieb unter der Schwelle

    def test_andere_handzeichen_loesen_nichts_aus(self):
        self.assertIsNone(self.gest("thumb_up.jpg")["label"])
        self.assertIsNone(self.gest("victory.jpg")["label"])


class GestenRegeln(unittest.TestCase):
    """Regeln ohne Kamera: künstliche Handpunkte (immer ausführbar)."""

    def hand(self, idx, others_curled=True, n_ext=4):
        from pren_sim.vision.gesture import classify
        def finger(x, ext):
            return [(x, -0.09 if ext else -0.05), (x, -0.13 if ext else -0.06), (x, -0.16 if ext else -0.05), (x, -0.19 if ext else -0.04)]
        exts = [True, False, False, False] if idx == "idx" else [i < n_ext for i in range(4)]
        P = [(0, 0), (-.03, -.02), (-.05, -.04), (-.06, -.06), (-.07, -.08)]
        for x, e in zip([-.03, 0, .03, .06], exts):
            P += finger(x, e)
        wl = [(x, y, 0.0) for x, y in P]
        lm = [(0.5 + x * 3, 0.6 + y * 3, 0.0) for x, y in P]
        return classify(lm, wl, 0.95)

    def test_auf(self):
        self.assertEqual(self.hand("idx")["label"], "AUF")

    def test_offene_hand_auch_mit_drei_fingern_ist_sitz(self):
        self.assertEqual(self.hand("open", n_ext=3)["label"], "SITZ")
        self.assertGreater(self.hand("open", n_ext=3)["conf"], 0.6)

    def zeigefinger_unten(self, idx_tip):
        """Hand von oben, Zeigefinger zum Boden (y wächst nach unten), übrige Finger gekrümmt.
        idx_tip: Abstand der Zeigefingerspitze vom Handgelenk; 0.138 ergibt Verhältnis ~1.14 (verkürzt wie bei PLATZ im Testvideo)."""
        from pren_sim.vision.gesture import classify
        P = [(0, 0), (-.03, .02), (-.05, .04), (-.06, .06), (-.07, .08)]
        P += [(-.03, .09), (-.03, .12), (-.03, (.12 + idx_tip) / 2), (-.03, idx_tip)]
        for x in (0, .03, .06):
            P += [(x, .05), (x, .06), (x, .04), (x, .02)]
        wl = [(x, y, 0.0) for x, y in P]
        lm = [(0.5 + x * 3, 0.3 + y * 3, 0.0) for x, y in P]
        return classify(lm, wl, 0.95)

    def test_platz_mit_verkuerztem_zeigefinger(self):
        """MediaPipe verkürzt den Zeigefinger bei PLATZ (Handrücken zur Kamera): Verhältnis 1.00-1.15 statt > 1.15."""
        r = self.zeigefinger_unten(0.138)
        self.assertLess(r["info"]["idx"], 1.15)
        self.assertEqual(r["label"], "PLATZ")

    def test_faust_nach_unten_ist_keine_geste(self):
        self.assertIsNone(self.zeigefinger_unten(0.06)["label"])


@unittest.skipUnless(have("vosk") and (ROOT / "models" / "vosk-model-small-de-0.15").is_dir(), "Vosk oder deutsches Modell fehlt")
class SpracheVosk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pren_sim.config import Config
        from pren_sim.vision.service import VisionService
        cls.vs = VisionService(Config())

    def sprechen(self, name):
        self.vs._voice = None
        w = wave.open(str(DATA / "voice" / name))
        pcm = w.readframes(w.getnframes()) + b"\x00" * 32000       # 1 s Stille beendet die Äusserung
        return self.vs.feed_audio(pcm)

    def test_einzelne_befehlswoerter_werden_akzeptiert(self):
        for datei, wort in [("09_Sitz.wav", "SITZ"), ("10_Such.wav", "SUCH"), ("11_Hier.wav", "HIER"),
                            ("12_Brav.wav", "BRAV"), ("Pinkel.wav", "PINKEL")]:
            r = self.sprechen(datei)
            acc = [e["word"] for e in r["events"] if e["accepted"]]
            self.assertEqual(acc, [wort], f"{datei}: {r}")

    def test_wort_direkt_nach_einer_kette_wird_verworfen(self):
        """Vosk trennt «sitz hier brav hier» manchmal in zwei Äusserungen; das letzte Wort allein ist kein Befehl."""
        self.vs._voice = None
        rec = self.vs._voice_rec()
        rec._last_end = 0.3                    # voriges Wort endete unmittelbar vor dem Befehl (Wortkette)
        w = wave.open(str(DATA / "voice" / "11_Hier.wav"))
        r = rec.feed(w.readframes(w.getnframes()) + bytes(32000))       # 1 s Stille beendet die Äusserung
        self.assertTrue(r["events"])
        self.assertFalse([e for e in r["events"] if e["accepted"]], r)
        self.assertIn("Wortkette", r["events"][0]["why"])

    def test_saetze_und_gerede_werden_verworfen(self):
        for datei in ("06_Das_ist_sehr_brav_von_dir.wav", "01_Guten_Tag_zusammen.wav"):
            r = self.sprechen(datei)
            self.assertFalse([e for e in r["events"] if e["accepted"]], f"{datei}: {r}")

    def test_altes_wort_kunststueck_ist_kein_befehl_mehr(self):
        """Seit 20.11.2026 heisst der Zusatzbefehl PINKEL; das frühere Platzhalterwort darf nichts auslösen."""
        r = self.sprechen("Kunststueck.wav")
        self.assertFalse([e for e in r["events"] if e["accepted"]], r)


if __name__ == "__main__":
    unittest.main()
