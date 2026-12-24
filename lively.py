"""Lively Wallpaper als kostenlose Alternative zu Wallpaper Engine.

Lively ist ein eigenes, quelloffenes Programm (GPL-3). Jarvis baut es nicht ein, sondern ruft es nur auf:
- Installation pro Benutzer ohne Adminrechte: offizieller Installer von Livelys GitHub-Seite (gepinnte Version,
  SHA-256 geprueft), Option /CURRENTUSER. Eine vorhandene Store-Version wird ebenfalls erkannt.
- Das Jarvis-HUD wird als Wallpaper-Paket in Livelys Bibliothek gelegt (Lively nimmt nur Ordner von dort an)
- Steuerung ueber Lively selbst: Ein zweiter Start von Lively.exe mit Befehlen (z. B. "setwp --file ...") reicht
  diese an das laufende Lively weiter. Bei der Store-Version startet Jarvis die App mit Argumenten ueber die
  Windows-Schnittstelle IApplicationActivationManager. (Das separate Livelycu.exe ist in Version 2.2.1.0 defekt.)
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

PAKET = "12030rocksdanister.LivelyWallpaper_97hta09mmv6hy"     # Microsoft-Store-Version
STORE_ID = "9NTM2QC6QWS7"
AUMID = PAKET + "!App"
INSTALLER_URL = "https://github.com/rocksdanister/lively/releases/download/v2.2.1.0/lively_setup_x86_full_v2210.exe"
INSTALLER_SHA256 = "98f4e96bb8e2c416384eeaf48016eadaea9dce8263b8d212052775ebcf2d7e34"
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
        _store_app_starten("")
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
    """Offizielle, kostenlose Lively-Version von GitHub fuer den aktuellen Benutzer installieren (ohne Adminrechte).
    Gibt True zurueck, wenn Lively danach installiert ist."""
    import hashlib
    import tempfile

    import requests

    ziel = Path(tempfile.gettempdir()) / "lively_setup_v2210.exe"
    h = hashlib.sha256()
    with requests.get(INSTALLER_URL, stream=True, timeout=60, headers={"User-Agent": "Jarvis"}) as r:
        r.raise_for_status()
        gesamt = int(r.headers.get("Content-Length") or 0)
        fertig = 0
        with open(ziel, "wb") as f:
            for stueck in r.iter_content(1 << 20):
                f.write(stueck)
                h.update(stueck)
                fertig += len(stueck)
                if status and gesamt:
                    status(f"Lade Lively Wallpaper ... {fertig * 100 // gesamt} %")
    if h.hexdigest() != INSTALLER_SHA256:
        ziel.unlink(missing_ok=True)
        raise LivelyFehler("Der Lively-Download hat eine falsche Pruefsumme und wurde nicht installiert.")
    if status:
        status("Installiere Lively Wallpaper (fuer dein Benutzerkonto) ...")
    r = subprocess.run([str(ziel), "/CURRENTUSER", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                       timeout=900, creationflags=KEIN_FENSTER)
    ziel.unlink(missing_ok=True)
    if not installiert():
        raise LivelyFehler(f"Die Lively-Installation hat nicht geklappt (Code {r.returncode}).")
    return True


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


# ---------------------------------------------------------------- Befehle an Lively

PROTOKOLL = []


def _store_app_starten(argumente):
    """Startet die Store-App mit Argumenten (IApplicationActivationManager::ActivateApplication)."""
    import ctypes

    import comtypes
    import comtypes.client
    from comtypes import COMMETHOD, GUID, HRESULT

    class IApplicationActivationManager(comtypes.IUnknown):
        _iid_ = GUID("{2e941141-7f97-4756-ba1d-9decde894a3d}")
        _methods_ = [
            COMMETHOD([], HRESULT, "ActivateApplication", (["in"], ctypes.c_wchar_p, "appUserModelId"),
                      (["in"], ctypes.c_wchar_p, "arguments"), (["in"], ctypes.c_int, "options"),
                      (["out"], ctypes.POINTER(ctypes.c_ulong), "processId")),
        ]

    comtypes.CoInitialize()
    try:
        verwalter = comtypes.client.CreateObject(GUID("{45BA127D-10A8-46EA-8AB7-56EA9078943C}"),
                                                 interface=IApplicationActivationManager)
        return verwalter.ActivateApplication(AUMID, argumente, 0)
    finally:
        comtypes.CoUninitialize()


def befehl(*argumente, timeout=30):
    """Schickt einen Befehl an das laufende Lively (Lively muss laufen, siehe starten())."""
    argumente = [str(a) for a in argumente]
    exe = installer_exe()
    if exe:
        r = subprocess.run([str(exe), *argumente], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, creationflags=KEIN_FENSTER)
        PROTOKOLL.append(f"Lively.exe {' '.join(argumente)} -> {r.returncode}")
    elif store_ordner().exists():
        pid = _store_app_starten(subprocess.list2cmdline(argumente))
        PROTOKOLL.append(f"Store-App {' '.join(argumente)} -> Prozess {pid}")
    else:
        raise LivelyFehler("Lively ist nicht installiert.")
    time.sleep(1.5)            # der zweite Prozess reicht den Befehl weiter und beendet sich


def layout_pfad():
    return _daten_physisch() / "WallpaperLayout.json"


def hud_ist_gesetzt():
    """Steht das Jarvis-HUD in Livelys gespeicherter Wallpaper-Belegung?"""
    try:
        return HUD_ORDNER.lower() in layout_pfad().read_text(encoding="utf-8-sig").lower()
    except OSError:
        return False


def _setzen_und_pruefen(ziel, versuche=3):
    for _ in range(versuche):
        befehl("setwp", "--file", ziel)
        ende = time.time() + 12
        while time.time() < ende:
            if hud_ist_gesetzt():
                return True
            time.sleep(1)
    raise LivelyFehler("Lively hat das HUD nicht uebernommen. Bitte in Lively unter 'Bibliothek' auf 'Jarvis HUD' "
                       "klicken und 'Als Hintergrund festlegen' waehlen.")


# ---------------------------------------------------------------- Ablauf

def hud_aktivieren(quelle, alle_monitore=True, status=None):
    """Lively starten, HUD-Paket ablegen und als Wallpaper setzen."""
    if not installiert():
        raise LivelyFehler("Lively ist nicht installiert.")
    if status:
        status("Starte Lively ...")
    starten()
    ziel = hud_paket_schreiben(quelle)
    if status:
        status("Setze das Jarvis-HUD als Wallpaper ...")
    befehl("app", "--layout", "duplicate" if alle_monitore else "per")
    _setzen_und_pruefen(ziel)
    return ziel


def hud_aktualisieren(quelle):
    """Beim Jarvis-Start: Lively starten (Fenster gleich wieder in den Infobereich) und das HUD-Paket auf den
    neuesten Stand bringen. Hat sich das HUD durch ein Jarvis-Update geaendert, wird es neu geladen."""
    if not installiert():
        return False
    war_aktiv = laeuft()
    alt = logisch_zu_physisch(bibliothek_logisch() / "wallpapers" / HUD_ORDNER) / "index.html"
    vorher = alt.read_bytes() if alt.exists() else b""
    starten()
    if not war_aktiv:
        befehl("app", "--showApp", "false")
    ziel = hud_paket_schreiben(quelle)
    if not hud_ist_gesetzt():
        _setzen_und_pruefen(ziel)
        return True
    if (Path(quelle) / "index.html").read_bytes() != vorher:
        befehl("setwp", "--file", "reload")
        return True
    return False


def hud_entfernen():
    if installiert() and laeuft():
        befehl("closewp", "--monitor", "-1")
