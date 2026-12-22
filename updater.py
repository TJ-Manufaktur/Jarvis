"""Updates aus den GitHub-Releases: pruefen, Installer laden (mit SHA-256-Pruefung) und still ausfuehren.
Gleiches Verfahren wie beim TJ-Rechnungsprogramm."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

REPO = "TJ-Manufaktur/Jarvis"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
SETUP_ASSET = "Jarvis-Setup.exe"


def _v(s):
    s = (s or "").strip().lstrip("vV")
    teile = []
    for teil in s.split("."):
        zahl = "".join(ch for ch in teil if ch.isdigit())
        teile.append(int(zahl) if zahl else 0)
    return tuple(teile + [0] * (3 - len(teile)))


def is_installed():
    """Nur die installierte .exe kann sich selbst aktualisieren (nicht der Start aus dem Quellcode)."""
    return bool(getattr(sys, "frozen", False)) and sys.platform.startswith("win")


def _get(url, version, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": f"Jarvis/{version}",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _check_ohne_api(aktuelle_version):
    """Ausweichweg ohne GitHub-API (die erlaubt ohne Anmeldung nur 60 Anfragen pro Stunde):
    github.com/.../releases/latest leitet auf .../releases/tag/v<Version> weiter."""
    req = urllib.request.Request(f"https://github.com/{REPO}/releases/latest", headers={"User-Agent": f"Jarvis/{aktuelle_version}"})
    with urllib.request.urlopen(req, timeout=20) as r:
        ziel = r.geturl()
    if "/releases/tag/" not in ziel:
        raise RuntimeError("Kein Release auf GitHub gefunden.")
    tag = ziel.rsplit("/releases/tag/", 1)[1].split("?")[0].split("#")[0]
    basis = f"https://github.com/{REPO}/releases/download/{tag}/"
    return {
        "available": _v(tag) > _v(aktuelle_version),
        "current": aktuelle_version,
        "latest": tag.lstrip("vV"),
        "notes": "",
        "setup_url": basis + SETUP_ASSET,
        "sha_url": basis + SETUP_ASSET + ".sha256",
        "page": ziel,
    }


def check(aktuelle_version):
    """Gibt {'available', 'current', 'latest', 'notes', 'setup_url', 'sha_url'} zurueck."""
    try:
        daten = json.loads(_get(API_LATEST, aktuelle_version))
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):          # Anfrage-Limit der API erreicht -> Ausweichweg
            return _check_ohne_api(aktuelle_version)
        raise
    neueste = daten.get("tag_name", "")
    dateien = {a["name"]: a["browser_download_url"] for a in daten.get("assets", [])}
    return {
        "available": _v(neueste) > _v(aktuelle_version) and SETUP_ASSET in dateien,
        "current": aktuelle_version,
        "latest": neueste.lstrip("vV"),
        "notes": daten.get("body") or "",
        "setup_url": dateien.get(SETUP_ASSET),
        "sha_url": dateien.get(SETUP_ASSET + ".sha256"),
        "page": daten.get("html_url"),
    }


def download_setup(info, progress=None):
    ziel = os.path.join(tempfile.gettempdir(), f"Jarvis-Setup-{info['latest']}.exe")
    req = urllib.request.Request(info["setup_url"], headers={"User-Agent": "Jarvis"})
    h = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=60) as r, open(ziel, "wb") as f:
        gesamt = int(r.headers.get("Content-Length") or 0)
        fertig = 0
        while True:
            stueck = r.read(1 << 16)
            if not stueck:
                break
            f.write(stueck)
            h.update(stueck)
            fertig += len(stueck)
            if progress and gesamt:
                progress(f"Update wird geladen ... {fertig * 100 // gesamt} %")
    if info.get("sha_url"):
        erwartet = _get(info["sha_url"], info["current"]).decode().split()[0].strip().lower()
        if erwartet != h.hexdigest():
            os.unlink(ziel)
            raise RuntimeError("Pruefsumme des Updates stimmt nicht - Update abgebrochen.")
    return ziel


def run_setup(pfad):
    """Startet den Installer still. Er laedt die neue Version, ersetzt die Programmdateien und
    startet Jarvis danach neu. Einstellungen und Gedaechtnis bleiben unberuehrt."""
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([pfad, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                     creationflags=flags if sys.platform.startswith("win") else 0, close_fds=True)
