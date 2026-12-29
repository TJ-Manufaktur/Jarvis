"""Kern-Umbau: Jarvis aendert seinen eigenen Quellcode - nur auf diesem PC, nie auf GitHub.

Ablauf (Werkzeug `kern_umbauen`, nur wenn in den Einstellungen freigegeben, `kern_umbau`):
  1. Die eingestellte KI (bzw. das Coding-Modell) sieht den Bauplan (CLAUDE.md), die Dateiliste und waehlt Dateien und
     Stellen aus. Danach bekommt sie diese Stellen und liefert Aenderungen als exakte Ersetzungen (alt -> neu).
  2. Die Aenderungen landen in einem Entwurf (Kopie), werden auf Syntax geprueft und im eigenen Prozess mit dem
     kompletten Selbsttest geprueft (`Jarvis.exe --kern-test <entwurf>`). Fehler -> bis zu 2 Reparaturrunden.
  3. Bestanden -> der Entwurf wird der aktive Kern (vorheriger Stand bleibt als Sicherung), Jarvis startet neu.
  4. Startet der neue Kern zweimal nicht sauber, schaltet Jarvis ihn von selbst ab (zurueck zum Original).

Der Kern gilt nur fuer die Jarvis-Version, fuer die er gebaut wurde. Nach einem offiziellen Update laeuft wieder das
Original (die Aenderungen bleiben im Ordner, aber werden nicht mehr geladen).

Laden: `umleiten()` haengt einen Finder vor die eingebauten Module, damit geaenderte .py-Dateien aus dem Kern-Ordner
Vorrang haben. Ist assistent.py selbst geaendert, wird die geaenderte Fassung als Hauptprogramm gestartet.

Geschuetzt (nie automatisch aenderbar): dieser Umbau, Updater, Waechter, Installer, Sicherung - damit Jarvis sich nicht
den Rueckweg verbaut.
"""
import importlib.abc
import importlib.machinery
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

GESCHUETZT = {"kern.py", "updater.py", "waechter.py", "sichern.py", "kern_test.py"}
MAX_STARTFEHLER = 2
MAX_DATEI_ZEICHEN = 60000      # ganze Datei an die KI; groessere nur in Ausschnitten
AUSSCHNITT_ZEILEN = 60


def basis(version):
    o = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Jarvis" / "kern" / str(version)
    o.mkdir(parents=True, exist_ok=True)
    return o


def aktiv_ordner(version):
    return basis(version) / "aktiv"


def ist_aktiv(version):
    return (aktiv_ordner(version) / "AKTIV").exists()


def quelle_ordner():
    """Originalquellen dieser Version (beim Bauen in die .exe gelegt) bzw. der Projektordner."""
    b = getattr(sys, "_MEIPASS", None)
    if b and (Path(b) / "kern_quelle").is_dir():
        return Path(b) / "kern_quelle"
    return Path(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------- Laden

class _KernFinder(importlib.abc.MetaPathFinder):
    def __init__(self, ordner):
        self.ordner = str(ordner)
        self.namen = {p.stem for p in Path(ordner).glob("*.py")}

    def find_spec(self, name, pfad=None, ziel=None):
        if "." in name or name not in self.namen:
            return None
        return importlib.machinery.PathFinder.find_spec(name, [self.ordner])


def umleiten(version, hauptmodul_globals=None):
    """Beim Start: geaenderten Kern laden, falls aktiv. Gibt den genutzten Ordner zurueck oder None.
    JARVIS_KERN_PFAD (Test eines Entwurfs) hat Vorrang; JARVIS_KERN_AUS schaltet alles ab."""
    if os.environ.get("JARVIS_KERN_AUS"):
        return None
    ordner = os.environ.get("JARVIS_KERN_PFAD")
    if not ordner:
        if not ist_aktiv(version):
            return None
        if startfehler_zu_viele(version):
            abschalten(version, "Der geaenderte Kern ist zweimal nicht sauber gestartet - zurueck zum Original.")
            return None
        start_merken(version)
        ordner = str(aktiv_ordner(version))
    if not Path(ordner).is_dir():
        return None
    if not any(isinstance(f, _KernFinder) and f.ordner == str(ordner) for f in sys.meta_path):
        sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, _KernFinder)]
        sys.meta_path.insert(0, _KernFinder(ordner))
    haupt = Path(ordner) / "assistent.py"
    if hauptmodul_globals is not None and haupt.exists() and not os.environ.get("JARVIS_KERN_GELADEN"):
        os.environ["JARVIS_KERN_GELADEN"] = "1"
        haupt_alt = (hauptmodul_globals or {}).get("__file__")
        if haupt_alt and not getattr(sys, "frozen", False):
            os.environ.setdefault("JARVIS_ORIGINAL", os.path.dirname(os.path.abspath(haupt_alt)))  # Bilder, Wallpaper ...
        import runpy

        runpy.run_path(str(haupt), run_name="__main__")
        sys.exit(0)
    return ordner


# ---------------------------------------------------------------- Absturzschutz

def _zustand_pfad(version):
    return basis(version) / "starts.json"


def start_merken(version):
    p = _zustand_pfad(version)
    try:
        z = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        z = {}
    z["offen"] = int(z.get("offen", 0)) + 1
    p.write_text(json.dumps(z), encoding="utf-8")


def start_ok(version):
    """Von Jarvis aufgerufen, wenn er nach dem Start ein Weilchen stabil laeuft."""
    p = _zustand_pfad(version)
    if p.exists():
        p.write_text(json.dumps({"offen": 0}), encoding="utf-8")


def startfehler_zu_viele(version):
    p = _zustand_pfad(version)
    try:
        return int(json.loads(p.read_text(encoding="utf-8")).get("offen", 0)) >= MAX_STARTFEHLER
    except (OSError, ValueError):
        return False


def abschalten(version, grund=""):
    a = aktiv_ordner(version) / "AKTIV"
    if a.exists():
        a.unlink()
    start_ok(version)
    if grund:
        protokoll(version, "ABGESCHALTET: " + grund)
        (basis(version) / "HINWEIS.txt").write_text(grund, encoding="utf-8")


def hinweis_abholen(version):
    """Meldung fuer den Nutzer (z. B. 'automatisch abgeschaltet'), nur einmal."""
    p = basis(version) / "HINWEIS.txt"
    if p.exists():
        text = p.read_text(encoding="utf-8")
        p.unlink()
        return text
    return ""


def protokoll(version, text):
    with open(basis(version) / "verlauf.txt", "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")


# ---------------------------------------------------------------- Quellen und Aenderungen

def aktuelle_dateien(version):
    """{name: text} - geaenderte Fassung, wo vorhanden, sonst Original."""
    dateien = {}
    for p in sorted(quelle_ordner().glob("*.py")):
        dateien[p.name] = p.read_text(encoding="utf-8")
    if ist_aktiv(version):
        for p in aktiv_ordner(version).glob("*.py"):
            dateien[p.name] = p.read_text(encoding="utf-8")
    return dateien


def bauplan():
    for p in (quelle_ordner() / "CLAUDE.md", quelle_ordner().parent / "CLAUDE.md"):
        if p.exists():
            return p.read_text(encoding="utf-8")
    return ""


def ausschnitte(text, begriffe, zeilen=AUSSCHNITT_ZEILEN):
    """Stellen einer grossen Datei, an denen die Begriffe vorkommen (mit Zeilennummern)."""
    alle = text.splitlines()
    treffer = set()
    for b in begriffe:
        b = str(b).strip()
        if len(b) < 3:
            continue
        for i, z in enumerate(alle):
            if b in z:
                treffer.add(i)
    bereiche = []
    for i in sorted(treffer):
        von, bis = max(0, i - zeilen // 3), min(len(alle), i + zeilen)
        if bereiche and von <= bereiche[-1][1]:
            bereiche[-1][1] = max(bereiche[-1][1], bis)
        else:
            bereiche.append([von, bis])
    teile = []
    for von, bis in bereiche[:12]:
        teile.append("\n".join(f"{n + 1:5d}| {alle[n]}" for n in range(von, bis)))
    return "\n...\n".join(teile)


class AenderungsFehler(Exception):
    pass


def anwenden(dateien, aenderungen):
    """aenderungen: [{"datei", "alt", "neu"}] oder [{"datei", "neu_datei": text}] -> neue {name: text}.
    'alt' muss genau einmal vorkommen. Geschuetzte Dateien werden abgelehnt."""
    neu = dict(dateien)
    geaendert = set()
    for a in aenderungen:
        name = Path(str(a.get("datei", ""))).name
        if not name.endswith(".py"):
            raise AenderungsFehler(f"Nur .py-Dateien: {name!r}")
        if name in GESCHUETZT:
            raise AenderungsFehler(f"{name} ist geschuetzt und darf nicht automatisch geaendert werden.")
        if "neu_datei" in a:
            if name in neu:
                raise AenderungsFehler(f"{name} gibt es schon - fuer Aenderungen alt/neu verwenden.")
            neu[name] = str(a["neu_datei"])
        else:
            if name not in neu:
                raise AenderungsFehler(f"Die Datei {name} gibt es nicht.")
            alt = str(a.get("alt", ""))
            anzahl = neu[name].count(alt) if alt else 0
            if anzahl != 1:
                raise AenderungsFehler(f"In {name} kommt die alte Stelle {anzahl}-mal vor (muss genau einmal): "
                                       f"{alt[:120]!r}")
            neu[name] = neu[name].replace(alt, str(a.get("neu", "")), 1)
        geaendert.add(name)
    return neu, geaendert


def json_aus(text):
    """Erstes JSON-Objekt aus einer KI-Antwort (auch in ```json-Bloecken)."""
    text = text or ""
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    roh = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    return json.loads(roh)


# ---------------------------------------------------------------- Entwurf, Pruefung, Aktivieren

def entwurf_schreiben(version, dateien, geaendert):
    """Entwurf = bisheriger aktiver Kern + neu geaenderte Dateien."""
    ziel = basis(version) / "entwurf"
    if ziel.exists():
        shutil.rmtree(ziel)
    ziel.mkdir(parents=True)
    vorher = {p.name for p in aktiv_ordner(version).glob("*.py")} if ist_aktiv(version) else set()
    for name in vorher | set(geaendert):
        (ziel / name).write_text(dateien[name], encoding="utf-8")
    return ziel


def syntax_pruefen(ordner):
    fehler = []
    for p in Path(ordner).glob("*.py"):
        try:
            compile(p.read_text(encoding="utf-8"), str(p), "exec")      # nur pruefen, nichts schreiben
        except SyntaxError as e:
            fehler.append(f"{p.name} Zeile {e.lineno}: {e.msg}")
    return fehler


def selbsttest_ausfuehren(ordner, zeitlimit=900):
    """Kompletter Selbsttest mit dem Entwurf in einem eigenen Prozess. -> (ok, ausgabe)"""
    ergebnis_datei = Path(ordner) / "selbsttest.txt"
    if getattr(sys, "frozen", False):
        befehl = [sys.executable, "--kern-test", str(ordner), str(ergebnis_datei)]
    else:
        befehl = [sys.executable, os.path.abspath(os.path.join(os.path.dirname(__file__), "assistent.py")),
                  "--kern-test", str(ordner), str(ergebnis_datei)]
    umgebung = dict(os.environ, JARVIS_KERN_PFAD=str(ordner), JARVIS_OHNE_WAECHTER="1")
    umgebung.pop("JARVIS_KERN_GELADEN", None)
    try:
        r = subprocess.run(befehl, env=umgebung, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=zeitlimit, creationflags=0x08000000 if sys.platform == "win32" else 0)
        ausgabe = ergebnis_datei.read_text(encoding="utf-8") if ergebnis_datei.exists() else (r.stdout + r.stderr)
    except subprocess.TimeoutExpired:
        return False, "Selbsttest hat zu lange gedauert."
    ok = "\nBESTANDEN" in "\n" + ausgabe and "NICHT BESTANDEN" not in ausgabe
    return ok, ausgabe[-6000:]


def aktivieren(version, entwurf, zusammenfassung=""):
    a = aktiv_ordner(version)
    sicherung = basis(version) / f"vorher_{time.strftime('%Y%m%d_%H%M%S')}"
    if a.exists():
        shutil.move(str(a), str(sicherung))
    shutil.copytree(entwurf, a)
    (a / "selbsttest.txt").unlink(missing_ok=True)
    (a / "AKTIV").write_text(zusammenfassung or "aktiv", encoding="utf-8")
    start_ok(version)
    protokoll(version, "AKTIVIERT: " + (zusammenfassung or "")[:500])


def zuruecksetzen(version):
    """Alle eigenen Aenderungen dieser Version abschalten (Original laeuft wieder). Dateien bleiben als Sicherung."""
    a = aktiv_ordner(version)
    if a.exists():
        shutil.move(str(a), str(basis(version) / f"zurueckgesetzt_{time.strftime('%Y%m%d_%H%M%S')}"))
    start_ok(version)
    protokoll(version, "ZURUECKGESETZT (Original)")


def geaenderte_dateien(version):
    return sorted(p.name for p in aktiv_ordner(version).glob("*.py")) if ist_aktiv(version) else []


# ---------------------------------------------------------------- KI-Ablauf

REGELN = (
    "Du baust Jarvis um - einen persoenlichen KI-Assistenten (Python, Windows). Regeln:\n"
    "- Aendere nur, was fuer den Auftrag noetig ist. Bestehende Funktionen muessen weiter gehen.\n"
    "- Sicherheitsabfragen (self.ui.bestaetigen / self.bestaetigen), Notbremse, Schutz geheimer Dateien, "
    "Nur-Lese-Regeln und Datenschutz bleiben erhalten - nie entfernen oder umgehen.\n"
    f"- Diese Dateien sind tabu: {', '.join(sorted(GESCHUETZT))}.\n"
    "- Code-Stil wie im Projekt: Deutsch, Bezeichner ohne Umlaute. Neue Pakete nur, wenn sie schon importiert werden.\n"
    "- Ist der Auftrag mit einer Aenderung am Code nicht sinnvoll machbar, sag das im Feld 'abbruch'.\n")


def _dateiliste(dateien):
    return "\n".join(f"- {n} ({len(t.splitlines())} Zeilen)" for n, t in sorted(dateien.items()))


def umbauen(ki, version, auftrag, melden=lambda t: None, pruefen=selbsttest_ausfuehren, runden=3):
    """ki(nachrichten) -> Text. Gibt (ok, text) zurueck. Aktiviert bei Erfolg (Neustart macht der Aufrufer)."""
    dateien = aktuelle_dateien(version)
    melden("Kern-Umbau: plane die Aenderung ...")
    plan_frage = (REGELN + "\n## Bauplan (CLAUDE.md)\n" + bauplan()[:12000] + "\n\n## Dateien\n" + _dateiliste(dateien)
                  + f"\n\n## Auftrag\n{auftrag}\n\nWelche Dateien und Stellen brauchst du? Antworte nur mit JSON: "
                  '{"dateien": ["name.py"], "suchbegriffe": ["def funktionsname", "STICHWORT"], "abbruch": ""}')
    plan = json_aus(ki([{"role": "user", "content": plan_frage}]))
    if plan.get("abbruch"):
        return False, f"Nicht umgebaut: {plan['abbruch']}"
    gewaehlt = [Path(d).name for d in plan.get("dateien", []) if Path(d).name in dateien][:6]
    begriffe = [str(b) for b in plan.get("suchbegriffe", [])][:20]
    if not gewaehlt:
        return False, "Die KI hat keine passende Datei gefunden."
    inhalt = []
    for name in gewaehlt:
        text = dateien[name]
        if len(text) <= MAX_DATEI_ZEICHEN:
            inhalt.append(f"### {name} (ganz)\n```python\n{text}\n```")
        else:
            inhalt.append(f"### {name} (Ausschnitte, Zeilennummern nur zur Orientierung)\n```python\n"
                          f"{ausschnitte(text, begriffe) or text[:MAX_DATEI_ZEICHEN]}\n```")
    nachrichten = [{"role": "user", "content": (
        REGELN + f"\n## Auftrag\n{auftrag}\n\n## Quelltext\n" + "\n\n".join(inhalt)
        + "\n\nLiefere die Aenderungen als exakte Ersetzungen. 'alt' muss Zeichen fuer Zeichen (ohne Zeilennummern) genau "
          "einmal in der Datei stehen und genug Kontext haben. Neue Dateien mit 'neu_datei'. Antworte nur mit JSON:\n"
          '{"zusammenfassung": "kurz auf Deutsch, was sich aendert", "aenderungen": [{"datei": "x.py", "alt": "...", '
          '"neu": "..."}], "abbruch": ""}')}]
    letzter_fehler = ""
    for runde in range(1, runden + 1):
        melden(f"Kern-Umbau: schreibe Aenderungen (Runde {runde}) ...")
        antwort_text = ki(nachrichten)
        nachrichten.append({"role": "assistant", "content": antwort_text})
        try:
            antwort = json_aus(antwort_text)
            if antwort.get("abbruch"):
                return False, f"Nicht umgebaut: {antwort['abbruch']}"
            neu, geaendert = anwenden(dateien, antwort.get("aenderungen") or [])
            if not geaendert:
                raise AenderungsFehler("Keine Aenderungen geliefert.")
            entwurf = entwurf_schreiben(version, neu, geaendert)
            fehler = syntax_pruefen(entwurf)
            if fehler:
                raise AenderungsFehler("Syntaxfehler:\n" + "\n".join(fehler)[:3000])
            melden("Kern-Umbau: Selbsttest mit dem neuen Kern laeuft (dauert ein paar Minuten) ...")
            ok, ausgabe = pruefen(entwurf)
            if not ok:
                raise AenderungsFehler("Selbsttest nicht bestanden:\n" + ausgabe[-3000:])
        except (ValueError, AenderungsFehler) as e:
            letzter_fehler = str(e)
            protokoll(version, f"Runde {runde} fehlgeschlagen: {letzter_fehler[:400]}")
            nachrichten.append({"role": "user", "content": f"Das ging nicht:\n{letzter_fehler}\n\nKorrigiere es. Die "
                                "Aenderungen beziehen sich wieder auf den ORIGINAL-Quelltext von oben. Nur JSON wie vorher."})
            continue
        zusammenfassung = str(antwort.get("zusammenfassung") or auftrag)[:800]
        aktivieren(version, entwurf, zusammenfassung)
        return True, f"{zusammenfassung} (geaendert: {', '.join(sorted(geaendert))})"
    return False, f"Umbau nach {runden} Versuchen aufgegeben. Letzter Fehler: {letzter_fehler[:600]}"
