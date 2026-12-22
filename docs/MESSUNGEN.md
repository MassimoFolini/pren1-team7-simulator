# Messungen der echten Erkennung auf dem Raspberry Pi

Ergebnisse der echten Erkennung (`src/pren_sim/vision/`, derselbe Code wie im Live-Betrieb mit `pi-live.sh`) auf **Testaufnahmen**.
Auswertung mit `tools/eval_media.py` (Zeitachse, CSV, Kontaktbogen). Rohdaten (CSV, Logs) liegen nicht im Repo (`results/` ist ignoriert),
die Kontaktbögen zeigen die Testperson und werden deshalb **nicht** eingecheckt.

## Aufbau

| Punkt | Wert |
|---|---|
| Rechner | **Raspberry Pi 4 Model B, 4 GB** (vorhandene, gebrauchte Test-Hardware; das Konzept V2 sieht einen Pi 5 vor) |
| System | Debian 13 «Trixie» (Raspberry Pi OS), System-Python 3.13 |
| Python für die Erkennung | 3.12 in `.venv312` (mit `uv` erstellt): MediaPipe ≥ 1.0 braucht AES-Befehle, die dem Cortex-A72 des Pi 4 fehlen → **mediapipe 0.10.18** |
| Pakete | vosk 0.3.45, opencv-python-headless 4.11, numpy 1.26, sounddevice 0.5.6, av 19.0 |
| Kamera am Pi | Camera Module 3 (Sensor IMX708), über `rpicam-vid` (`--camera pi`) |
| Sprachmodell | vosk-model-small-de-0.15, Grammatik bei den Messungen `hier, brav, sitz, such, kunststück, [unk]` (seit 02.12. `pinkel` statt `kunststück`), Schwelle 0.85 |
| Kühlung | Temperatur nach ca. 4 min Auswertung 75.9 °C, keine Drosselung (`get_throttled = 0x0`) |

## Live-Test mit der Pi-Hardware (27.11.2026, Campus)

Aufbau: Raspberry Pi 4 mit der Pi-Kamera (Camera Module 3), die auch für den Roboter vorgesehen ist, und dem Knochen; Start mit `./pi-live.sh`,
Anzeige der Ergebnisse auf `live.html` im Browser des Laptops. Die Live-Seite speichert nichts – es gibt deshalb **keine Messwerte, nur die Beobachtungen des Teams**:

| Teilfunktion | Beobachtung (Team) |
|---|---|
| Gesten | funktionierten **fehlerfrei**, ohne spürbare Verzögerung |
| Knochen | wurde **grundsätzlich erkannt**, Rechenleistung ausreichend; aber **Fehlerkennungen** (andere Gegenstände als Knochen erkannt) und **keine Erkennung bei ungünstigen Winkeln** → Erkennung für den Roboter weiter optimieren |
| Sprache | Mikrofon am Pi nicht getestet |

Die Beobachtungen passen zu den Auswertungen der Aufnahmen unten (Gesten sicher, Knochen mit Fehldetektionen). Zur Verzögerung: Bei ca. 7 Bildern/s (Pi 4) und
dem Brain-Filter 5 von 8 Bildern dauert es ca. 0.7–1 s bis zum Befehl – das deckt sich mit «keine spürbare Verzögerung» und dem Kriterium Latenz ≤ 1 s (K2);
das Kriterium Bildrate ≥ 10 Bilder/s ist formal trotzdem nicht erfüllt.

## Testaufnahmen

Eine Testperson, Innenraum. Licht und Lärm wurden **nicht gemessen**. Die Aufnahmen stammen **nicht** von der Pi-Kamera (Metadaten der Dateien);
der Pi hat sie nur ausgewertet. Mikrofon: Laptop-/Handymikrofon, nicht das spätere Mikrofon-Array – Tests mit Distanz und Lärm sind deshalb erst mit dem
endgültigen Mikrofon aussagekräftig.

| Datei | Inhalt | Länge |
|---|---|---|
| `Wortbefehl-Test.m4a` (27.11.) | Einzelwörter HIER/BRAV/SITZ/SUCH und KUNSTSTÜCK, danach Wortketten (sollen verworfen werden) | 151 s |
| `Gestenerkennung-Test.mp4` (27.11.) | Gesten AUF, PLATZ, SITZ, je einzeln gezeigt (1920×1080, 30 fps) | 74 s |
| `Objekterkennung-Test.mp4` | 20.11.2026, Android-Handy: Kamera von Hand über einen Raum mit Knochen geführt (Hochformat, um 90° gedreht) | 28 s |

Ausgewertet wurde zweimal: **27.11.** mit dem damaligen Stand und **02.12.** mit dem Stand nach den Anpassungen vom 27.11.
(Gesten: Zeigefinger bei PLATZ; Sprache: Nachprüfung unsicherer Einzelwörter und Pause vor dem Befehl).

## Ergebnisse

### Sprache (Vosk)

| | 27.11. | 02.12. |
|---|---|---|
| Einzelwörter angenommen | 20 von 22 | **22 von 22** |
| davon SUCH | 4 von 6 (zweimal Konfidenz 0.60 / 0.69 < 0.85) | 6 von 6 (über die Nachprüfung) |
| Wortketten / Gerede (8 Äusserungen) | alle verworfen | alle verworfen |
| Echtzeitfaktor (Rechenzeit / Tondauer) | 0.093 | 0.123 |

Die Einzelwörter waren deutlich und mit Pause gesprochen. **Offen:** andere Personen, Distanz 0.5–2 m (Anf. 5.3), Störgeräusch bis 60 dB(A) (Anf. 13.3),
Fehlauslösungen ohne Sprecher über längere Zeit. Der Echtzeitfaktor liegt klar unter 1: Die Sprache allein belastet den Pi 4 kaum.

### Gesten (MediaPipe + Regeln, Brain-Filter 5 von 8 Bildern, Schwelle 0.6)

Ausgewertet mit 10 Bildern/s, Bild auf 640 px Breite verkleinert. Pro Auftritt der Hand wurde geprüft, ob der echte Brain-Filter (`brain.vote_gesture`) einen Befehl auslöst.

| Geste | Auftritte | Brain löst aus, 27.11. | Brain löst aus, 02.12. |
|---|---|---|---|
| AUF | 8 | 8 | 8 |
| PLATZ | 5 (*) | 2 | **3** |
| SITZ | 10 | 10 | 10 |
| falscher Befehl | – | 0 | 0 |

(*) Annahme aus der Bildfolge (Finger zeigt nach unten): Auftritte bei 24.7 s und 27.5 s. Dort erkennt MediaPipe die Hand, die Regel aber nur in 6 bzw. 1 von 13–14 Bildern PLATZ → kein Befehl.
**Soll-Ablauf vom Testvideo im Team bestätigen.**

Grund für die schwache PLATZ-Erkennung: Mit dem Handrücken zur Kamera und dem Finger nach unten schätzt MediaPipe die Tiefe schlecht; der Zeigefinger wirkt verkürzt
(Verhältnis 1.00–1.15 statt ca. 1.30 bei AUF). Seit 27.11. gilt er auch als gestreckt, wenn er deutlich weiter absteht als die gekrümmten Finger (`IDX_GAP` in `vision/gesture.py`).
SITZ wird sicher erkannt, aber nur mit Konfidenz 0.67–0.78 (knapp über der Brain-Schwelle 0.6).

**Rechenzeit Handerkennung auf dem Pi 4: ca. 130–150 ms pro Bild → ca. 7 Bilder/s.** Das liegt **unter** dem Kriterium 10–15 Bilder/s aus [RASPBERRY_PI.md](RASPBERRY_PI.md),
und dabei läuft die Knochenerkennung noch nicht gleichzeitig. Folge für die Wahl Pi 4 / Pi 5: siehe Abschnitt «Folgerungen».

### Knochen (Farbsegmentierung)

| | Wert |
|---|---|
| Bilder mit Knochen-Detektion | 169 von 277 (Konfidenz 0.81–0.99) |
| Bilder mit mehr als einem Kandidaten | 74 von 169 |
| Rechenzeit | ca. 31 ms pro Bild (640 px) |

Nur **qualitativ** auswertbar: Die Aufnahme ist von Hand geführt und gedreht, die Distanzschätzung setzt aber die Kamera des Roboters voraus
(Höhe 0.29 m, Neigung 8°) – die ausgegebenen Distanzen (0.55–2.4 m) sind deshalb **nicht aussagekräftig**. Der Kontaktbogen zeigt richtige Detektionen,
aber auch Fehldetektionen (helle Flächen am Fenster, Gegenstände am Bildrand) und Bilder, in denen der Knochen sichtbar ist, aber nicht erkannt wird.
Die Farbe des echten Knochens ist noch nicht kalibriert (Standardwerte passen zum 3D-Modell).

## Nachprüfung Simulator auf `main` (17.12.2026)

Nach der Übernahme von `pi-erkennung` in `main` (PR #1) auf dem Laptop (Windows 11) geprüft: 45 von 45 Tests, 8 von 8 Szenarien.
Drei Störfälle einzeln angeschaut (Prüfbericht K9, Protokoll K9-2):

| Szenario | Ergebnis |
|---|---|
| 05 Lärm 60 dB(A), Schiedsrichter in 1 m | BRAV nach 2, SUCH nach 3 Versuchen erkannt, keine falsche Reaktion; Lauf 53 s |
| 06 Dunkel (60 lx), heller Boden | Kontakt nach 14.2 s, Fund 0.05 s danach gemeldet; Rückkehr 4 cm / 3° neben dem Start |
| 07 Verbindungsausfall 1.5 s | Rechner erkennt den Ausfall nach 0.7 s → NOT_AUS, Watchdog stoppt die Motoren; danach BEREIT, Suche wird nicht fortgesetzt |

Keine neuen Messungen mit echter Hardware.

## Folgerungen

* **Sprache:** Machbar auf dem Pi 4 (Echtzeitfaktor ≈ 0.1); für Anf. 5.3/13.3 fehlen Messungen mit Distanz, Lärm und weiteren Personen.
* **Gesten:** Live mit der Pi-Kamera fehlerfrei (Beobachtung Team); in der Aufnahme AUF und SITZ zuverlässig, PLATZ verbessert, aber noch nicht sicher. Die Rechenzeit ist auf dem Pi 4 der Engpass (ca. 7 Bilder/s, Kriterium 10–15).
  Möglichkeiten: Pi 5 (laut Hersteller 2–3× schneller), kleineres Eingangsbild, Hand nur in jedem 2. Bild suchen. → Beitrag zum offenen Punkt «Pi 4 vs. Pi 5».
* **Knochen:** Rechenzeit unkritisch (31 ms, live ausreichend). Live und in der Aufnahme Fehlerkennungen anderer Gegenstände und Ausfälle bei ungünstigen Winkeln
  → für den Roboter optimieren (z. B. Farbbereich mit dem echten Knochen kalibrieren, Form-/Kontrastfilter verschärfen, mehrere Bilder bestätigen, langfristig
  trainierter Objektdetektor aus MS2). Für eine aussagekräftige Messung (Testkonzept K3) die Kamera in Roboterhöhe fest montieren, den echten Knochen
  kalibrieren und Distanzen 0.5–5 m mit bekannter Lage aufnehmen.

## Nächste Messungen (Vorschlag)

| Test | Aufnahme | Auswertung |
|---|---|---|
| Sprache mit Distanz und Lärm | je Bedingung 20 Einzelwörter, Dateiname mit Bedingung (z. B. `sitz_1m_50db.m4a`), Lärm mit Handy-App messen | `python tools/eval_media.py audio <datei>` |
| Sprache Fehlauslösung | 5 min Gespräch/Lärm ohne Befehle | angenommene Befehle pro Minute |
| Gesten weitere Personen | 2–3 Personen, je Geste 5×, 0.5 / 1 / 2 m | `python tools/eval_media.py video <datei> --want gesture` |
| Knochen in Roboterhöhe | Pi-Kamera 0.29 m über Boden, Knochen bei 0.5–5 m | `python tools/eval_media.py video <datei> --want bone` |
| Gleichzeitige Last | `./pi-live.sh` mit Kamera + Mikrofon, Anzeige «Server-Rechenzeit» | Bilder/s, Temperatur |
