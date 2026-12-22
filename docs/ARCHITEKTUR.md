# Architektur

Der Simulator folgt der in **MS2** gewählten Variante **V2 «Verteilte Architektur»** und der Referenzarchitektur der
Blockschaltbilder (Ebene 1 Funktionen, Ebene 2 Software/Elektronik, Zustandsdiagramm).

Die vollständige Softwaredokumentation nach arc42 (Ziele, Kontext, Bausteine, Laufzeit, Entscheide, Qualität, Risiken) steht im
Schlussbericht PREN1, Anhang F. Stand 17.12.2026: Test-Hardware ist ein Raspberry Pi 4; der Mikrocontroller ist der tinyK22
(das Firmware-Modell `mcu.py` bildet ihn nach, es ist nicht der C-Code).

## Aufteilung Raspberry Pi ↔ Mikrocontroller

| Teil | Läuft (später) auf | Im Simulator | Inhalt |
|---|---|---|---|
| **Wahrnehmung** (Sprache, Gesten, Knochen) | Raspberry Pi (getestet: Pi 4) | `perception.py` (Modelle) | Schlüsselworterkennung, Handpose, Objektdetektor, Distanzsensor, Berührung |
| **Befehls-Arbitration** | Raspberry Pi (getestet: Pi 4) | `brain.py` | Konfidenzschwellen, Mehrheitsfilter für Gesten, Sperrzeit, Taster-Fallback |
| **Zustandsautomat / Verhalten** | Raspberry Pi (getestet: Pi 4) | `brain.py` | Zustände nach `Zustandsdiagramm_PREN1`, Suchstrategie, Quittierung |
| **Echtzeit-Regelung, Odometrie** | Mikrocontroller (tinyK22) | `mcu.py` (Firmware-Modell, 100 Hz) | PI-Radregler, Encoder + Gyro, Rampen |
| **Not-Aus, Watchdog** | Mikrocontroller (tinyK22) | `mcu.py` | Hardware-Not-Aus wirkt ohne Rechner; Watchdog stoppt bei stillem Rechner |
| **Haltung, Ausdruck** (SITZ/PLATZ/AUF/PINKEL, Schwanz, Ohren, Licht) | Mikrocontroller (tinyK22) | `mcu.py` + `plant.py` | `POSE …`, `SHOW …` |
| **Spielfeld/Digital Twin** | nur Simulator | `world.py`, `plant.py`, `engine.py` | wahre Pose, Knochen, Schiedsrichter, Akku |

Warum so? MS2: *«Echtzeit und Not-Aus unabhängig vom Rechner; der Mikrocontroller hält den Roboter auch bei einem Rechner-Absturz sicher an.»*
Genau das wird getestet (`tests/test_simulator.py`: Watchdog, Hardware-Not-Aus bei getrennter Verbindung; Szenarien 03 und 07).

## Datenfluss

```mermaid
flowchart LR
  REF[Schiedsrichter / Bediener] -->|Sprache, Geste, Taster| SENS
  subgraph SIM[Simulator-Prozess]
    SENS[Wahrnehmungs-Modelle\nperception.py] -->|SensorFrame 20 Hz| BRAIN[Brain = Pi-Software\nbrain.py]
    BRAIN <-->|UART-Text\nDRIVE / POSE / EVT| MCU[Firmware-Modell\nmcu.py 100 Hz]
    MCU -->|Duty L/R| PLANT[Strecke\nplant.py]
    PLANT -->|Encoder, Gyro, Kontakt| MCU
    WORLD[Spielfeld\nworld.py] <--> PLANT
    WORLD --> SENS
  end
  SIM -->|Zustand 20 Hz SSE| WEB[Browser-Oberfläche]
  WEB -->|JSON-POST| SIM
```

* **Brain kennt nur** den `SensorFrame` und die Telegramme des Mikrocontrollers – niemals die wahre Pose. Es muss mit Odometrie-Drift,
  Rauschen und Fehlerkennungen zurechtkommen (die Rückkehr ins Startfeld nutzt kein Klebeband, Anf. 3.4).
* **Zeitraster:** Physik/Firmware 100 Hz (`sim.dt = 0.01`), Wahrnehmung + Brain 20 Hz, Telemetrie MCU→Pi 20 Hz, Oberfläche 20 Hz.
* **Determinismus:** alles hängt am Seed (`--seed`), Szenarien sind damit reproduzierbar.

## Zustandsautomat (Brain)

Zustände aus dem Zustandsdiagramm (`brain.TRANSITIONS`, in der Oberfläche live dargestellt):
`INIT → BEREIT ⇄ PLATZ`, `BEREIT → HIER → BEREIT`, `BEREIT → DREHEN → SUCHEN → ANFAHREN → FUND_MELDEN → RUECKKEHR → BEREIT`,
`BEREIT → KUNSTSTUECK → BEREIT` (Zusatzbefehl PINKEL: Stand → `POSE PINKEL` → `SHOW PEE` → Stand), `NOT_AUS` aus jedem Zustand.

Bewusste Abweichungen/Präzisierungen gegenüber dem Diagramm (im Team bestätigen):

1. **Timeout (2 min)** führt nicht direkt nach BEREIT, sondern über **RUECKKEHR** (der Roboter muss auch bei Abbruch ins Startfeld und sitzen).
2. **SITZ/AUF** sind Haltungswechsel *innerhalb* von BEREIT (nur PLATZ hat einen eigenen Zustand wie im Diagramm); der Roboter fährt nur im Stand.
3. **Reset nach Not-Aus** führt nach BEREIT (im Diagramm nach PLATZ).
4. Zusätzlicher Fehlerpfad: **Verbindung zum Mikrocontroller verloren → NOT_AUS (Fehler)**, automatische Erholung bei Rückkehr der Verbindung.

## Suchstrategie

1. **DREHEN**: Ausrichten auf die Achse des Suchbereichs (= Startrichtung + 180°, aus der Odometrie – der Roboter kennt das Spielfeld nicht).
2. **SUCHEN**: Abfahren der Achse in Wegpunkten (1, 2, 3, 4, 4.65 m), dann zurück (Ping-Pong); Kamera mit 66° überdeckt das 30°-Segment.
   Erkennung gilt nach **3 Treffern in 1.2 s**. Detektionen, deren geschätzte Position **ausserhalb des Suchbereichs** liegt, werden verworfen (FAQ 6).
3. **ANFAHREN**: Peilregelung auf die Bildposition, Distanz aus Bild/Distanzsensor; unter 0.55 m (Knochen unter dem Bildfeld) blind geradeaus.
4. **Berührung**: Fühler an der Nase (MCU) **oder** kamerabasierte Erkennung (TF22: Normalfall Kamera, Fallback Taster) → sofortige Quittierung am Fundort.
5. **RUECKKEHR**: Odometrie zum Startpunkt, Ausrichten, kurz beruhigen, **SITZ**.

## Modelle und ihre Grenzen

| Modell | Datei | Annahmen (siehe [ANNAHMEN.md](ANNAHMEN.md)) |
|---|---|---|
| Antrieb 1. Ordnung, Encoder-Quantisierung, Radius-/Spur-Toleranz, Gyro-Bias | `plant.py` | Werte geschätzt |
| Haltungswechsel als lineare Rampe | `plant.py` | Dauern geschätzt (MS3: Hebel/Drehmoment auslegen) |
| Sprache: Erkennungsrate = Sigmoid(SNR), Latenz, Verwechslungen, Fehlauslösungen | `perception.py` | Platzhalter bis Messung mit Mikrofon |
| Gesten: Erkennungsrate je Bild nach Distanz/Licht, Mehrheitsfilter (Brain-Code!) | `perception.py` + `brain.vote_gesture` | Platzhalter |
| Knochen: Detektionsrate nach Distanz/Licht/Bodenähnlichkeit | `perception.py` | Platzhalter, Reichweite 6 m |
| Energie: Leistung aus Grundlast + Motoren + Servos | `plant.py` | 38.4 Wh, ca. 14 W Mittel |

## Echte Wahrnehmung im Simulator (optional)

`vision/` liefert dieselben Daten wie die statistischen Modelle, aber aus echten Ton-/Bilddaten: Sprache → `KeywordEvent`, Gesten → `(Label, Konfidenz)` pro Bild, Knochen → `Detection`.
Der Server nimmt Ton/Bilder vom Browser (oder von einer Server-Kamera/einem Server-Mikrofon, `vision/sources.py`) entgegen, wertet sie aus und speist sie über `sensors.*.inject_live(...)` in den `SensorFrame` ein.
Das Brain bleibt unverändert; solange Live-Ergebnisse eintreffen (< 0.4–0.6 s alt), ersetzen sie das jeweilige statistische Modell. Siehe [ERKENNUNG.md](ERKENNUNG.md).

## Wechsel auf die echte Hardware

* `link.SimLink` → `link.SerialLink` (UART des Pi, gleiches Textprotokoll, braucht `pyserial`); die Firmware auf dem ESP32 setzt `protocol.py` um.
* `perception.SimSensors` → eigene Klasse mit echtem Mikrofon (z. B. Vosk), Kamera (Handpose, Objektdetektor), Distanzsensor, die einen `SensorFrame` liefert (`hal.py`).
* `brain.py` bleibt unverändert; der Simulator läuft weiter als Regressionstest und zum Entwickeln ohne Roboter.
