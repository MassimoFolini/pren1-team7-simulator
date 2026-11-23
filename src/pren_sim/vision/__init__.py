"""Echte Erkennung auf dem Server (Raspberry Pi bzw. Laptop): Sprache (Vosk), Gesten (MediaPipe), Knochen (Bildverarbeitung).

Alles läuft lokal und offline auf dem Rechner, auf dem der Simulator-Server läuft. Der Browser liefert nur Kamera-/Mikrofondaten
(oder der Server liest seine eigene Kamera/sein eigenes Mikrofon, siehe sources.py). Die Bibliotheken sind OPTIONAL:

    pip install -e ".[vision]"            # numpy, opencv, mediapipe, vosk, sounddevice
    python -m pren_sim fetch-models       # deutsches Vosk-Modell (ca. 45 MB) nach models/

Ohne diese Pakete läuft der Simulator mit den statistischen Modellen weiter.
"""
