# Hinweis für KI-Assistenten in diesem Repo

Simulator / Digital Twin des PREN1-Teams 7 (HSLU, interaktiver Hunde-Roboter), gebaut nach **Variante V2** (MS2): Raspberry Pi 5 = Wahrnehmung + Zustandsautomat, Mikrocontroller = Echtzeit/Not-Aus, verbunden per UART-Textprotokoll.
Die Projektdokumentation, die verbindliche Logging-Regel und das **einzige** Änderungslog des Teams liegen im Teams-Ordner `PREN Team 7 - TM - Projektarbeit` (Datei `CLAUDE.md`).
Trage dort jede relevante Änderung am Simulator ein (neue Einträge zuoberst); lege hier kein eigenes Log an.

## Wo was steht (zuerst lesen)

| Frage | Datei |
|---|---|
| Überblick, Befehle | `README.md` |
| Installation Laptop/Pi | `docs/INSTALLATION.md` |
| Aufbau, Zustandsautomat, Datenfluss | `docs/ARCHITEKTUR.md` |
| UART-Protokoll, Szenario-Format, HTTP-API | `docs/SCHNITTSTELLEN.md` |
| Echte Erkennung (Vosk, MediaPipe, OpenCV) | `docs/ERKENNUNG.md` |
| Annahmen, offene Fragen, Grenzen | `docs/ANNAHMEN.md` |
| Anforderung ↔ Prüfung | `docs/ANFORDERUNGEN_TRACE.md` |
| Pi-Betrieb, Rechenzeiten | `docs/RASPBERRY_PI.md` |
| Messergebnisse echte Erkennung (Pi 4) | `docs/MESSUNGEN.md` |
| Bedienung der Oberfläche | `docs/BEDIENUNG.md` |

Code: `src/pren_sim/` (`brain.py` = Pi-Software, `mcu.py` = Firmware-Modell, `plant.py`/`world.py` = Strecke/Spielfeld, `perception.py` = statistische Sensormodelle, `vision/` = echte Erkennung, `engine.py` = Zusammenschaltung, `server.py` = HTTP + SSE, `web/` = Oberfläche).

## Regeln für Änderungen

* **Kern = nur Python-Standardbibliothek** (Offline, Pi). Zusatzpakete (`numpy`, `opencv-python-headless`, `mediapipe`, `vosk`, `sounddevice`, Extra `[vision]`) sind **optional**; ohne sie muss der Simulator weiter laufen (`vision/` importiert sie erst bei Gebrauch, Tests werden übersprungen).
* Weboberfläche ohne externe Ressourcen (three.js liegt lokal in `web/three.min.js`); kein Cloud-/Online-Dienst (Anf. 4.2).
* `brain.py` darf weder `world`, `plant`, `engine`, `perception` noch `mcu` importieren (es muss unverändert am Roboter laufen; Test erzwingt das). Gemeinsame Typen stehen in `frames.py`.
* Live-/echte Erkennung greift nur über `inject_live(...)` in den `SensorFrame` ein; das Brain bleibt unverändert.
* Erkennung läuft **auf dem Server** (Pi-Last messbar); der Browser liefert nur Ton/Bilder.
* Vor dem Commit: `python -X utf8 -m unittest discover -s tests` (Windows: `$env:PYTHONPATH="src"`; 44 Tests) und `python -X utf8 -m pren_sim run --all` (8 Szenarien).
* Neue Annahmen in `docs/ANNAHMEN.md` ergänzen. Quelle der Vorgaben: Anforderungsliste V4, MS2-Kurzbericht, Aufgabenstellung, FAQ, Besprechung KW41 (alle im Teams-Ordner).
* Commits auf `main`; Repo ist öffentlich: `https://github.com/MassimoFolini/pren1-team7-simulator`.

## Stand und bekannte Lücken (ehrlich lesen)

* Geprüft: 44 Unit-Tests, 8 Szenarien, Vosk mit synthetischer Stimme, Gesten an 4 Beispielfotos, Knochen an Bildern der 3D-Kamera.
* **Auf dem Raspberry Pi 4** (Test-Hardware, Konzept = Pi 5): Pi-Kamera live (`pi-live.sh`), Testaufnahmen einer Person für Sprache, Gesten und Knochen, Rechenzeiten – siehe `docs/MESSUNGEN.md`.
* **Nicht geprüft:** echtes Mikrofon/echte Webcam im Browser, weitere Stimmen/Raumgeräusch (bisher eine Person), SITZ mit Handfläche nach oben an echten Fotos, Mikrofon am Server (`--mic`) an echter Hardware, Raspberry Pi 5 (keiner vorhanden), gleichzeitige Last aller Bausteine, Distanz/Lärm/weitere Personen, `tools/pi_inference_bench.py`, `SerialLink` an echter Hardware.
* Sensor-, Antriebs- und Akkumodelle sind **Platzhalter/Annahmen**; Erkennungsraten im Simulator sagen nichts über die echte Qualität.
* Knochendetektor = einfache Farbmethode (HSV), Farbe des echten Knochens unbekannt → kalibrieren; nicht das neuronale Netz aus MS2.
* Sprachbefehle nur als **einzelnes Wort** (Konfidenz ≥ 0.85); Vosk-Modell (ca. 45 MB) liegt nicht im Repo (`python -m pren_sim fetch-models`).
* Kunststück/Zusatzbefehl = **PINKEL** (Team-Entscheid 20.11.2026): `POSE PINKEL` nur aus dem Stand, Ablauf in `brain._st_kunst`; Haltungszeit und Kippsicherheit sind Annahmen (B4). Abweichungen vom Zustandsdiagramm (siehe `docs/ARCHITEKTUR.md`) sind im Team zu bestätigen.
