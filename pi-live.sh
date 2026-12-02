#!/usr/bin/env bash
# Live-Test der echten Erkennung auf dem Raspberry Pi: Pi-Kamera + Mikrofon am Pi, Anzeige im Browser des Laptops.
#   ./pi-live.sh                     -> Pi-Kamera + Standard-Mikrofon (falls eines angeschlossen ist)
#   ./pi-live.sh --mic-device USB    -> bestimmtes Mikrofon (Index oder Teil des Namens, Liste: ./pi-live.sh --list-mics)
#   ./pi-live.sh --camera 0          -> USB-Kamera statt Pi-Kamera
#   ./pi-live.sh --video datei.mp4   -> Videodatei statt Kamera (Schleife)
# Weitere Optionen werden an «python -m pren_sim serve» weitergegeben.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"

# Pi 4: MediaPipe >= 1.0 braucht AES-Befehle (fehlen dem Cortex-A72) -> .venv312 mit mediapipe 0.10.18 bevorzugen
PY=python3
for v in .venv312 .venv; do [ -x "$v/bin/python" ] && { PY="$v/bin/python"; break; }; done

if [ "${1:-}" = "--list-mics" ]; then
    exec "$PY" -c "import sounddevice as sd; print(sd.query_devices())"
fi

args=(serve --host 0.0.0.0 --port 8080)
case " $* " in *" --camera "*|*" --video "*) ;; *) args+=(--camera pi) ;; esac
case " $* " in *" --mic "*) ;; *) args+=(--mic) ;; esac      # Mikrofon wird gesucht, bis eines angesteckt ist

ip=$(hostname -I | awk '{print $1}')
echo "Python: $("$PY" --version) ($PY)"
echo "Im Browser am Laptop öffnen:  http://${ip}:8080/live.html   (Simulator: http://${ip}:8080)"
exec "$PY" -X utf8 -m pren_sim "${args[@]}" "$@"
