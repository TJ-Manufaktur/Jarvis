"""Test der lokalen Jarvis-Stimme ohne Grafikkarte und ohne Internet: ein nachgebauter Sprachserver."""
import io
import json
import os
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import qwen_stimme as q


def _wav(sekunden=0.3, rate=24000):
    puffer = io.BytesIO()
    with wave.open(puffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x10\x00" * int(sekunden * rate))
    return puffer.getvalue()


class NachgebauterServer:
    """Antwortet wie qwen_server.py: GET /status, POST /speak -> WAV."""

    def __init__(self, bereit=True):
        self.zustand = {"bereit": bereit, "phase": "bereit" if bereit else "laedt Modell", "geraet": "Test-GPU",
                        "fehler": "", "saetze": 0, "sekunden": 0.0}
        self.texte = []
        aussen = self

        class Anfrage(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _senden(self, code, daten, typ="application/json"):
                self.send_response(code)
                self.send_header("Content-Type", typ)
                self.send_header("Content-Length", str(len(daten)))
                self.end_headers()
                self.wfile.write(daten)

            def do_GET(self):
                self._senden(200, json.dumps(aussen.zustand).encode())

            def do_POST(self):
                text = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["text"]
                aussen.texte.append(text)
                if not aussen.zustand["bereit"]:
                    return self._senden(503, b"{}")
                aussen.zustand["saetze"] += 1
                self._senden(200, _wav(), "audio/wav")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Anfrage)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.adresse = f"http://127.0.0.1:{self.server.server_address[1]}"

    def beenden(self):
        self.server.shutdown()
        self.server.server_close()


def quelle_text():
    return q.server_quelle().read_text(encoding="utf-8")


def pruefen():
    alt = q.ADRESSE
    try:
        q.ADRESSE = "http://127.0.0.1:9"            # dort laeuft nichts
        assert q.status() is None and not q.bereit()
        assert q.ist_qwen("qwen:jarvis") and not q.ist_qwen("de-DE-FlorianMultilingualNeural") and not q.ist_qwen(None)
        s = NachgebauterServer(bereit=False)
        q.ADRESSE = s.adresse
        assert q.status()["phase"] == "laedt Modell" and not q.bereit()
        s.zustand.update(bereit=True, phase="bereit")
        assert q.bereit()
        pfad, marken = q.teil("Guten Abend, Sir.")
        try:
            assert marken == [] and os.path.getsize(pfad) > 1000
            with wave.open(pfad) as w:
                assert w.getframerate() == 24000
        finally:
            os.remove(pfad)
        assert s.texte == ["Guten Abend, Sir."]
        s.zustand.update(saetze=1, sekunden=9.0, audio_sekunden=4.0, modell="Qwen/Qwen3-TTS-12Hz-1.7B-Base")
        text = q.status_text(q.status())
        assert "1.7B" in text and "langsamer als Echtzeit" in text, text
        assert q.modell_name("0.6B").endswith("0.6B-Base") and q.modell_name("quatsch").endswith("1.7B-Base")
        s.beenden()
        # Einrichtungs-Skript: uv nur mit gepruefter Pruefsumme, PyTorch fuer NVIDIA, Grafikkarten-PyTorch festgehalten
        # PyTorch passend zur Grafikkarte
        kopf = "| NVIDIA-SMI 581.15   Driver Version: 581.15   CUDA Version: 13.2 |"
        karte = q.grafikkarte_lesen("NVIDIA GeForce RTX 3060, 8.6\n", kopf)
        assert karte == {"name": "NVIDIA GeForce RTX 3060", "cc": 8.6, "cuda": 13.2}
        assert q.pytorch_wahl(karte)[0].endswith("/cu132") and not q.pytorch_wahl(karte)[2]
        assert q.pytorch_wahl(dict(karte, cuda=12.8))[0].endswith("/cu128")
        pascal = q.grafikkarte_lesen("NVIDIA GeForce GTX 1080 Ti, 6.1", kopf)
        assert q.pytorch_wahl(pascal)[0].endswith("/cu126") and "6.1" in q.pytorch_wahl(pascal)[1]
        assert q.pytorch_wahl(dict(pascal, cuda=12.2))[2]                  # Treiber zu alt -> Hinweis
        assert q.pytorch_wahl(dict(karte, cc=12.0, cuda=12.6))[0].endswith("/cu128")   # RTX 50xx
        assert q.pytorch_wahl(None)[0].endswith("/cpu") and q.pytorch_wahl(None)[2]
        assert q.grafikkarte_lesen("", "") is None
        assert "$env:JARVIS_TORCH_INDEX" in q.EINRICHTEN_PS1 and "cu128;" not in q.EINRICHTEN_PS1
        assert "get_device_capability" in quelle_text()
        assert "Get-FileHash" in q.EINRICHTEN_PS1 and "--constraint" in q.EINRICHTEN_PS1
        assert len(q.UV_SHA256) == 64 and q.UV_URL.startswith("https://files.pythonhosted.org/")
        assert q.server_quelle().name == "qwen_server.py" and q.server_quelle().exists()
        quelle = q.server_quelle().read_text(encoding="utf-8")
        assert '("127.0.0.1", a.port)' in quelle          # Sprachserver nur auf diesem PC erreichbar
        assert '"--modell"' in quelle and "audio_sekunden" in quelle
    finally:
        q.ADRESSE = alt
    return True


if __name__ == "__main__":
    print("BESTANDEN" if pruefen() else "FEHLER")
