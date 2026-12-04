# Echte Erkennung: Sprache, Gesten, Knochen

Der Simulator hat **zwei Betriebsarten** für die Wahrnehmung des Roboters:

| | Statistisches Modell (Standard) | **Echte Erkennung** (optional, lokal auf dem Server) |
|---|---|---|
| Sprache | Wahrscheinlichkeit nach Abstand/Lärm | **Vosk** mit Grammatik auf die Befehle (offline) |
| Gesten | Wahrscheinlichkeit pro Bild | **MediaPipe** Hand Landmarker + Regeln (offline) |
| Knochen | Wahrscheinlichkeit nach Distanz/Licht | **OpenCV**-Farbsegmentierung auf echten Bildern (Plan B aus MS2) |
| Eingabe | – | Mikrofon, Webcam, Foto, Video, Bild der Sim-Kamera |
| Zweck | Software-/Ablauftests ohne Sensoren | Erkennung ausprobieren, Rechenlast auf dem Pi messen, mit eigenen Fotos prüfen |

**Wo läuft was?** Die Erkennung läuft **immer auf dem Gerät, auf dem der Server läuft** (Laptop oder Raspberry Pi). Der Browser liefert nur Rohdaten.
Webcam und Mikrofon im Browser gehören dem Gerät, auf dem der **Browser** läuft – öffnest du die Oberfläche auf dem Laptop, obwohl der Server auf dem Pi läuft,
kommen die Daten vom Laptop und werden auf dem Pi ausgewertet (die Pi-Last stimmt, die Quelle ist aber der Laptop). Für Kamera/Mikrofon **des Pi** den Server so starten:

```bash
./pi-live.sh                                                         # Pi: Pi-Kamera + Mikrofon, Live-Seite http://<pi>:8080/live.html
./run.sh serve --host 0.0.0.0 --camera pi --mic --inject gesture    # dasselbe von Hand (--camera 0 = USB-Kamera)
./run.sh serve --video demo.mp4 --inject gesture,bone                # Videodatei statt Kamera (Schleife)
```

Vorschau der Server-Kamera: `http://<server>:8080/api/vision/preview.jpg`. Pi-Kamera (`--camera pi`, über `rpicam-vid`) am Raspberry Pi 4 live getestet (27.11.2026); das Mikrofon am Server (`--mic`, `--mic-device`) noch nicht.
Messergebnisse mit Testaufnahmen: [MESSUNGEN.md](MESSUNGEN.md).

## Installation

```bash
pip install -e ".[vision]"              # numpy, opencv-python-headless, mediapipe, vosk, sounddevice
python -m pren_sim fetch-models         # deutsches Vosk-Modell (ca. 45 MB) nach models/
```

Raspberry Pi: siehe [INSTALLATION.md](INSTALLATION.md) – auf dem **Pi 4** läuft MediaPipe nur in Version 0.10.18 mit Python 3.12 (`.venv312`). Das Handmodell liegt im Repo (`src/pren_sim/vision/assets`), das Sprachmodell wird nicht eingecheckt.
Status: `GET /api/vision/status` bzw. Anzeige im Bereich «Echte Erkennung».

## Sprache (Vosk)

* Grammatik: `hier, brav, sitz, such, pinkel, [unk]` (wie in MS2 vorgesehen, Zusatzbefehl seit 20.11.2026 PINKEL). «pinkel» ist im kleinen deutschen Modell enthalten;
  synthetische Stimme: PINKEL mit Konfidenz 1.0 erkannt, das frühere Wort «Kunststück» löst nichts mehr aus (Pi 4, 02.12.2026).
* **Der Schiedsrichter spricht ein einzelnes Wort.** Vosk presst bei enger Grammatik auch Sätze in die Wörter («Das ist sehr brav von dir» → «sitz hier brav hier»).
  Deshalb zählt nur eine Äusserung, die aus **genau einem** Befehlswort besteht, mit Konfidenz ≥ 0.85 (`vision.voice_min_conf`). Alles andere wird im Protokoll als
  «Sprache verworfen» angezeigt.
* Latenz: die Erkennung folgt, wenn Vosk das Ende der Äusserung erkennt (ca. 0.5–1 s Pause nach dem Wort). Rechenzeit: ca. 25 ms je 0.3 s Ton (Laptop).
* Gemessen mit einer synthetischen deutschen Stimme (Windows «Hedda»): alle 5 Einzelwörter 100 %, 2 Fremdsätze verworfen (`tests/test_vision.py`). **Das ist keine Messung mit
  Menschen, Raumhall oder Störgeräusch** – dafür bitte mit dem Mikrofon selbst testen (Anzeige des Pegels und der erkannten Äusserung im Bereich «Echte Erkennung»).
* Kein Ton? Pegelbalken bewegt sich nicht → Browser-Berechtigung/Mikrofonauswahl; bewegt er sich, aber nichts wird erkannt → Wort allein sprechen, deutlicher, näher.

## Gesten (MediaPipe + Regeln)

Das Handmodell liefert 21 Punkte; Regeln (`vision/gesture.py`) bestimmen das Zeichen aus der Fingerstreckung (Verhältnis Fingerspitze zu Mittelgelenk, vom Handgelenk aus gemessen):

| Geste | Regel |
|---|---|
| **AUF** | nur Zeigefinger gestreckt, zeigt im Bild nach oben |
| **PLATZ** | nur Zeigefinger gestreckt, zeigt nach unten |
| **SITZ** | offene Hand: mindestens **3 von 4** Fingern gestreckt (Handfläche waagerecht erhöht die Konfidenz, ist aber nicht zwingend) |

**Fehlerbehebung SITZ:** Die erste Version verlangte alle vier Finger sicher gestreckt und eine waagerechte Handfläche; die Konfidenz lag dadurch oft unter der Brain-Schwelle (0.6) –
SITZ wurde nicht erkannt. Mit echten Fotos (Streckungsverhältnis einer offenen Hand 1.2–1.4, nicht >1.35) wurden die Schwellen auf 1.15/1.05 gesenkt und die Konfidenz auf 0.78–1.0 des Handscores angehoben.
Das Brain filtert zusätzlich über 5 von 8 Bildern. Getestet mit den MediaPipe-Beispielfotos (`tests/data`): Zeigefinger hoch → AUF 0.99, offene Hand → SITZ 0.89, Daumen hoch und Victory → keine Geste.
Eine Hand mit **Handfläche nach oben vor der Brust** (wie in der Aufgabenstellung) wurde noch nicht mit echten Fotos geprüft.

## Knochen (Bildverarbeitung)

`vision/bone.py`: HSV-Farbsegmentierung → Konturen → Filter → Peilung/Distanz/Konfidenz.

* **Farbe:** Standard passt zum Knochen im 3D-Modell. Für den **echten Knochen**: Foto laden (Bereich «Echte Erkennung» → «Foto/Video prüfen») und den Knochen **anklicken** – der Farbbereich wird kalibriert
  (`POST /api/vision/calibrate`, bzw. `vision.bone_hsv_low/high` in der Konfiguration).
* **Distanz:** aus der Bildhöhe der Kontur (Bodenebene, Kamerahöhe 0.29 m, Neigung 8°; `vision.cam_height/cam_pitch_deg` anpassen), nicht aus der scheinbaren Länge (die täuscht bei schräg liegendem Knochen).
* **Filter gegen Fehlalarme:** Blobs über dem Horizont (z. B. Hand des Schiedsrichters, Hautfarbe ≈ Knochenfarbe), Pylonen (stark gesättigtes Orange), dünne Linien (Bodenraster, Klebeband), zu geringer Kontrast zur Umgebung, Form (Seitenverhältnis 1.6–8).
* Gemessen an 21 Bildern der 3D-Kamera mit bekannter Knochenlage: alle 11 sichtbaren Knochen (0.5–3.6 m) gefunden, Peilung ≤ 3°, Distanzfehler < 35 % (typisch 5–15 %), keine Fehlalarme in den 10 Bildern ohne Knochen (`tests/test_vision.py`).
* **Grenzen:** knochenfarbener Boden (Slider «Boden knochenfarben» wirkt nur im statistischen Modell), sehr schlechtes Licht, Knochen < 0.3 m (Blindbereich der Kamera) und senkrecht zur Blickrichtung liegende Knochen. Die Farbe des echten Knochens ist unbekannt.
* **Sim-Kamera → Detektor:** Schalter «Sim-Kamera (3D) → echter Knochen-Detektor». Das 3D-Kamerabild (ohne Hilfsgrafiken) geht ca. 8× pro Sekunde an den Server, das Ergebnis ersetzt das statistische Modell im Roboter
  (Quelle wird in «Wahrnehmung» angezeigt; cyan Rahmen im Kamerabild). So prüft man die Suchstrategie mit echter Bildverarbeitung.

## Fotos und Videos prüfen

«📁 Foto / Video prüfen» lädt eine Datei in den Browser; Bilder gehen an den Server (Gesten + Knochen, Einzelbild-Modus). Fotos werden nur analysiert, nicht in den Roboter eingespeist; bei Videos/Webcam
entscheidet der Schalter «Gesten in den Roboter einspeisen». Kommandozeile ohne Oberfläche:

```bash
./run.sh vision-test --image foto1.jpg foto2.jpg --want gesture,bone
./run.sh vision-test --wav aufnahme.wav
```

## Rechenlast (Raspberry Pi)

Der Server misst die Rechenzeit je Baustein (Anzeige «Server-Rechenzeit», `GET /api/vision/status`): auf dem Entwicklungs-Laptop ca. 25–40 ms pro Handerkennung (Einzelbild), 2–6 ms Knochen (640×480), ca. 25 ms Sprache je 0.3 s Ton.
**Raspberry Pi 4** (gemessen 27.11./02.12.2026, siehe [MESSUNGEN.md](MESSUNGEN.md)): ca. 130–150 ms Handerkennung, ca. 31 ms Knochen, Sprache Echtzeitfaktor ≈ 0.1. Pi-5-Werte fehlen (kein Pi 5 vorhanden).

## Was die echte Erkennung (noch) nicht ist

Das ist **nicht** die Erkennung des späteren Roboters in der Endfassung: Das Sprachmodell ist das kleine allgemeine Modell, der Knochendetektor eine einfache Farbmethode (der Objektdetektor mit neuronalem Netz aus MS2 ist nicht trainiert),
die Gestenregeln sind Geometrie. Sie ermöglichen aber, die Pipeline, die Schnittstellen (`SensorFrame`) und die Rechenlast mit echten Daten zu untersuchen.
