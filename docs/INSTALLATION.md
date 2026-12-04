# Installation

Kurzanleitung für den Laptop (Windows/macOS/Linux) und den Raspberry Pi (getestet: Pi 4; das Konzept sieht einen Pi 5 vor). Ausführliche Pi-Hinweise: [RASPBERRY_PI.md](RASPBERRY_PI.md), echte Erkennung: [ERKENNUNG.md](ERKENNUNG.md).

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

**Raspberry Pi** (zusätzlich vorher)

```bash
sudo apt update && sudo apt install -y git python3 python3-venv python3-pip libportaudio2
```

Auf dem **Pi 5** sollten danach dieselben Befehle wie oben reichen (nicht getestet, kein Pi 5 vorhanden).

Auf dem **Pi 4** (getestet mit Debian 13 «Trixie», System-Python 3.13): MediaPipe ab 1.0 braucht AES-Befehle, die dem Pi-4-Prozessor fehlen, und ältere
MediaPipe-Versionen gibt es nicht für Python 3.13. Deshalb eine zweite Umgebung mit Python 3.12 (`uv` holt das passende Python selbst):

```bash
pip install uv                                   # z. B. in .venv
uv venv --python 3.12 .venv312
uv pip install --python .venv312 mediapipe==0.10.18 "numpy<2" opencv-python-headless vosk sounddevice av
python -m pren_sim fetch-models
./pi-live.sh                                    # nimmt .venv312 automatisch
```

Falls ein Paket auf dem Pi nicht installiert: Fehlermeldung notieren; der Simulator läuft trotzdem mit den statistischen Modellen weiter.

Prüfen: `python -m pren_sim serve`, dann unter «Echte Erkennung» müssen Sprache, Gesten und Knochen «verfügbar» zeigen (oder `GET /api/vision/status`).

## 4. Auf dem Raspberry Pi betreiben

```bash
python -m pren_sim serve --host 0.0.0.0 --port 8080
```

* Am Laptop: `http://<IP-des-Pi>:8080` (IP: `hostname -I`, oder `http://<hostname>.local:8080`; unser Pi heisst `pren`).
* `--host 0.0.0.0` macht die Oberfläche im ganzen Netz sichtbar, **ohne Anmeldung** – nur im Team-/Labornetz verwenden.
* **Kamera/Mikrofon des Pi** verwenden: `./pi-live.sh` (Pi-Kamera + Mikrofon, Live-Seite `http://<IP-des-Pi>:8080/live.html`), von Hand:
  `serve --host 0.0.0.0 --camera pi --mic` (`--camera 0` = USB-Kamera, `--mic-device USB` = bestimmtes Mikrofon). Pi-Kamera am Pi 4 getestet, Mikrofon noch nicht.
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
