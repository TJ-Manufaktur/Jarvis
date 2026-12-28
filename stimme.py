"""Sprachausgabe in Teilen: der erste Satz klingt schon, waehrend die naechsten noch erzeugt werden.

Stimme: Microsoft-Online-Stimme (edge-tts) - kostenlos, unbegrenzt.
Ausserdem: Aussprache-Woerterbuch ('1LIVE = Einslaif').
"""

import asyncio
import os
import re
import tempfile
import threading
import time

# ================================================================ Text in sprechbare Teile

def teile(text, erster=80, rest=260):
    """Erster Teil moeglichst kurz (schneller Start), danach groessere Teile - immer an Satzgrenzen."""
    saetze = [s.strip() for s in re.split(r"(?<=[.!?…])(?<!\d\.)\s+(?=[A-ZÄÖÜ0-9\"„(])", text or "") if s.strip()]
    ergebnis, aktuell = [], ""
    for satz in saetze:
        grenze = erster if not ergebnis else rest
        if aktuell and len(aktuell) + 1 + len(satz) > grenze:
            ergebnis.append(aktuell)
            aktuell = satz
        else:
            aktuell = f"{aktuell} {satz}".strip()
        if not ergebnis and len(aktuell) >= erster:
            ergebnis.append(aktuell)
            aktuell = ""
    if aktuell:
        ergebnis.append(aktuell)
    return ergebnis


# ================================================================ Aussprache-Woerterbuch

def woerterbuch_lesen(text):
    """'1LIVE = Einslive' (eine Zeile pro Wort) -> [(muster, ersatz)]."""
    eintraege = []
    for zeile in (text or "").splitlines():
        if "=" not in zeile or zeile.strip().startswith("#"):
            continue
        wort, aussprache = (x.strip() for x in zeile.split("=", 1))
        if wort and aussprache and len(wort) <= 60:
            eintraege.append((re.compile(rf"(?<![\wÄÖÜäöüß]){re.escape(wort)}(?![\wÄÖÜäöüß])", re.I), aussprache[:80]))
    return eintraege


def aussprache_anwenden(text, eintraege):
    for muster, ersatz in eintraege:
        text = muster.sub(ersatz, text)
    return text


def marken_schaetzen(teil, laenge_ms):
    """Ohne Wortgrenzen (lokale Stimme): Zeit nach Wortlaenge verteilen -> [[start_ms, dauer_ms, von, bis]]."""
    woerter = [(m.start(), m.end()) for m in re.finditer(r"\S+", teil)]
    gewicht = [b - a + 2 for a, b in woerter]
    summe, zeit, marken = sum(gewicht) or 1, 0.0, []
    for (a, b), g in zip(woerter, gewicht):
        dauer = laenge_ms * g / summe
        marken.append([round(zeit), max(1, round(dauer)), a, b])
        zeit += dauer
    return marken or [[0, max(1, laenge_ms), 0, len(teil)]]


# ================================================================ Microsoft-Stimme (edge-tts)

def edge_teil(text, cfg):
    """Ein Teil -> (mp3-Pfad, Wortgrenzen [(offset, dauer, wort)])."""
    import edge_tts

    pfad = os.path.join(tempfile.gettempdir(), f"jarvis_teil_{time.time_ns()}_{threading.get_ident()}.mp3")
    stimme = cfg.get("stimme", "de-DE-FlorianMultilingualNeural")
    optionen = dict(rate=cfg.get("stimmtempo", "+0%"), pitch=cfg.get("stimmhoehe", "+0Hz"))
    try:
        kommunikation = edge_tts.Communicate(text, stimme, boundary="WordBoundary", **optionen)
    except TypeError:
        kommunikation = edge_tts.Communicate(text, stimme, **optionen)
    roh = []

    async def holen():
        with open(pfad, "wb") as datei:
            async for teil in kommunikation.stream():
                if teil["type"] == "audio":
                    datei.write(teil["data"])
                elif teil["type"] == "WordBoundary":
                    roh.append((teil.get("offset", 0), teil.get("duration", 0), teil.get("text", "")))

    asyncio.run(holen())
    return pfad, roh
