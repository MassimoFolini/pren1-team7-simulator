# Annahmen und offene Fragen

Der Simulator setzt die Vorgaben so um, wie sie in der Aufgabenstellung (AS), der FAQ, der Besprechung KW41, der Rückmeldung MS1,
der Anforderungsliste V4 und dem MS2-Bericht stehen. Wo dort etwas **nicht festgelegt** ist, wurde eine Annahme getroffen.
Alle Werte stehen in `src/pren_sim/config.py` und lassen sich per `--config datei.json` oder in Szenarien (`"config": {…}`) ändern.

## A. Spielfeld und Ablauf

| # | Annahme | Quelle / Grund | Auswirkung |
|---|---|---|---|
| A1 | Suchsegment: Scheitel im Mittelpunkt des Startfelds, Achse in +x, 30°, Radius 5 m | Abb. 3 der AS liegt dem Simulator nicht vor; Folie 5: «30°-Segment, ca. 5 m» | Lage von Segment/Startfeld zueinander, Rückkehrweg |
| A2 | Startfeld 20 cm breit × 50 cm lang, Roboter steht mittig, Kopf in −x (weg vom Suchfeld) | AS Folie 5; FAQ 9 | Start- und Endlage |
| A3 | Interaktionsbereich R 1.5 m um den Startpunkt; Schiedsrichter 0.5–2 m vor dem Gesicht | KW41 (Radius), FAQ 14 (0.5–2 m) – die beiden Zahlen passen nicht ganz zusammen (2 m > 1.5 m) | Standard 1.5 m, einstellbar 0.5–2 m |
| A4 | Alle Knochen liegen im Segment; sonst ist ein Fund nicht möglich (FAQ 3: keine weiteren Gegenstände) | FAQ 3 | Detektionen ausserhalb werden verworfen |
| A5 | Wettbewerbs-Punktzahl nur als **Orientierung**: Grundbefehle je 10 P., Suche 40 P. linear nach Zeit | Folie 13 nennt nur die Maxima (40/40/20) | `checks.indicative_score` |
| A6 | Schiedsrichter-Geste wird 2.5 s gehalten, Befehl 0.6 s gesprochen | nicht vorgegeben | beeinflusst Erkennungsraten |

## B. Roboter

| # | Annahme | Wert |
|---|---|---|
| B1 | Abmasse (Skizze Differentialantrieb) | 41 cm lang, 17 cm breit, Spur 17 cm, Rad Ø 8 cm |
| B2 | Antrieb | v_max 0.6 m/s, ω_max 2.5 rad/s, Zeitkonstante 0.12 s, Encoder 1440 Ticks/Rad |
| B3 | Messfehler (erzeugen Odometrie-Drift) | Radius ±1.5 %, Spur ±2 %, Gyro-Bias ±0.05 °/s |
| B4 | Haltungswechsel | SITZ 1.2 s, PLATZ 1.8 s, AUF 1.5 s – MS3: Hebel/Drehmoment auslegen |
| B5 | Kamera | Standard-Blickwinkel 66° (Entscheid Team, MS2), tote Zone unter 0.30 m |
| B6 | Energie | 38.4 Wh (Stromversorgung-Recherche), Grundlast 10 W, Motoren bis 14 W, Servos 3–9 W |
| B7 | «Sofortiger Stopp» bei Not-Aus | ≤ 0.3 s (Anf. 7.1 nennt keine Zahl) |

## C. Erkennung (Platzhalter-Modelle)

Die Sensormodelle sind **keine Messergebnisse**. Sie sind so parametriert, dass sie plausibel und *testbar* sind (Erkennung nimmt mit Distanz und Lärm ab):

* Sprache: Sprechpegel 62 dB in 1 m, −6 dB pro Distanzverdopplung, Erkennungsrate = Sigmoid((SNR − 3 dB)/3.5). Bei 60 dB(A) Lärm und 1 m werden nur ca. 40 % der Befehle erkannt – das ist **eine Modellaussage**, die mit echtem Mikrofon-Array und Rauschunterdrückung zu überprüfen ist (Risiko «Spracherkennung im Lärm»).
  Konfidenz wie bei Vosk (Messung Pi 4, 27.11.2026: richtig erkannte Einzelwörter meist 0.86–1.0): richtig erkannt 0.86 + 0.13·p (± 0.05), Verwechslungen gleichverteilt 0.40–0.95,
  Fehlauslösungen durch Lärm 0.30–0.90. Der Zustandsautomat nimmt Sprachbefehle ab **0.85** an – gleich wie die echte Erkennung (`vision.voice_min_conf`, Test erzwingt das; bis 02.12.2026: 0.60).
  Folge: angenommene Verwechslungen bei 60 dB(A) und 1 m ca. 2 % statt ca. 5 % (Anteil über 0.85 ist eine Annahme, nicht gemessen).
* Gesten: Erkennung je Bild ca. 0.97 (0.5 m) bis 0.82 (2 m), skaliert mit Licht; Mehrheitsfilter 5 von 8 Bildern (der Filter ist der echte Brain-Code).
* Knochen: Detektionswahrscheinlichkeit sinkt quadratisch mit der Distanz (Reichweite 6 m), mit Licht und knochenfarbenem Boden.
* Berührung (TF22): Fühler an der Nase (zuverlässig) **und** kamerabasierte Erkennung (0.1 s Latenz, 90 %).

**Zu tun:** Sobald Mikrofon/Kamera vorhanden sind, Raten messen und die Modellparameter (`perception.py`) daran anpassen.

**Echte Erkennung (optional, [ERKENNUNG.md](ERKENNUNG.md)):** Vosk (Sprache), MediaPipe + Regeln (Gesten) und Farbsegmentierung (Knochen) laufen auf echten Ton-/Bilddaten. Annahmen dort: Kamerahöhe 0.29 m und Neigung 8° (Distanz aus der Bildhöhe),
Knochenfarbe des 3D-Modells (der echte Knochen ist unbekannt → kalibrieren), Befehle werden als einzelnes Wort gesprochen (Konfidenz ≥ 0.85), Gestenregeln SITZ = ≥ 3 Finger gestreckt. Getestet nur mit synthetischer Stimme, 4 Beispielfotos und Bildern der 3D-Kamera.

## D. Noch nicht entschieden (im Team klären)

1. ~~Zusatzbefehl / Kunststück~~ **entschieden 20.11.2026: PINKEL** – Hund hebt ein Hinterbein und «pinkelt» (nur Geräusch und Licht, keine Flüssigkeit, Anf. 7.3), nur per Sprache.
   Annahmen im Simulator: Bein nur aus dem Stand heben (MCU lehnt `POSE PINKEL` sonst ab, Kippsicherheit), Haltungswechsel 1.5 s (`robot.t_pinkel`), Bein 3 s oben (`brain.pee_hold_s`),
   Gewicht dabei leicht nach vorne; der Roboter fährt nicht. Offen: Kippsicherheit auf 1 Hinterrad + 2 Kugelrollen und Servo-Momente rechnen (Checkliste B4).
2. **Spielfeld** (Klebeband, Material, Pylonen) ist laut Betreuer noch nicht definiert; der Roboter nutzt es deshalb **nicht** (Rückkehr nur per Odometrie).
3. **Abweichungen vom Zustandsdiagramm** (siehe [ARCHITEKTUR.md](ARCHITEKTUR.md)): Timeout über RUECKKEHR, Reset → BEREIT, Fehlerpfad Verbindungsverlust.
4. **Fahren rückwärts** ist nicht vorgesehen («Hund bewegt sich vorwärts»); beim Rückzug vom Knochen dreht der Roboter auf der Stelle (die Nase kann den Knochen dabei streifen).
5. **UART-Protokoll** (Baudrate, Prüfsumme) ist ein Vorschlag; bei Bedarf Prüfsumme ergänzen.
6. **«Alle Teams vollzählig anwesend»** (Input 7, TeamCoaching) – Organisatorisches, nicht Teil des Simulators.

## E. Bekannte Einschränkungen

* 2D-Modell: Haltung (Stand/Sitz/Platz) hat nur Zustand und Dauer; keine Dynamik der Beine, kein Kippen, keine Kollision mit dem Knochen (er wird nicht verschoben).
* Kein Audiosignal und kein Kamerabild: Wahrnehmung wird als Ereignisse/Wahrscheinlichkeiten modelliert (kein Test echter Algorithmen).
* Das Layout der Weboberfläche wurde mit Chromium (Desktop) geprüft; auf dem Pi-Bildschirm/Tablet nicht.
