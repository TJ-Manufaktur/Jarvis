"""Updates aus den GitHub-Releases: pruefen, Installer laden (mit SHA-256-Pruefung) und still ausfuehren.

Zwei Wege:
- Mit Zugangscode (%LOCALAPPDATA%\\Jarvis\\zugangscode.txt): privates Projekt Jarvis-Updates ueber die GitHub-API.
  Der Code ist ein Lese-Schluessel nur fuer dieses Projekt; das Setup speichert ihn bei der Erstinstallation.
- Ohne Code: oeffentliches Projekt (bisheriger Weg).
Der Code geht nie an die KI, ins Gedaechtnis oder in die Einstellungen."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

REPO = "TJ-Manufaktur/Jarvis"
UPDATE_REPO = os.environ.get("JARVIS_UPDATE_REPO") or "TJ-Manufaktur/Jarvis-Updates"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
SETUP_ASSET = "Jarvis-Setup.exe"


def _v(s):
    """'1.16.0' -> (1, 16, 0, 1, 0); '1.17.0-beta.2' -> (1, 17, 0, 0, 2). Eine Beta ist aelter als die fertige Version."""
    s = (s or "").strip().lstrip("vV")
    haupt, _, zusatz = s.partition("-")
    teile = []
    for teil in haupt.split(".")[:3]:
        zahl = "".join(ch for ch in teil if ch.isdigit())
        teile.append(int(zahl) if zahl else 0)
    teile += [0] * (3 - len(teile))
    if zusatz:
        nummer = "".join(ch for ch in zusatz if ch.isdigit())
        return tuple(teile + [0, int(nummer) if nummer else 0])
    return tuple(teile + [1, 0])


def ist_beta(version):
    return "-" in (version or "")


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


class ZugangFehler(RuntimeError):
    """Zugangscode fehlt, ist ungueltig oder gesperrt."""


class KeineVersion(RuntimeError):
    pass


# ---------------------------------------------------------------- Zugangscode

def code_pfad():
    basis = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(basis, "Jarvis", "zugangscode.txt")


def code_lesen():
    try:
        with open(code_pfad(), encoding="utf-8-sig") as f:
            return f.read().strip()
    except OSError:
        return ""


def code_speichern(code):
    os.makedirs(os.path.dirname(code_pfad()), exist_ok=True)
    with open(code_pfad(), "w", encoding="ascii") as f:
        f.write(code.strip())


def code_loeschen():
    try:
        os.unlink(code_pfad())
    except OSError:
        pass


def code_anzeigen(code):
    """Gekuerzt fuer die Oberflaeche, z. B. github_pat_...a1b2"""
    code = (code or "").strip()
    return f"{code[:11]}...{code[-4:]}" if len(code) > 16 else ("gesetzt" if code else "")


def _api(url, code, accept="application/vnd.github+json", stream=False, timeout=20):
    import requests

    return requests.get(url, headers={"Authorization": f"Bearer {code}", "Accept": accept, "User-Agent": "Jarvis",
                                      "X-GitHub-Api-Version": "2022-11-28"}, stream=stream, timeout=timeout)


def code_pruefen(code, repo=None):
    """(ok, text). Prueft, ob der Code das Update-Projekt lesen darf."""
    code = (code or "").strip()
    if not code:
        return False, "Kein Code eingegeben."
    try:
        r = _api(f"https://api.github.com/repos/{repo or UPDATE_REPO}", code)
    except Exception as e:
        return False, f"Keine Verbindung zu GitHub: {e}"
    if r.status_code in (401, 403, 404):
        return False, "Der Zugangscode ist ungueltig oder wurde gesperrt."
    if r.status_code != 200:
        return False, f"GitHub meldet den Fehler {r.status_code}."
    return True, "Zugangscode gueltig - Updates kommen ab jetzt aus dem privaten Projekt."


def _check_privat(aktuelle_version, code, repo=None):
    repo = repo or UPDATE_REPO
    r = _api(f"https://api.github.com/repos/{repo}/releases/latest", code)
    if r.status_code in (401, 403):
        raise ZugangFehler("Dein Zugangscode fuer Updates ist ungueltig oder wurde gesperrt.")
    if r.status_code == 404:
        ok, _ = code_pruefen(code, repo)
        if not ok:
            raise ZugangFehler("Dein Zugangscode fuer Updates ist ungueltig oder wurde gesperrt.")
        raise KeineVersion("Im Update-Projekt ist noch keine Version.")
    if r.status_code != 200:
        raise RuntimeError(f"GitHub meldet den Fehler {r.status_code}.")
    daten = r.json()
    neueste = daten.get("tag_name", "")
    dateien = {a["name"]: a["url"] for a in daten.get("assets", [])}
    return {
        "available": _v(neueste) > _v(aktuelle_version) and SETUP_ASSET in dateien,
        "current": aktuelle_version,
        "latest": neueste.lstrip("vV"),
        "notes": daten.get("body") or "",
        "setup_url": dateien.get(SETUP_ASSET),
        "sha_url": dateien.get(SETUP_ASSET + ".sha256"),
        "page": daten.get("html_url"),
        "privat": True,
    }


def check(aktuelle_version):
    """Gibt {'available', 'current', 'latest', 'notes', 'setup_url', 'sha_url'} zurueck."""
    code = code_lesen()
    if code:
        try:
            return _check_privat(aktuelle_version, code)
        except KeineVersion:
            pass                          # Uebergangszeit: noch nichts im privaten Projekt -> oeffentlicher Weg
    try:
        daten = json.loads(_get(API_LATEST, aktuelle_version))
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):          # Anfrage-Limit der API erreicht -> Ausweichweg
            try:
                return _check_ohne_api(aktuelle_version)
            except urllib.error.HTTPError as e2:
                if e2.code == 404:
                    raise ZugangFehler("Updates gibt es nur noch mit Zugangscode. Bitte in den Einstellungen eintragen.")
                raise
        if e.code == 404:
            raise ZugangFehler("Updates gibt es nur noch mit Zugangscode. Bitte in den Einstellungen eintragen.")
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


def _download_privat(info, ziel, progress=None):
    """Download ueber die GitHub-API. requests schickt den Code bei der Weiterleitung zum Datei-Server nicht mit."""
    code = code_lesen()
    h = hashlib.sha256()
    with _api(info["setup_url"], code, accept="application/octet-stream", stream=True, timeout=60) as r:
        if r.status_code in (401, 403, 404):
            raise ZugangFehler("Dein Zugangscode fuer Updates ist ungueltig oder wurde gesperrt.")
        r.raise_for_status()
        gesamt = int(r.headers.get("Content-Length") or 0)
        fertig = 0
        with open(ziel, "wb") as f:
            for stueck in r.iter_content(1 << 16):
                f.write(stueck)
                h.update(stueck)
                fertig += len(stueck)
                if progress and gesamt:
                    progress(f"Update wird geladen ... {fertig * 100 // gesamt} %")
    if info.get("sha_url"):
        r = _api(info["sha_url"], code, accept="application/octet-stream")
        r.raise_for_status()
        if r.text.split()[0].strip().lower() != h.hexdigest():
            os.unlink(ziel)
            raise RuntimeError("Pruefsumme des Updates stimmt nicht - Update abgebrochen.")
    return ziel


def download_setup(info, progress=None):
    ziel = os.path.join(tempfile.gettempdir(), f"Jarvis-Setup-{info['latest']}.exe")
    if info.get("privat"):
        return _download_privat(info, ziel, progress)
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


# ---------------------------------------------------------------- Zurueck zu einer frueheren Version

APP_ZIP = "Jarvis-app.zip"


def versionen(aktuelle_version, anzahl=8):
    """Fruehere Versionen (neueste zuerst), die sich wieder einspielen lassen:
    [{'version', 'zip_url', 'sha_url', 'privat', 'datum'}]. Nur Versionen mit Programm-ZIP und Pruefsumme."""
    code = code_lesen()
    if code:
        r = _api(f"https://api.github.com/repos/{UPDATE_REPO}/releases?per_page=30", code)
        if r.status_code in (401, 403):
            raise ZugangFehler("Dein Zugangscode fuer Updates ist ungueltig oder wurde gesperrt.")
        r.raise_for_status()
        daten, schluessel, privat = r.json(), "url", True
    else:
        daten = json.loads(_get(f"https://api.github.com/repos/{REPO}/releases?per_page=30", aktuelle_version))
        schluessel, privat = "browser_download_url", False
    liste = []
    for rel in daten:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        dateien = {a["name"]: a[schluessel] for a in rel.get("assets", [])}
        version = (rel.get("tag_name") or "").lstrip("vV")
        if APP_ZIP in dateien and APP_ZIP + ".sha256" in dateien and _v(version) < _v(aktuelle_version):
            liste.append({"version": version, "zip_url": dateien[APP_ZIP], "sha_url": dateien[APP_ZIP + ".sha256"],
                          "privat": privat, "datum": (rel.get("published_at") or "")[:10]})
    liste.sort(key=lambda x: _v(x["version"]), reverse=True)
    return liste[:anzahl]


def _laden(url, privat, ziel=None, progress=None):
    h = hashlib.sha256()
    if privat:
        antwort = _api(url, code_lesen(), accept="application/octet-stream", stream=True, timeout=60)
        if antwort.status_code in (401, 403, 404):
            raise ZugangFehler("Dein Zugangscode fuer Updates ist ungueltig oder wurde gesperrt.")
        antwort.raise_for_status()
        stuecke, gesamt = antwort.iter_content(1 << 16), int(antwort.headers.get("Content-Length") or 0)
    else:
        antwort = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Jarvis"}), timeout=60)
        gesamt = int(antwort.headers.get("Content-Length") or 0)
        stuecke = iter(lambda: antwort.read(1 << 16), b"")
    daten = bytearray() if ziel is None else None
    fertig = 0
    with (open(ziel, "wb") if ziel else open(os.devnull, "wb")) as f:
        for stueck in stuecke:
            if ziel:
                f.write(stueck)
            else:
                daten.extend(stueck)
            h.update(stueck)
            fertig += len(stueck)
            if progress and gesamt:
                progress(f"Version wird geladen ... {fertig * 100 // gesamt} %")
    return h.hexdigest(), (bytes(daten) if daten is not None else None)


def zurueck_laden(eintrag, progress=None):
    """Laedt das Programm-ZIP der frueheren Version und prueft die SHA-256-Pruefsumme. Gibt den Pfad zurueck."""
    ziel = os.path.join(tempfile.gettempdir(), f"Jarvis-app-{eintrag['version']}.zip")
    _, sha_text = _laden(eintrag["sha_url"], eintrag["privat"])
    erwartet = sha_text.decode("ascii", errors="replace").split()[0].strip().lower()
    ist, _ = _laden(eintrag["zip_url"], eintrag["privat"], ziel, progress)
    if ist != erwartet:
        os.unlink(ziel)
        raise RuntimeError("Pruefsumme der frueheren Version stimmt nicht - abgebrochen.")
    return ziel


ZURUECK_SKRIPT = r"""
$ErrorActionPreference = 'Continue'
$alt = [int]$env:JARVIS_PID
for ($i = 0; $i -lt 60 -and (Get-Process -Id $alt -ErrorAction SilentlyContinue); $i++) { Start-Sleep -Milliseconds 500 }
Stop-Process -Id $alt -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 800
$ziel = $env:JARVIS_ORDNER
Remove-Item -LiteralPath (Join-Path $ziel '_internal') -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath (Join-Path $ziel 'Jarvis.exe') -Force -ErrorAction SilentlyContinue
& "$env:SystemRoot\System32\tar.exe" -xf $env:JARVIS_ZIP -C $ziel
if (-not (Test-Path -LiteralPath (Join-Path $ziel 'Jarvis.exe'))) {
  Expand-Archive -LiteralPath $env:JARVIS_ZIP -DestinationPath $ziel -Force
}
Remove-Item -LiteralPath $env:JARVIS_ZIP -Force -ErrorAction SilentlyContinue
Start-Process -FilePath (Join-Path $ziel 'Jarvis.exe')
"""


def zurueck_installieren(zip_pfad):
    """Spielt das ZIP ein, sobald Jarvis beendet ist, und startet Jarvis neu (ohne Installer: der laedt immer die
    neueste Version). Einstellungen, Gedaechtnis und Skills bleiben unberuehrt."""
    ordner = os.path.dirname(sys.executable)
    umgebung = dict(os.environ, JARVIS_PID=str(os.getpid()), JARVIS_ORDNER=ordner, JARVIS_ZIP=zip_pfad)
    flags = 0x00000008 | 0x00000200 | 0x08000000      # DETACHED_PROCESS | NEW_PROCESS_GROUP | NO_WINDOW
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ZURUECK_SKRIPT],
                     env=umgebung, creationflags=flags if sys.platform.startswith("win") else 0, close_fds=True)


# ---------------------------------------------------------------- Beta-Kanal

def check_beta(aktuelle_version):
    """Wie check(), aber auch Vorabversionen (GitHub 'Pre-release', Version mit '-beta.N').
    Ist die neueste Version eine Beta, wird sie direkt als Programm-ZIP eingespielt (der Installer laedt immer die
    neueste fertige Version); ist es eine fertige Version, laeuft das Update wie gewohnt ueber den Installer."""
    code = code_lesen()
    if code:
        r = _api(f"https://api.github.com/repos/{UPDATE_REPO}/releases?per_page=30", code)
        if r.status_code in (401, 403):
            raise ZugangFehler("Dein Zugangscode fuer Updates ist ungueltig oder wurde gesperrt.")
        r.raise_for_status()
        daten, schluessel, privat = r.json(), "url", True
    else:
        daten = json.loads(_get(f"https://api.github.com/repos/{REPO}/releases?per_page=30", aktuelle_version))
        schluessel, privat = "browser_download_url", False
    kandidaten = []
    for rel in daten:
        if rel.get("draft"):
            continue
        dateien = {a["name"]: a[schluessel] for a in rel.get("assets", [])}
        if APP_ZIP in dateien and APP_ZIP + ".sha256" in dateien:
            kandidaten.append((rel, dateien))
    if not kandidaten:
        return check(aktuelle_version)
    rel, dateien = max(kandidaten, key=lambda k: _v(k[0].get("tag_name")))
    neueste = (rel.get("tag_name") or "").lstrip("vV")
    beta = bool(rel.get("prerelease")) or ist_beta(neueste)
    info = {"available": _v(neueste) > _v(aktuelle_version), "current": aktuelle_version, "latest": neueste,
            "notes": rel.get("body") or "", "page": rel.get("html_url"), "privat": privat, "beta": beta,
            "setup_url": dateien.get(SETUP_ASSET), "sha_url": dateien.get(SETUP_ASSET + ".sha256"),
            "zip": {"version": neueste, "zip_url": dateien[APP_ZIP], "sha_url": dateien[APP_ZIP + ".sha256"],
                    "privat": privat}}
    if not beta and not info["setup_url"]:
        info["beta"] = True        # ohne Installer: direkt einspielen
    return info
