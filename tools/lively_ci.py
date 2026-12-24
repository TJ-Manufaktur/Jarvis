"""Nur fuer den Release-Bau auf GitHub: Lively (Installer-Version) ist installiert. Setzt das Jarvis-HUD ueber
lively.py als Wallpaper, liefert dazu einen nachgebauten Jarvis-Status und macht ein Bildschirmfoto."""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))
import lively  # noqa: E402

abrufe = []


class Status(BaseHTTPRequestHandler):
    def do_GET(self):
        abrufe.append(time.time())
        inhalt = json.dumps({"zustand": "bereit", "name": "Jarvis", "frage": "Funktioniert das HUD mit Lively?",
                             "antwort": "Ja, Sir. Das HUD laeuft jetzt kostenlos mit Lively.", "humor": 60,
                             "modell": "Test", "marken": [], "sprech_ms": None, "sprech_dauer": 0, "tempo_ms": 18,
                             "cpu": 12, "ram": 34}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.end_headers()
        self.wfile.write(inhalt)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.end_headers()

    def log_message(self, *a):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 8765), Status)
threading.Thread(target=server.serve_forever, daemon=True).start()

daten = Path(tempfile.mkdtemp())
print("Lively installiert:", lively.installiert(), "| Installer-Version:", lively.installer_exe())
try:
    ziel = lively.hud_aktivieren(WURZEL / "wallpaper", daten, alle_monitore=True, status=print)
    print("HUD-Paket:", ziel)
finally:
    print("\n".join(lively.PROTOKOLL))
ende = time.time() + 40
while time.time() < ende and not abrufe:
    time.sleep(1)
if not abrufe:
    print("Noch keine Abrufe - setze das Wallpaper ein zweites Mal")
    lively.befehl(daten, "setwp", "--file", str(ziel))
    print(lively.PROTOKOLL[-1])
    ende = time.time() + 30
    while time.time() < ende and not abrufe:
        time.sleep(1)
time.sleep(3)
print("Status-Abrufe vom Wallpaper:", len(abrufe))
layout = Path(os.environ["LOCALAPPDATA"]) / "Lively Wallpaper" / "WallpaperLayout.json"
if layout.exists():
    print("WallpaperLayout.json:", layout.read_text(encoding="utf-8")[:600])

from PIL import ImageGrab, ImageStat  # noqa: E402

bild = ImageGrab.grab(all_screens=True)
bild.save(os.environ.get("BILD", "lively_hud.png"))
stat = ImageStat.Stat(bild.convert("RGB"))
print("Bildschirmfoto:", bild.size, "Mittelwert RGB:", [round(x) for x in stat.mean])
klein = bild.convert("RGB").resize((32, 18))
print("Farben (verkleinert):", sorted(set(klein.getdata()))[:12])
if not abrufe:
    sys.exit("Das Wallpaper hat den Jarvis-Status nicht abgefragt - HUD laeuft nicht in Lively.")
print("LIVELY OK")
