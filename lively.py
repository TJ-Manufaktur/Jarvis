"""Lively Wallpaper als kostenlose Alternative zu Wallpaper Engine.

Lively ist ein eigenes, quelloffenes Programm (GPL-3). Jarvis baut es nicht ein, sondern ruft es nur auf:
- Installation pro Benutzer ohne Adminrechte ueber die Microsoft-Store-Version (winget, Quelle msstore)
- Das Jarvis-HUD wird als Wallpaper-Paket in Livelys Bibliothek gelegt (Lively nimmt nur Ordner von dort an)
- Steuerung ueber Livelycu.exe, das offizielle Kommandozeilen-Werkzeug von Lively. Es wird bei Bedarf aus
  Livelys GitHub-Release geladen und per SHA-256 geprueft.
"""

import io
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

PAKET = "12030rocksdanister.LivelyWallpaper_97hta09mmv6hy"     # Microsoft-Store-Version
STORE_ID = "9NTM2QC6QWS7"
LCU_URL = "https://github.com/rocksdanister/lively/releases/download/v2.2.1.0/lively_command_utility.zip"
LCU_SHA256 = "877d60382592cd00db01d13d6406844455fb2670627d10a16eef4b9c2e57f49f"
HUD_ORDNER = "jarvis_hud"
KEIN_FENSTER = 0x08000000 if sys.platform == "win32" else 0

LIVELY_INFO = {
    "AppVersion": "2.2.1.0",
    "Title": "Jarvis HUD",
    "Thumbnail": None,
    "Preview": None,
    "Desc": "Live-HUD des persoenlichen Assistenten Jarvis: Zustand, Uhrzeit, Systemwerte und letztes Gespraech.",
    "Author": "Jarvis",
    "License": None,
    "Contact": None,
    "Type": 1,                       # web
    "FileName": "index.html",
    "Arguments": None,
    "IsAbsolutePath": False,
}

LIVELY_EIGENSCHAFTEN = {
    "hudfarbe": {"type": "color", "value": "#40D1FF", "text": "HUD-Farbe"},
    "hudgroesse": {"type": "slider", "value": 100, "min": 50, "max": 160, "step": 1, "text": "Groesse (%)"},
    "hudposition": {"type": "dropdown", "value": 0, "text": "Position", "items": ["Mitte", "Links", "Rechts"]},
}


class LivelyFehler(Exception):
    pass


def _lokal():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")


# ---------------------------------------------------------------- Ist Lively da?

def store_ordner():
    return _lokal() / "Packages" / PAKET


def installer_exe():
    """Lively.exe der Installer-Version (falls jemand die schon hat)."""
    for basis in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), str(_lokal() / "Programs")):
        if basis:
            exe = Path(basis) / "Lively Wallpaper" / "Lively.exe"
            if exe.exists():
                return exe
    return None


def installiert():
    return store_ordner().exists() or installer_exe() is not None


def laeuft():
    try:
        import psutil

        return any((p.info.get("name") or "").lower() == "lively.exe" for p in psutil.process_iter(["name"]))
    except Exception:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Lively.exe"], capture_output=True, text=True,
                           creationflags=KEIN_FENSTER)
        return "lively.exe" in r.stdout.lower()


def starten(warten_s=25):
    if laeuft():
        return True
    exe = installer_exe()
    if exe:
        subprocess.Popen([str(exe)], creationflags=KEIN_FENSTER)
    elif store_ordner().exists():
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{PAKET}!App"])
    else:
        raise LivelyFehler("Lively ist nicht installiert.")
    ende = time.time() + warten_s
    while time.time() < ende:
        if laeuft():
            break
        time.sleep(1)
    else:
        raise LivelyFehler("Lively startet nicht. Bitte einmal von Hand oeffnen.")
    return befehlskanal_bereit(warten_s)


def befehlskanal_bereit(warten_s=30):
    """Wartet, bis Livelys Befehls-Schnittstelle (benannte Pipe Grpc_LIVELY:...) da ist."""
    ende = time.time() + warten_s
    while time.time() < ende:
        try:
            if any(n.startswith("Grpc_LIVELY:DESKTOPWALLPAPERSYSTEM") for n in os.listdir("\\\\.\\pipe\\")):
                time.sleep(1.5)       # Pipe ist da, Dienst kurz fertig starten lassen
                return True
        except OSError:
            pass
        time.sleep(0.5)
    raise LivelyFehler("Lively laeuft, reagiert aber nicht auf Befehle. Bitte Lively einmal beenden und neu starten.")


def installieren(status=None):
    """Store-Version pro Benutzer installieren (ohne Adminrechte). Gibt True zurueck, wenn es geklappt hat."""
    if status:
        status("Lively wird aus dem Microsoft Store installiert ...")
    if shutil.which("winget"):
        r = subprocess.run(["winget", "install", "--id", STORE_ID, "--source", "msstore", "--accept-package-agreements",
                            "--accept-source-agreements", "--silent"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=900, creationflags=KEIN_FENSTER)
        if installiert():
            return True
        if r.returncode not in (0,):
            pass
    # Ausweichweg: Store-Seite oeffnen, der Nutzer klickt auf "Herunterladen"
    os.startfile(f"ms-windows-store://pdp/?ProductId={STORE_ID}")
    return False


# ---------------------------------------------------------------- Pfade

def _daten_physisch():
    """Livelys Datenordner auf der Platte (die Store-Version wird von Windows umgeleitet)."""
    if store_ordner().exists() and not installer_exe():
        return store_ordner() / "LocalCache" / "Local" / "Lively Wallpaper"
    return _lokal() / "Lively Wallpaper"


def bibliothek_logisch():
    """WallpaperDir so, wie Lively selbst ihn sieht (Einstellung in Settings.json, sonst Standard)."""
    standard = _lokal() / "Lively Wallpaper" / "Library"
    try:
        einstellungen = json.loads((_daten_physisch() / "Settings.json").read_text(encoding="utf-8-sig"))
        wert = einstellungen.get("WallpaperDir")
        return Path(wert) if wert else standard
    except (OSError, ValueError):
        return standard


def logisch_zu_physisch(pfad):
    """Store-Version: %LOCALAPPDATA%\\Lively Wallpaper\\... liegt in Wahrheit im Paketordner."""
    pfad = Path(pfad)
    basis = _lokal() / "Lively Wallpaper"
    physisch = _daten_physisch()
    try:
        rest = pfad.relative_to(basis)
    except ValueError:
        return pfad
    return physisch / rest


def hud_paket_schreiben(quelle):
    """Legt das HUD als Wallpaper-Paket in Livelys Bibliothek. Gibt den Pfad aus Livelys Sicht zurueck."""
    ziel_logisch = bibliothek_logisch() / "wallpapers" / HUD_ORDNER
    ziel = logisch_zu_physisch(ziel_logisch)
    ziel.mkdir(parents=True, exist_ok=True)
    quelle = Path(quelle)
    for datei in quelle.iterdir():
        if datei.is_file() and datei.suffix.lower() in (".html", ".js", ".css", ".png", ".jpg", ".svg", ".woff2"):
            shutil.copy2(datei, ziel / datei.name)
    (ziel / "LivelyInfo.json").write_text(json.dumps(LIVELY_INFO, ensure_ascii=False, indent=2), encoding="utf-8")
    eigenschaften = ziel / "LivelyProperties.json"
    if not eigenschaften.exists():          # Anpassungen des Nutzers in Lively nicht ueberschreiben
        eigenschaften.write_text(json.dumps(LIVELY_EIGENSCHAFTEN, ensure_ascii=False, indent=2), encoding="utf-8")
    return ziel_logisch


# ---------------------------------------------------------------- Livelycu

def livelycu_pfad(daten_ordner):
    return Path(daten_ordner) / "lively" / "Livelycu.exe"


def livelycu_holen(daten_ordner, status=None):
    exe = livelycu_pfad(daten_ordner)
    if exe.exists():
        return exe
    import hashlib

    import requests

    if status:
        status("Lade das Lively-Steuerprogramm (ca. 10 MB) ...")
    r = requests.get(LCU_URL, timeout=120, headers={"User-Agent": "Jarvis"})
    r.raise_for_status()
    if hashlib.sha256(r.content).hexdigest() != LCU_SHA256:
        raise LivelyFehler("Das Lively-Steuerprogramm hat eine falsche Pruefsumme und wurde nicht verwendet.")
    exe.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        name = next((n for n in z.namelist() if n.lower().endswith("livelycu.exe")), None)
        if not name:
            raise LivelyFehler("Livelycu.exe fehlt im Download.")
        exe.write_bytes(z.read(name))
    return exe


PROTOKOLL = []


def befehl(daten_ordner, *argumente, timeout=40):
    exe = livelycu_pfad(daten_ordner)
    r = subprocess.run([str(exe), *map(str, argumente)], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, creationflags=KEIN_FENSTER)
    ausgabe = ((r.stdout or "") + (r.stderr or "")).strip()
    PROTOKOLL.append(f"livelycu {' '.join(map(str, argumente))} -> {r.returncode}: {ausgabe[:300]}")
    if "not running" in ausgabe.lower():
        raise LivelyFehler("Lively laeuft nicht.")
    return ausgabe


# ---------------------------------------------------------------- Ablauf

def hud_aktivieren(quelle, daten_ordner, alle_monitore=True, status=None):
    """Lively starten, HUD-Paket ablegen und als Wallpaper setzen."""
    if not installiert():
        raise LivelyFehler("Lively ist nicht installiert.")
    livelycu_holen(daten_ordner, status)
    if status:
        status("Starte Lively ...")
    starten()
    ziel = hud_paket_schreiben(quelle)
    if status:
        status("Setze das Jarvis-HUD als Wallpaper ...")
    befehl(daten_ordner, "app", "--layout", "duplicate" if alle_monitore else "per")
    befehl(daten_ordner, "setwp", "--file", str(ziel))
    return ziel


def hud_aktualisieren(quelle, daten_ordner):
    """Beim Jarvis-Start: Lively starten (Fenster gleich wieder in den Infobereich) und das HUD-Paket auf den
    neuesten Stand bringen. Hat sich das HUD durch ein Jarvis-Update geaendert, wird es neu gesetzt."""
    if not installiert() or not livelycu_pfad(daten_ordner).exists():
        return False
    war_aktiv = laeuft()
    alt = logisch_zu_physisch(bibliothek_logisch() / "wallpapers" / HUD_ORDNER) / "index.html"
    vorher = alt.read_bytes() if alt.exists() else b""
    starten()
    if not war_aktiv:
        befehl(daten_ordner, "app", "--showApp", "false")
    ziel = hud_paket_schreiben(quelle)
    if (Path(quelle) / "index.html").read_bytes() != vorher:
        befehl(daten_ordner, "setwp", "--file", str(ziel))
        return True
    return False


def hud_entfernen(daten_ordner):
    if livelycu_pfad(daten_ordner).exists() and laeuft():
        befehl(daten_ordner, "closewp", "--monitor", "-1")


def hud_neu_laden(daten_ordner):
    if livelycu_pfad(daten_ordner).exists() and laeuft():
        befehl(daten_ordner, "setwp", "--file", "reload")
