"""Sichern und Wiederherstellen: alles Persoenliche in eine ZIP-Datei - fuer neuen PC oder Neuinstallation.

In der Sicherung: Einstellungen (ohne Schluessel, ausser ausdruecklich gewuenscht), Gedaechtnis aller Profile,
Erinnerungen, Listen, Ablageorte, Routinen, Profile mit Stimmabdruecken und selbst gebaute Skills.
Nie dabei: Anmeldungen, die an diesen PC gebunden sind (Kalender, Postfach, Spotify, ChatGPT, Twitch, Boxen,
Zugangscode) - die muessen auf einem neuen PC sowieso neu angemeldet werden.
"""

import datetime as dt
import json
import re
import shutil
import zipfile
from pathlib import Path

FORMAT = "jarvis-sicherung-1"
DATEN = ["erinnerungen.json", "listen.json", "ablage.json", "profile.json"]
MUSTER = [r"gedaechtnis_[\w-]+\.json", r"listen[\w-]*\.json"]
NIE = {"spotify_token.json", "chatgpt_token.json", "zugangscode.txt", "kalender_zugang.json", "kalender_google_token.json",
       "google_client.json", "twitch_token.json", "postfach_zugang.json", "boxen.json", "mac_schluessel"}
GEHEIM = re.compile(r"key|token|passw|secret|client_id|pin_hash|pin_salz|cookie", re.I)


def _einstellungen(cfg, mit_schluesseln):
    if mit_schluesseln:
        return dict(cfg)
    return {k: v for k, v in cfg.items() if not GEHEIM.search(k)}


def sichern(ziel, daten_ordner, config_pfad, memory_pfad, skills_ordner=None, mit_schluesseln=False, version=""):
    """Schreibt die Sicherung nach ziel (Datei). Gibt (pfad, liste der Inhalte) zurueck."""
    daten_ordner = Path(daten_ordner)
    inhalt = []
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        try:
            cfg = json.loads(Path(config_pfad).read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
        z.writestr("einstellungen.json", json.dumps(_einstellungen(cfg, mit_schluesseln), ensure_ascii=False, indent=1))
        inhalt.append("Einstellungen" + (" mit Schluesseln" if mit_schluesseln else ""))
        if Path(memory_pfad).exists():
            z.write(memory_pfad, "gedaechtnis.json")
            inhalt.append("Gedaechtnis")
        for datei in sorted(daten_ordner.glob("*.json")):
            name = datei.name
            if name in NIE:
                continue
            if name in DATEN or any(re.fullmatch(m, name) for m in MUSTER):
                z.write(datei, f"daten/{name}")
                inhalt.append(name)
        if skills_ordner and Path(skills_ordner).is_dir():
            for datei in Path(skills_ordner).rglob("*"):
                if datei.is_file() and "__pycache__" not in datei.parts:
                    z.write(datei, "skills/" + datei.relative_to(skills_ordner).as_posix())
            inhalt.append("Skills")
        z.writestr("sicherung.json", json.dumps({"format": FORMAT, "version": version,
                                                 "zeit": dt.datetime.now().isoformat(timespec="seconds"),
                                                 "inhalt": inhalt}, ensure_ascii=False, indent=1))
    return Path(ziel), inhalt


def pruefen(zip_pfad):
    """Gibt die Beschreibung der Sicherung zurueck oder wirft ValueError."""
    try:
        with zipfile.ZipFile(zip_pfad) as z:
            info = json.loads(z.read("sicherung.json"))
            namen = z.namelist()
    except (KeyError, zipfile.BadZipFile, ValueError) as e:
        raise ValueError("Das ist keine Jarvis-Sicherung.") from e
    if info.get("format") != FORMAT:
        raise ValueError("Diese Sicherung ist von einer unbekannten Jarvis-Version.")
    for n in namen:
        if n.startswith("/") or ".." in Path(n).parts or "\\" in n:
            raise ValueError("Die Sicherung enthaelt ungueltige Pfade.")
    return info


def wiederherstellen(zip_pfad, daten_ordner, config_pfad, memory_pfad, skills_ordner=None, vorher_sichern_nach=None):
    """Spielt die Sicherung ein. Vorher wird der jetzige Stand gesichert (vorher_sichern_nach).
    Schluessel, die jetzt eingetragen sind, bleiben erhalten, wenn die Sicherung keine enthaelt."""
    info = pruefen(zip_pfad)
    daten_ordner = Path(daten_ordner)
    if vorher_sichern_nach:
        sichern(vorher_sichern_nach, daten_ordner, config_pfad, memory_pfad, skills_ordner, mit_schluesseln=True)
    with zipfile.ZipFile(zip_pfad) as z:
        neu = json.loads(z.read("einstellungen.json"))
        try:
            alt = json.loads(Path(config_pfad).read_text(encoding="utf-8"))
        except Exception:
            alt = {}
        for k, v in alt.items():
            if GEHEIM.search(k) and k not in neu:
                neu[k] = v                     # eingetragene Schluessel nicht verlieren
        Path(config_pfad).write_text(json.dumps(neu, ensure_ascii=False, indent=1), encoding="utf-8")
        for name in z.namelist():
            if name == "gedaechtnis.json":
                Path(memory_pfad).write_bytes(z.read(name))
            elif name.startswith("daten/"):
                datei = Path(name).name
                if datei in NIE or not (datei in DATEN or any(re.fullmatch(m, datei) for m in MUSTER)):
                    continue
                daten_ordner.mkdir(parents=True, exist_ok=True)
                (daten_ordner / datei).write_bytes(z.read(name))
            elif name.startswith("skills/") and skills_ordner and not name.endswith("/"):
                ziel = Path(skills_ordner) / Path(name).relative_to("skills")
                ziel.parent.mkdir(parents=True, exist_ok=True)
                ziel.write_bytes(z.read(name))
    return info


def standard_name():
    return f"Jarvis-Sicherung-{dt.datetime.now():%Y-%m-%d}.zip"


def entfernen(pfad):
    shutil.rmtree(pfad, ignore_errors=True)
