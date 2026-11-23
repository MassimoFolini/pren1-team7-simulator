# Installation

Kurzanleitung für den Laptop (Windows/macOS/Linux) und den Raspberry Pi 5. Ausführliche Pi-Hinweise: [RASPBERRY_PI.md](RASPBERRY_PI.md), echte Erkennung: [ERKENNUNG.md](ERKENNUNG.md).

Voraussetzung: **Python 3.10+** und **git**. Der Simulator selbst braucht keine Zusatzpakete; nur die «echte Erkennung» (Sprache, Gesten, Knochen) braucht die Pakete unter Schritt 3.

## 1. Repo holen

Das Repo ist **privat**: auf GitHub muss man als Collaborator eingeladen sein. Beim `git clone` als Passwort einen *Personal Access Token* verwenden (GitHub → Settings → Developer settings), oder den Ordner per USB/`scp` kopieren.

```bash
git clone https://github.com/MassimoFolini/pren1-team7-simulator.git Prenn
cd Prenn
```

## 2. Starten (ohne Zusatzpakete)

| System | Befehl |
|---|---|
| Windows (PowerShell) | `.\run.ps1` |
| Linux / macOS / Raspberry Pi | `./run.sh` |

Danach im Browser `http://localhost:8080` öffnen. Ohne weitere Installation laufen die statistischen Sensormodelle; alles ist offline.

Test: `python -m unittest discover -s tests -v` (Windows: `$env:PYTHONPATH="src"` vorher setzen).

## 3. Echte Erkennung installieren (optional)

**Windows / Linux / macOS**

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[vision]"
python -m pren_sim fetch-models    # deutsches Vosk-Sprachmodell, ca. 45 MB (liegt nicht im Repo)
```

**Raspberry Pi 5** (zusätzlich vorher)

```bash
sudo apt update && sudo apt install -y git python3 python3-venv python3-pip libportaudio2
```

Danach dieselben Befehle wie oben. Falls `mediapipe` oder `opencv` auf dem Pi (ARM64) nicht installieren: Fehlermeldung notieren; der Simulator läuft trotzdem mit den statistischen Modellen weiter.

Prüfen: `python -m pren_sim serve`, dann unter «Echte Erkennung» müssen Sprache, Gesten und Knochen «verfügbar» zeigen (oder `GET /api/vision/status`).

## 4. Auf dem Raspberry Pi betreiben

```bash
python -m pren_sim serve --host 0.0.0.0 --port 8080
```

* Am Laptop: `http://<IP-des-Pi>:8080` (IP: `hostname -I`, oft auch `http://raspberrypi.local:8080`).
* `--host 0.0.0.0` macht die Oberfläche im ganzen Netz sichtbar, **ohne Anmeldung** – nur im Team-/Labornetz verwenden.
* **Kamera/Mikrofon des Pi** verwenden: `serve --host 0.0.0.0 --camera 0 --mic` (noch nicht an echter Hardware getestet).
* **Kamera/Mikrofon des Laptops** verwenden: Der Browser erlaubt sie nur auf `http://localhost`. Darum einen SSH-Tunnel nutzen:

```powershell
ssh -L 8080:localhost:8080 pi@<IP-des-Pi>
```

dann am Laptop `http://localhost:8080` öffnen. Die Erkennung läuft dabei auf dem Pi, die Geräte kommen vom Laptop.

* Autostart beim Booten: `deploy/pren-simulator.service` (siehe [RASPBERRY_PI.md](RASPBERRY_PI.md)).

## 5. Leistung auf dem Pi messen

```bash
./run.sh bench --seconds 60
```

Zusätzlich zeigt die Anzeige **Server-Rechenzeit** unter «Echte Erkennung» die Millisekunden pro Baustein. Temperatur: `vcgencmd measure_temp`. Ergebnisse in die Tabellen in [RASPBERRY_PI.md](RASPBERRY_PI.md) eintragen.

## Häufige Probleme

| Problem | Lösung |
|---|---|
| Seite bleibt leer / «getrennt» | Server läuft nicht, oder anderer Port (`--port 8090`) |
| Port 8080 belegt | `serve --port 8090` |
| Mikrofon/Webcam im Browser geht nicht | Seite muss über `http://localhost` geöffnet sein (nicht per IP) |
| «Sprachmodell fehlt» | `python -m pren_sim fetch-models` |
| Umlaute in der Windows-Konsole falsch | `py -X utf8 -m pren_sim …` (`run.ps1` macht das schon) |
