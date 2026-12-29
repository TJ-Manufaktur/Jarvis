"""Fehlerbericht fuer den Support: eine ZIP-Datei mit Protokoll, Selbsttest und technischen Einstellungen.

Nie dabei: Schluessel, Tokens, Passwoerter, PIN, Zugangscode, Gedaechtnis, Routinen, Listen, Kalender, Stimmprofile.
Persoenliches wird nicht mitgeschickt, auch nicht teilweise. Der Nutzer sieht die Datei und entscheidet selbst, ob er
sie weitergibt - Jarvis verschickt nichts.
"""

import datetime as dt
import json
import os
import platform
import re
import zipfile
from pathlib import Path

GEHEIM = re.compile(r"key|token|passw|secret|pin|code|salz|hash|client_id|zugang|cookie|auth", re.I)
PERSOENLICH = {"anrede", "charakter", "eigene_persoenlichkeit", "wetter_ort", "ha_person", "routinen", "radio_favoriten",
               "radio_letzter", "ha_url", "eigenes_wort", "twitch_befehl", "name", "bundesland", "kanal", "twitch_kanal", "mac_adresse"}
# Zeichenfolgen, die im Protokoll wie Geheimnisse aussehen (lange Tokens, Bearer, E-Mail-Adressen)
MUSTER = [
    (re.compile(r"(?i)\bbearer\s+[^\s\"',;]+"), "Bearer [entfernt]"),
    (re.compile(r"(?i)(token|key|passwort|password|secret|authorization)([\"' :=]+)[^\s\"',;]+"), r"\1\2[entfernt]"),
    (re.compile(r"\b[A-Za-z0-9_\-]{32,}\b"), "[langer Wert entfernt]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[E-Mail entfernt]"),
    (re.compile(r"(?i)(c:\\users\\)[^\\\s]+"), r"\1[Benutzer]"),
]


def bereinigen(text):
    for muster, ersatz in MUSTER:
        text = muster.sub(ersatz, text)
    return text


def technische_einstellungen(cfg):
    sauber = {}
    for k, v in (cfg or {}).items():
        if GEHEIM.search(k) or k in PERSOENLICH or k.startswith(("profil", "pin")):
            continue
        if isinstance(v, (dict, list)):
            continue
        if isinstance(v, str) and len(v) > 80:
            v = v[:20] + "..."
        sauber[k] = v
    return sauber


def erstellen(ziel_ordner, daten_ordner, cfg, version, selbsttest_bericht="", geraete=None):
    """Schreibt die ZIP-Datei und gibt den Pfad zurueck."""
    ziel_ordner, daten_ordner = Path(ziel_ordner), Path(daten_ordner)
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    pfad = ziel_ordner / f"Jarvis-Fehlerbericht-{dt.datetime.now():%Y-%m-%d_%H-%M}.zip"
    info = {
        "jarvis_version": version, "zeit": dt.datetime.now().isoformat(timespec="seconds"),
        "windows": platform.platform(), "python": platform.python_version(),
        "geraete": geraete or {}, "einstellungen": technische_einstellungen(cfg),
    }
    with zipfile.ZipFile(pfad, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("info.json", json.dumps(info, ensure_ascii=False, indent=1))
        log = daten_ordner / "jarvis_fehler.log"
        if log.exists():
            try:
                roh = log.read_bytes()[-400_000:].decode("utf-8", errors="replace")
                z.writestr("jarvis_fehler.log", bereinigen(roh))
            except OSError:
                pass
        if selbsttest_bericht:
            z.writestr("selbsttest.txt", bereinigen(selbsttest_bericht))
        z.writestr("LIESMICH.txt", "Dieser Bericht enthaelt keine Passwoerter, Schluessel, Gedaechtnis, Routinen oder Listen.\n"
                                   "Bitte nur an die Person schicken, die dir Jarvis gegeben hat.\n")
    return pfad


def desktop():
    pfad = Path(os.path.expanduser("~")) / "Desktop"
    return pfad if pfad.exists() else Path(os.path.expanduser("~"))
