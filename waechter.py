"""Selbstheilung: ein kleiner Waechter-Prozess passt auf Jarvis auf.

- Jarvis schreibt alle 10 Sekunden einen Herzschlag (Datei herzschlag.txt).
- Haengt Jarvis (kein Herzschlag seit 90 Sekunden, obwohl der Prozess laeuft) oder stuerzt er ab (Prozess weg,
  ohne dass er sauber beendet wurde), legt der Waechter einen Fehlerbericht an und startet Jarvis neu.
- Hoechstens 3 Neustarts in 15 Minuten, damit ein dauerhafter Fehler nicht endlos neu startet.
- Nach Standby/Ruhezustand wartet er erst auf einen frischen Herzschlag.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERZSCHLAG = "herzschlag.txt"
SAUBER = "sauber_beendet.txt"
NEUSTARTS = "waechter_neustarts.json"
ABSTURZ = "absturz.txt"
HAENGT_NACH = 90
GRENZE, FENSTER = 3, 15 * 60


def herzschlag(ordner):
    try:
        (Path(ordner) / HERZSCHLAG).write_text(str(time.time()), encoding="ascii")
    except OSError:
        pass


def sauber_beendet(ordner):
    try:
        (Path(ordner) / SAUBER).write_text(str(time.time()), encoding="ascii")
    except OSError:
        pass


def gestartet(ordner):
    """Beim Start von Jarvis: Markierung fuer 'sauber beendet' entfernen, Herzschlag setzen."""
    try:
        (Path(ordner) / SAUBER).unlink()
    except OSError:
        pass
    herzschlag(ordner)


def absturz_meldung_holen(ordner):
    """Gibt den Text zurueck, wenn der Waechter Jarvis neu gestartet hat (und loescht die Meldung)."""
    pfad = Path(ordner) / ABSTURZ
    try:
        text = pfad.read_text(encoding="utf-8")
        pfad.unlink()
        return text
    except OSError:
        return None


def _laeuft(pid):
    if sys.platform == "win32":
        import ctypes

        prozess = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
        if not prozess:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(prozess, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(prozess)
        return code.value == 259                                                # STILL_ACTIVE
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def _beenden(pid):
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(pid), "/F", "/T"], capture_output=True, creationflags=0x08000000)
    else:
        try:
            os.kill(int(pid), 9)
        except OSError:
            pass


def _darf_neu_starten(ordner):
    pfad = Path(ordner) / NEUSTARTS
    try:
        zeiten = [t for t in json.loads(pfad.read_text()) if time.time() - t < FENSTER]
    except Exception:
        zeiten = []
    if len(zeiten) >= GRENZE:
        return False
    zeiten.append(time.time())
    pfad.write_text(json.dumps(zeiten))
    return True


def startbefehl():
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, os.path.abspath(sys.argv[0])]


def waechter_starten(ordner, pid):
    """Aus Jarvis heraus: Waechter als eigenen, unsichtbaren Prozess starten."""
    befehl = startbefehl() + ["--waechter", str(pid), str(ordner)]
    flags = 0x00000008 | 0x00000200 | 0x08000000 if sys.platform == "win32" else 0
    try:
        return subprocess.Popen(befehl, creationflags=flags, close_fds=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        print(f"Waechter nicht gestartet: {e}")
        return None


def schleife(ordner, pid, bericht=None, neu_starten=None, takt=5.0, haengt_nach=HAENGT_NACH, einmal=False):
    """Laeuft im Waechter-Prozess. bericht(grund) legt einen Fehlerbericht an, neu_starten() startet Jarvis.
    Gibt den Grund zurueck, warum der Waechter endet ('sauber', 'abgestuerzt', 'haengt', 'zu oft')."""
    ordner = Path(ordner)
    letzte_runde = time.time()
    schonfrist_bis = time.time() + haengt_nach
    while True:
        time.sleep(takt)
        jetzt = time.time()
        if jetzt - letzte_runde > max(30.0, takt * 6):
            schonfrist_bis = jetzt + haengt_nach        # PC war im Standby: erst neuen Herzschlag abwarten
        letzte_runde = jetzt
        if (ordner / SAUBER).exists():
            return "sauber"
        grund = None
        if not _laeuft(pid):
            time.sleep(1.5)
            if (ordner / SAUBER).exists():
                return "sauber"
            grund = "abgestuerzt"
        else:
            try:
                alter = jetzt - float((ordner / HERZSCHLAG).read_text())
            except (OSError, ValueError):
                alter = 0
            if alter > haengt_nach and jetzt > schonfrist_bis:
                grund = "haengt"
                _beenden(pid)
        if grund:
            if bericht:
                try:
                    bericht(grund)
                except Exception:
                    pass
            if not _darf_neu_starten(ordner):
                (ordner / ABSTURZ).write_text("Jarvis ist mehrmals hintereinander abgestuerzt und wurde nicht mehr neu "
                                              "gestartet. Bitte den Fehlerbericht an die Person schicken, die dir Jarvis "
                                              "gegeben hat.", encoding="utf-8")
                return "zu oft"
            text = ("Jarvis hing und wurde neu gestartet." if grund == "haengt" else
                    "Jarvis war abgestuerzt und wurde neu gestartet.")
            (ordner / ABSTURZ).write_text(text + " Ein Fehlerbericht liegt im Jarvis-Ordner unter 'fehlerberichte'.",
                                          encoding="utf-8")
            if neu_starten:
                neu_starten()
            return grund
        if einmal:
            return "laeuft"
