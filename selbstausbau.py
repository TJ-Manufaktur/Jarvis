"""Selbst-Ausbau: Jarvis erweitert sich auf Auftrag mit Claude Code (dein Claude-Abo).

Ablauf:
  1. Arbeitskopie des GitHub-Repos auf dem PC holen bzw. auf den neuesten Stand bringen
  2. Claude Code baut den Auftrag ein (darf nur Dateien im Entwicklungsordner lesen/schreiben,
     keine Befehle ausfuehren, nichts hochladen)
  3. Jarvis fuehrt den Selbsttest aus (bei Fehlern eine Reparatur-Runde)
  4. Der Nutzer sieht die Aenderungen und entscheidet: veroeffentlichen oder verwerfen
  5. Veroeffentlichen = Version erhoehen, CHANGELOG, Commit, Push -> GitHub baut das Release
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO_URL = "https://github.com/TJ-Manufaktur/Jarvis.git"
CLAUDE_WERKZEUGE = "Read,Edit,Write,Glob,Grep"
KEIN_FENSTER = 0x08000000 if sys.platform == "win32" else 0
SENSIBLE_DATEIEN = ("updater.py", "selbstausbau.py", "installer/", ".github/")

REGELN = """Du erweiterst den Quellcode von Jarvis, einem persoenlichen KI-Desktop-Assistenten fuer Windows (Python, customtkinter).
Lies zuerst CLAUDE.md im Projektordner und halte dich an die Regeln dort.
Wichtig:
- Setze genau den Auftrag um, nicht mehr. Kleine, saubere Aenderungen, bestehende Funktionen nicht kaputt machen.
- APP_VERSION und CHANGELOG.md NICHT aendern, das macht Jarvis selbst.
- updater.py, selbstausbau.py, installer/ und .github/ nur aendern, wenn der Auftrag es ausdruecklich verlangt.
- Neue Python-Pakete nur, wenn unvermeidbar; dann in requirements.txt eintragen.
- Ergaenze in selbsttest() eine kurze Pruefung fuer die neue Funktion, wenn das ohne Hardware moeglich ist.
- Keine Geheimnisse, Schluessel oder persoenlichen Daten in den Code schreiben.
Antworte am Ende GENAU in diesem Format (Deutsch):
TITEL: <ein kurzer Satz, was neu ist>
AENDERUNGEN:
- <Punkt>
- <Punkt>
HINWEISE: <was der Nutzer wissen oder einstellen muss, oder 'keine'>"""


class AusbauFehler(Exception):
    pass


# ---------------------------------------------------------------- Hilfen

def _run(befehl, cwd=None, timeout=300, eingabe=None):
    return subprocess.run(befehl, cwd=cwd, input=eingabe, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, creationflags=KEIN_FENSTER)


def _git_identitaet(ordner):
    r = _run(["git", "config", "user.name"], cwd=ordner, timeout=30)
    if r.stdout.strip():
        return []
    return ["-c", "user.name=Jarvis", "-c", "user.email=jarvis@localhost"]


def git(argumente, ordner, timeout=180, erlaubt_fehler=False):
    r = _run(["git", *_git_identitaet(ordner), *argumente] if argumente[0] == "commit" else ["git", *argumente],
             cwd=ordner, timeout=timeout)
    if r.returncode != 0 and not erlaubt_fehler:
        raise AusbauFehler(f"git {argumente[0]} fehlgeschlagen: {(r.stderr or r.stdout).strip()[:500]}")
    return r


def standard_ordner():
    return str(Path.home() / "Jarvis-Entwicklung")


def voraussetzungen(claude_pfad):
    fehlt = []
    if not shutil.which("git"):
        fehlt.append("Git fehlt. Installieren: in der Eingabeaufforderung 'winget install Git.Git' (danach Jarvis neu starten).")
    if not claude_pfad:
        fehlt.append("Claude Code fehlt. Installieren und einmal 'claude' starten, um dich mit deinem Abo anzumelden.")
    return fehlt


# ---------------------------------------------------------------- Versionsnummer und CHANGELOG

def version_lesen(text):
    m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', text)
    if not m:
        raise AusbauFehler("APP_VERSION nicht gefunden.")
    return m.group(1)


def version_erhoehen(version):
    teile = [int(x) for x in re.findall(r"\d+", version)[:3]] + [0, 0, 0]
    return f"{teile[0]}.{teile[1]}.{teile[2] + 1}"


def version_setzen(text, neu):
    return re.sub(r'(APP_VERSION\s*=\s*")[^"]+(")', rf"\g<1>{neu}\g<2>", text, count=1)


def changelog_ergaenzen(text, version, titel, punkte):
    eintrag = f"## {version}\n- {titel}\n" + "".join(f"- {p}\n" for p in punkte if p and p != titel) + "\n"
    if "\n## " in text:
        i = text.index("\n## ") + 1
        return text[:i] + eintrag + text[i:]
    return (text.rstrip() + "\n\n" if text.strip() else "# Änderungen\n\n") + eintrag


def zusammenfassung_parsen(text):
    text = (text or "").strip()
    titel = re.search(r"TITEL:\s*(.+)", text)
    punkte_block = re.search(r"AENDERUNGEN:\s*(.*?)(?:\nHINWEISE:|\Z)", text, flags=re.S)
    hinweise = re.search(r"HINWEISE:\s*(.+)", text, flags=re.S)
    punkte = []
    if punkte_block:
        punkte = [re.sub(r"^[-*•]\s*", "", z).strip() for z in punkte_block.group(1).splitlines()]
        punkte = [p for p in punkte if p]
    erster = next((z for z in text.splitlines() if z.strip()), "Erweiterung")
    return {
        "titel": (titel.group(1).strip() if titel else erster.strip())[:150],
        "punkte": punkte[:12],
        "hinweise": (hinweise.group(1).strip() if hinweise else "")[:600],
        "roh": text[:3000],
    }


# ---------------------------------------------------------------- Arbeitskopie und Test

def arbeitskopie_vorbereiten(ordner, status):
    ordner = Path(ordner)
    if not (ordner / ".git").exists():
        if ordner.exists() and any(ordner.iterdir()):
            raise AusbauFehler(f"Der Entwicklungsordner {ordner} ist nicht leer und kein Git-Repo. Bitte einen anderen Ordner einstellen.")
        status("Ausbau: lade den Quellcode von GitHub ...")
        ordner.parent.mkdir(parents=True, exist_ok=True)
        r = _run(["git", "clone", REPO_URL, str(ordner)], timeout=600)
        if r.returncode != 0:
            raise AusbauFehler(f"Klonen fehlgeschlagen: {(r.stderr or r.stdout).strip()[:500]}")
    status("Ausbau: hole den neuesten Stand ...")
    git(["fetch", "origin"], ordner)
    git(["checkout", "-f", "-B", "main", "origin/main"], ordner)
    git(["reset", "--hard", "origin/main"], ordner)
    git(["clean", "-fd", "-e", ".venv"], ordner)
    return git(["rev-parse", "HEAD"], ordner).stdout.strip()


def python_finden(ordner, status):
    """Python fuer den lokalen Selbsttest. Legt beim ersten Mal ein .venv an. None = keins vorhanden."""
    venv = Path(ordner) / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not venv.exists():
        basis = None
        if shutil.which("py"):
            basis = ["py", "-3"]
        elif shutil.which("python") and "WindowsApps" not in (shutil.which("python") or ""):
            basis = ["python"]
        elif shutil.which("python3"):
            basis = ["python3"]
        if not basis:
            return None
        status("Ausbau: richte die Testumgebung ein (einmalig, ca. 1-2 Minuten) ...")
        r = _run([*basis, "-m", "venv", str(Path(ordner) / ".venv")], timeout=300)
        if r.returncode != 0 or not venv.exists():
            return None
    status("Ausbau: pruefe die Testumgebung ...")
    _run([str(venv), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "requirements.txt"],
         cwd=ordner, timeout=900)
    return str(venv)


def selbsttest_ausfuehren(ordner, python):
    for datei in Path(ordner).glob("*.py"):
        r = _run([python, "-m", "py_compile", str(datei)], cwd=ordner, timeout=60)
        if r.returncode != 0:
            return False, (r.stderr or r.stdout)[-2500:]
    r = _run([python, "assistent.py", "--selftest"], cwd=ordner, timeout=240)
    ausgabe = (r.stdout + "\n" + r.stderr).strip()
    return r.returncode == 0 and "BESTANDEN" in ausgabe and "NICHT BESTANDEN" not in ausgabe, ausgabe[-2500:]


def claude_ausfuehren(claude, ordner, auftrag, modell, protokoll=None, timeout=1800):
    befehl = [claude, "-p", "--output-format", "json", "--model", modell or "sonnet",
              "--permission-mode", "acceptEdits", "--tools", CLAUDE_WERKZEUGE, "--allowedTools", CLAUDE_WERKZEUGE,
              "--strict-mcp-config", "--no-session-persistence", "--max-turns", "80",
              "--append-system-prompt", REGELN]
    try:
        r = _run(befehl, cwd=ordner, timeout=timeout, eingabe=auftrag)
    except subprocess.TimeoutExpired:
        raise AusbauFehler("Claude Code hat zu lange gebraucht (ueber 30 Minuten). Bitte den Auftrag kleiner fassen.")
    if protokoll:
        try:
            with open(protokoll, "a", encoding="utf-8") as f:
                f.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\nAUFTRAG:\n{auftrag}\n\nSTDOUT:\n{r.stdout[-20000:]}\n"
                        f"STDERR:\n{r.stderr[-5000:]}\n")
        except OSError:
            pass
    try:
        daten = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise AusbauFehler(f"Claude Code: {(r.stderr or r.stdout).strip()[:500] or 'keine Antwort'}")
    if daten.get("is_error"):
        raise AusbauFehler(f"Claude Code: {str(daten.get('result') or daten.get('subtype'))[:500]}")
    return daten.get("result") or "", daten.get("total_cost_usd")


def aenderungen_lesen(ordner):
    git(["add", "-A"], ordner)
    stat = git(["diff", "--cached", "--stat"], ordner).stdout.strip()
    diff = git(["diff", "--cached"], ordner).stdout
    dateien = [z for z in git(["diff", "--cached", "--name-only"], ordner).stdout.splitlines() if z.strip()]
    return stat, diff, dateien


# ---------------------------------------------------------------- Hauptablauf

def ausbauen(claude, ordner, auftrag, modell, status, protokoll=None):
    fehlt = voraussetzungen(claude)
    if fehlt:
        raise AusbauFehler("\n".join(fehlt))
    basis = arbeitskopie_vorbereiten(ordner, status)
    python = python_finden(ordner, status)

    status("Ausbau: Claude Code programmiert ... (das dauert meist 2-10 Minuten)")
    text, kosten = claude_ausfuehren(claude, ordner, f"Auftrag des Nutzers:\n{auftrag}", modell, protokoll)
    stat, diff, dateien = aenderungen_lesen(ordner)
    if not dateien:
        raise AusbauFehler("Claude Code hat nichts geaendert.\n\n" + text[:800])

    test_ok, test_text = (None, "Kein Python auf dem PC gefunden - es testet nur GitHub beim Bauen.")
    if python:
        status("Ausbau: Selbsttest laeuft ...")
        test_ok, test_text = selbsttest_ausfuehren(ordner, python)
        if not test_ok:
            status("Ausbau: Selbsttest fehlgeschlagen, Claude Code repariert ...")
            reparatur = (f"Du hast fuer diesen Auftrag bereits Aenderungen gemacht (siehe 'git diff' bzw. die Dateien):\n{auftrag}\n\n"
                         f"Der Selbsttest bzw. die Syntaxpruefung schlaegt jetzt fehl:\n{test_text}\n\n"
                         "Behebe die Fehler, ohne die neue Funktion zu entfernen.")
            text2, kosten2 = claude_ausfuehren(claude, ordner, reparatur, modell, protokoll)
            text = text2 if "TITEL:" in text2 else text
            kosten = (kosten or 0) + (kosten2 or 0)
            stat, diff, dateien = aenderungen_lesen(ordner)
            status("Ausbau: Selbsttest laeuft erneut ...")
            test_ok, test_text = selbsttest_ausfuehren(ordner, python)

    ergebnis = zusammenfassung_parsen(text)
    ergebnis.update({
        "auftrag": auftrag, "basis": basis, "diffstat": stat, "diff": diff, "dateien": dateien,
        "test_ok": test_ok, "test_text": test_text, "kosten": kosten,
        "sensibel": [d for d in dateien if d.startswith(SENSIBLE_DATEIEN)],
    })
    return ergebnis


def veroeffentlichen(ordner, ergebnis, status):
    """Version erhoehen, CHANGELOG ergaenzen, committen und nach GitHub hochladen. Gibt die neue Version zurueck."""
    ordner = Path(ordner)
    status("Veroeffentliche: bereite Commit vor ...")
    git(["add", "-A"], ordner)
    git(["commit", "-q", "-m", f"Ausbau: {ergebnis['titel']}"], ordner)
    git(["fetch", "origin"], ordner)
    r = git(["rebase", "origin/main"], ordner, erlaubt_fehler=True)
    if r.returncode != 0:
        git(["rebase", "--abort"], ordner, erlaubt_fehler=True)
        raise AusbauFehler("Auf GitHub gab es inzwischen andere Aenderungen, die sich mit dem Ausbau ueberschneiden. "
                           "Bitte den Auftrag noch einmal geben.")
    haupt = ordner / "assistent.py"
    code = haupt.read_text(encoding="utf-8")
    neu = version_erhoehen(version_lesen(code))
    haupt.write_text(version_setzen(code, neu), encoding="utf-8")
    log = ordner / "CHANGELOG.md"
    alt = log.read_text(encoding="utf-8") if log.exists() else ""
    log.write_text(changelog_ergaenzen(alt, neu, ergebnis["titel"], ergebnis.get("punkte", [])), encoding="utf-8")
    git(["add", "-A"], ordner)
    git(["commit", "-q", "--amend", "-m", f"{neu}: {ergebnis['titel']}\n\nAuftrag: {ergebnis.get('auftrag', '')[:500]}"], ordner)
    status("Veroeffentliche: lade nach GitHub hoch (beim ersten Mal fragt Git nach deiner GitHub-Anmeldung) ...")
    r = git(["push", "origin", "HEAD:main"], ordner, timeout=600, erlaubt_fehler=True)
    if r.returncode != 0:
        git(["reset", "--hard", "origin/main"], ordner, erlaubt_fehler=True)
        raise AusbauFehler(f"Hochladen fehlgeschlagen: {(r.stderr or r.stdout).strip()[:500]}\n\n"
                           "Ist Git mit deinem GitHub-Konto angemeldet? Der Ausbau wurde verworfen.")
    return neu


def verwerfen(ordner):
    if (Path(ordner) / ".git").exists():
        git(["reset", "--hard", "origin/main"], ordner, erlaubt_fehler=True)
        git(["clean", "-fd", "-e", ".venv"], ordner, erlaubt_fehler=True)
