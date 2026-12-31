"""KI auf einem anderen Rechner im Heimnetz (z. B. Mac), mit automatischer Reserve auf diesem PC.

Jarvis baut selbst einen SSH-Tunnel zum Mac auf und spricht darueber dessen Ollama an. Ollama muss dort nicht fuers
Netzwerk geoeffnet werden, und alles unterwegs ist verschluesselt. Angemeldet wird mit einem eigenen Schluessel, der auf
dem Mac nur den Ollama-Port erreichen darf (keine Befehle). Antwortet der Mac nicht, uebernimmt das am besten passende
Ollama-Modell auf diesem PC. Ein Hintergrund-Thread haelt die Verbindung und merkt, wenn der Mac wieder da ist.
"""

import atexit
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import requests

LOKAL = "http://localhost:11434"
SCHLUESSEL = "mac_schluessel"           # steht in GEHEIME_DATEIEN, wird nie gesichert
PID_DATEI = "mac_tunnel.json"
STANDARD_MODELL = "huihui_ai/qwen3.6-abliterated:35b"
PRUEF_ABSTAND = 15                      # Sekunden zwischen zwei Pruefungen
OHNE_PROXY = {"http": None, "https": None}

# Beste zuerst (Werkzeuge zuverlaessig aufrufen zaehlt am meisten)
# NUR unzensierte Modelle (lokale_ki.ist_unzensiert); ein selbst eingetragenes Wunschmodell gilt trotzdem.
U = "huihui_ai/"
RANGLISTE = [U + "qwen3.6-abliterated:35b", "hf.co/AtomicChat/Qwen3.8-27B-Uncensored-GGUF:Q4_K_M", U + "qwen3.6-abliterated:27b", U + "gemma-4-abliterated:31b",
             U + "gemma-4-abliterated:26b", U + "qwen3.5-abliterated:9b", U + "gemma-4-abliterated:12b",
             U + "gemma-4-abliterated:e4b", U + "qwen3.5-abliterated:4b", U + "gemma-4-abliterated:e2b",
             U + "qwen3.5-abliterated:2b"]
RESERVE_GB = 2.5                        # Platz fuer Kontext und Windows neben dem Modell


class EntferntFehler(Exception):
    pass


# ---------------------------------------------------------------- Modellauswahl

def grafikspeicher_gb():
    """Speicher der groessten NVIDIA-Karte in GB, 0 wenn unbekannt."""
    programm = shutil.which("nvidia-smi")
    if not programm:
        return 0
    try:
        r = subprocess.run([programm, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10, creationflags=_kein_fenster())
        return max((int(z) for z in r.stdout.split() if z.strip().isdigit()), default=0) / 1024
    except (OSError, subprocess.SubprocessError):
        return 0


def empfehlung(vram_gb):
    """Welches Modell sich als Reserve auf diesem PC lohnt (zum Herunterladen)."""
    if vram_gb >= 9.5:
        return U + "qwen3.5-abliterated:9b"
    return U + ("qwen3.5-abliterated:4b" if vram_gb >= 5.5 else "qwen3.5-abliterated:2b")


def modelle(adresse, http=requests, zeitlimit=4):
    """Installierte Modelle, die wirklich dort rechnen: {name: groesse_gb}."""
    r = http.get(adresse + "/api/tags", timeout=zeitlimit, proxies=OHNE_PROXY)
    r.raise_for_status()
    ergebnis = {}
    for m in r.json().get("models", []):
        name = m.get("name") or m.get("model") or ""
        if name and "embed" not in name and "cloud" not in name and not m.get("remote_host"):
            ergebnis[name] = (m.get("size") or 0) / 1024 ** 3
    return ergebnis


def bestes(installiert, vram_gb=None, wunsch=""):
    """Bestes installiertes Modell. vram_gb=None: Platz egal (Mac). wunsch gewinnt, wenn er da ist und passt."""
    if not installiert:
        return None
    import lokale_ki

    if wunsch not in installiert and wunsch + ":latest" not in installiert:   # nur unzensierte, ausser dem eigenen Wunsch
        installiert = {n: g for n, g in installiert.items() if lokale_ki.ist_unzensiert(n)}
        if not installiert:
            return None
    if vram_gb is None:
        passend = dict(installiert)
    else:
        passend = {n: g for n, g in installiert.items() if g <= max(vram_gb - RESERVE_GB, 0)}
    if not passend:                     # nichts passt ganz (oder Karte unbekannt): Wunsch, sonst das kleinste
        if vram_gb == 0 and wunsch in installiert:
            return wunsch
        return min(installiert, key=installiert.get)
    for name in (wunsch, wunsch + ":latest"):
        if name in passend:
            return name
    for name in RANGLISTE:
        if name in passend:
            return name
    return max(passend, key=passend.get)


# ---------------------------------------------------------------- SSH

def _kein_fenster():
    return 0x08000000 if sys.platform == "win32" else 0


def adresse_pruefen(adresse):
    """'name@192.168.178.20' - streng geprueft, damit nichts als ssh-Option durchgeht."""
    adresse = (adresse or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9.-]*", adresse):
        raise EntferntFehler("Adresse bitte so eintragen: name@192.168.178.20 (Benutzername auf dem Mac, dann die IP-Adresse).")
    return adresse


def ssh_programm(name="ssh"):
    pfad = shutil.which(name)
    if not pfad and sys.platform == "win32":
        kandidat = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "OpenSSH" / f"{name}.exe"
        pfad = str(kandidat) if kandidat.exists() else None
    if not pfad:
        raise EntferntFehler("SSH fehlt. In Windows unter Einstellungen > System > Optionale Features den 'OpenSSH-Client' "
                             "installieren.")
    return pfad


def schluessel_sicherstellen(ordner):
    """Eigener Schluessel nur fuer diesen Zweck. Gibt den oeffentlichen Teil zurueck."""
    datei = Path(ordner) / SCHLUESSEL
    if not datei.exists() or not Path(f"{datei}.pub").exists():
        for alt in (datei, Path(f"{datei}.pub")):
            alt.unlink(missing_ok=True)
        r = subprocess.run([ssh_programm("ssh-keygen"), "-q", "-t", "ed25519", "-N", "", "-C", "jarvis-windows", "-f", str(datei)],
                           capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL, creationflags=_kein_fenster())
        if r.returncode != 0:
            raise EntferntFehler(f"Schluessel konnte nicht erstellt werden: {(r.stderr or r.stdout).strip()[:200]}")
    return Path(f"{datei}.pub").read_text(encoding="utf-8").strip()


def freigabe_zeile(oeffentlich):
    """Eintrag fuer authorized_keys: nur Weiterleitung zu Ollama, keine Befehle, kein Terminal."""
    return f'restrict,port-forwarding,permitopen="localhost:11434",command="/usr/bin/true" {oeffentlich}'


def kopplungs_befehl(adresse, ordner, optionen=()):
    """ssh-Aufruf, der den Schluessel einmalig auf dem Mac eintraegt (fragt sichtbar nach dem Passwort)."""
    oeffentlich = schluessel_sicherstellen(ordner)
    kern = oeffentlich.split()[1]
    if not re.fullmatch(r"[A-Za-z0-9+/=]+", kern):
        raise EntferntFehler("Der Schluessel ist beschaedigt.")
    skript = ("umask 077; mkdir -p ~/.ssh && touch ~/.ssh/authorized_keys && "
              f"(grep -qF '{kern}' ~/.ssh/authorized_keys || "
              f"printf '\\n%s\\n' '{freigabe_zeile(oeffentlich)}' >> ~/.ssh/authorized_keys)")
    return [ssh_programm(), "-o", "PubkeyAuthentication=no", "-o", "ConnectTimeout=10", *optionen,
            adresse_pruefen(adresse), skript]


def koppeln(adresse, ordner):
    """Oeffnet ein Fenster fuer Fingerabdruck und Mac-Passwort. Jarvis sieht das Passwort nie. Blockiert bis fertig."""
    befehl = kopplungs_befehl(adresse, ordner)
    flags = subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0
    try:
        code = subprocess.Popen(befehl, creationflags=flags).wait(timeout=300)
    except subprocess.TimeoutExpired:
        raise EntferntFehler("Die Kopplung hat zu lange gedauert. Bitte noch einmal versuchen.")
    if code != 0:
        raise EntferntFehler("Kopplung nicht geklappt. Stimmen Name, IP-Adresse und Passwort, und ist auf dem Mac unter "
                             "Systemeinstellungen > Allgemein > Freigaben die 'Entfernte Anmeldung' an?")


def _freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Tunnel:
    """Ein ssh-Prozess, der einen freien Port auf diesem PC zum Ollama des Macs weiterleitet."""

    def __init__(self, adresse, ordner, optionen=()):
        self.ordner = Path(ordner)
        self.port = _freier_port()
        self.prozess = subprocess.Popen(
            [ssh_programm(), "-N", "-L", f"127.0.0.1:{self.port}:localhost:11434", "-i", str(self.ordner / SCHLUESSEL),
             "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
             "-o", "ExitOnForwardFailure=yes", "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=5",
             "-o", "ServerAliveCountMax=3", *optionen, adresse_pruefen(adresse)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace",
            creationflags=_kein_fenster())
        self.meldung = ""
        threading.Thread(target=self._mitlesen, daemon=True).start()

    def merken(self):
        """Prozessnummer notieren, damit nach einem Absturz kein ssh uebrig bleibt."""
        try:
            (self.ordner / PID_DATEI).write_text(json.dumps({"pid": self.prozess.pid}), encoding="utf-8")
        except OSError:
            pass

    def _mitlesen(self):
        for zeile in self.prozess.stderr:
            self.meldung = (self.meldung + zeile)[-600:]

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    def lebt(self):
        return self.prozess.poll() is None

    def warten(self, sekunden=8):
        """Bis der Port offen ist (True) oder ssh aufgibt (False)."""
        ende = time.monotonic() + sekunden
        while time.monotonic() < ende and self.lebt():
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=0.5).close()
                return True
            except OSError:
                time.sleep(0.15)
        return False

    def beenden(self):
        if self.lebt():
            self.prozess.terminate()
            try:
                self.prozess.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.prozess.kill()


def alten_tunnel_beenden(ordner):
    """Nach einem Absturz kann ein ssh-Prozess uebrig sein. Nur beenden, wenn es sicher unserer ist."""
    datei = Path(ordner) / PID_DATEI
    try:
        import psutil

        p = psutil.Process(int(json.loads(datei.read_text(encoding="utf-8"))["pid"]))
        if str(Path(ordner) / SCHLUESSEL) in p.cmdline():
            p.terminate()
    except Exception:
        pass
    datei.unlink(missing_ok=True)


def ssh_fehler_text(meldung):
    m = (meldung or "").lower()
    if "permission denied" in m:
        return "Der Mac kennt diesen PC noch nicht. Bitte in den Einstellungen auf 'Koppeln' klicken."
    if "host key verification failed" in m or "identification has changed" in m:
        return "Der Mac ist unbekannt oder hat sich geaendert. Bitte neu koppeln und den Fingerabdruck pruefen."
    if "timed out" in m or "no route" in m or "unreachable" in m:
        return "Der Mac ist im Netzwerk nicht erreichbar (aus, im Ruhezustand oder andere IP-Adresse)."
    if "refused" in m:
        return "Auf dem Mac ist die 'Entfernte Anmeldung' aus."
    if "could not resolve" in m:
        return "Die Adresse des Macs wurde nicht gefunden."
    return "Keine Verbindung zum Mac."


# ---------------------------------------------------------------- Verbindung

class Verbindung:
    """Haelt den Tunnel offen und weiss jederzeit, ob der Mac antwortet."""

    def __init__(self, ordner, config, melden=lambda text: None, tunnel=Tunnel, http=requests, abstand=PRUEF_ABSTAND):
        self.ordner, self.config, self.melden = ordner, config, melden
        self._tunnel_klasse, self.http, self.abstand = tunnel, http, abstand
        self.tunnel = None
        self.tunnel_adresse = None
        self.erreichbar = False
        self.modell = None
        self.grund = "Noch keine Verbindung."
        self._gemeldet = None
        self._sperre = threading.RLock()
        self._wecken = threading.Event()
        self._erste = threading.Event()
        self._ende = False
        self._pause_bis = 0.0
        self._thread = None

    @staticmethod
    def aktiv(cfg):
        return cfg.get("anbieter") == "ollama" and bool(cfg.get("mac_aktiv")) and bool((cfg.get("mac_adresse") or "").strip())

    def starten(self):
        if self._thread is not None or self._ende:
            return
        with self._sperre:
            if self._thread is None:
                alten_tunnel_beenden(self.ordner)
                atexit.register(self.beenden)
                self._thread = threading.Thread(target=self._schleife, daemon=True)
                self._thread.start()

    def neu_pruefen(self):
        """Nach geaenderten Einstellungen oder dem Koppeln sofort pruefen."""
        self._pause_bis = 0.0
        self.starten()
        self._wecken.set()

    def _schleife(self):
        while not self._ende:
            self._wecken.clear()
            try:
                cfg = self.config()
                if self.aktiv(cfg):
                    if time.monotonic() >= self._pause_bis:
                        self.pruefen(cfg)
                else:
                    self._trennen()
                    self._gemeldet = None
            except Exception as e:
                self.erreichbar, self.grund = False, str(e)
            self._erste.set()
            self._wecken.wait(self.abstand)

    def pruefen(self, cfg):
        """Tunnel aufbauen bzw. pruefen. Gibt True zurueck, wenn der Mac antwortet."""
        with self._sperre:
            if self._ende:
                return False
            try:
                adresse = adresse_pruefen(cfg.get("mac_adresse"))
                if self.tunnel and (not self.tunnel.lebt() or self.tunnel_adresse != adresse):
                    self._trennen()
                if not self.tunnel:
                    if not (Path(self.ordner) / SCHLUESSEL).exists():
                        raise EntferntFehler("Noch nicht gekoppelt. Bitte in den Einstellungen auf 'Koppeln' klicken.")
                    self.tunnel, self.tunnel_adresse = self._tunnel_klasse(adresse, self.ordner), adresse
                    if self._thread is not None:    # nicht beim Testen aus den Einstellungen
                        self.tunnel.merken()
                    if not self.tunnel.warten():
                        time.sleep(0.1)         # letzte ssh-Meldung noch einlesen
                        raise EntferntFehler(ssh_fehler_text(self.tunnel.meldung))
                try:
                    da = modelle(self.tunnel.url, self.http)
                except (requests.exceptions.RequestException, ValueError):
                    raise EntferntFehler("Der Mac antwortet, aber Ollama laeuft dort nicht.")
                self.modell = bestes(da, None, (cfg.get("mac_modell") or STANDARD_MODELL).strip())
                if not self.modell:
                    raise EntferntFehler("Auf dem Mac ist noch kein Ollama-Modell installiert.")
                self.erreichbar, self.grund = True, ""
            except EntferntFehler as e:
                self.erreichbar, self.grund = False, str(e)
                self._trennen()
        self._wechsel_melden()
        return self.erreichbar

    def _wechsel_melden(self):
        if self._gemeldet != self.erreichbar:
            self._gemeldet = self.erreichbar
            self.melden(f"KI laeuft auf dem Mac ({self.modell})." if self.erreichbar else
                        f"{self.grund} Ich nutze solange die KI auf diesem PC.")

    def ziel(self, cfg):
        """(adresse, modell) vom Mac oder None. Wartet nur beim allerersten Mal kurz auf die Verbindung."""
        if not self.aktiv(cfg):
            return None
        self.starten()
        self._erste.wait(8)
        tunnel, modell = self.tunnel, self.modell
        if self.erreichbar and tunnel and tunnel.lebt() and modell:
            return tunnel.url, modell
        return None

    def ausgefallen(self, grund="Der Mac hat nicht geantwortet.", pause=10):
        """Von einer Anfrage gemeldet: sofort umschalten, nach der Pause im Hintergrund neu verbinden."""
        self._pause_bis = time.monotonic() + pause
        self.erreichbar, self.grund = False, grund
        self._wechsel_melden()

    def _trennen(self):
        self.erreichbar = False
        tunnel, self.tunnel = self.tunnel, None
        if tunnel:
            tunnel.beenden()

    def beenden(self):
        self._ende = True
        self._wecken.set()
        tunnel = self.tunnel
        if tunnel:
            tunnel.beenden()


# ---------------------------------------------------------------- Reserve auf diesem PC

def ollama_starten(warten=15, http=requests, adresse=LOKAL):
    """Startet das lokale Ollama, falls es installiert, aber beendet ist. True, wenn es antwortet."""
    def da():
        try:
            return http.get(adresse + "/api/version", timeout=2, proxies=OHNE_PROXY).status_code == 200
        except requests.exceptions.RequestException:
            return False

    if da():
        return True
    app = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama app.exe"
    if sys.platform == "win32" and app.exists():
        befehl = [str(app)]
    elif shutil.which("ollama"):
        befehl = [shutil.which("ollama"), "serve"]
    else:
        return False
    try:
        subprocess.Popen(befehl, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=_kein_fenster())
    except OSError:
        return False
    ende = time.monotonic() + warten
    while time.monotonic() < ende:
        if da():
            return True
        time.sleep(0.5)
    return False


def reserve_modell(cfg, http=requests, vram=None, adresse=LOKAL):
    """Bestes Modell, das auf diesem PC installiert ist."""
    vram = grafikspeicher_gb() if vram is None else vram
    if not ollama_starten(http=http, adresse=adresse):
        raise EntferntFehler("Der Mac ist nicht erreichbar und Ollama laeuft auf diesem PC nicht. Bitte Ollama starten oder "
                             "von ollama.com installieren.")
    try:
        modell = bestes(modelle(adresse, http), vram, (cfg.get("model") or "").strip())
    except (requests.exceptions.RequestException, ValueError):
        modell = None
    if not modell:
        raise EntferntFehler("Der Mac ist nicht erreichbar und auf diesem PC ist noch kein Modell installiert. In den "
                             "Einstellungen unter KI auf 'Reserve-Modell laden' klicken.")
    return modell


def modell_laden(modell, fortschritt=lambda text: None, http=requests, adresse=LOKAL):
    """Laedt ein Modell in das Ollama auf diesem PC."""
    if not ollama_starten(http=http, adresse=adresse):
        raise EntferntFehler("Ollama laeuft auf diesem PC nicht. Bitte von ollama.com installieren und starten.")
    with http.post(adresse + "/api/pull", json={"model": modell}, stream=True, timeout=(10, 600), proxies=OHNE_PROXY) as r:
        if r.status_code != 200:
            raise EntferntFehler(f"Ollama meldet Fehler {r.status_code}.")
        fertig = False
        for zeile in r.iter_lines():
            if not zeile:
                continue
            daten = json.loads(zeile)
            if daten.get("error"):
                raise EntferntFehler(f"Ollama: {daten['error']}")
            fertig = daten.get("status") == "success"
            if daten.get("total"):
                fortschritt(f"Lade {modell}: {int(100 * daten.get('completed', 0) / daten['total'])} %")
        if not fertig:
            raise EntferntFehler("Der Download wurde unterbrochen. Bitte noch einmal versuchen.")
