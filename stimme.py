"""Sprachausgabe in Teilen: der erste Satz klingt schon, waehrend die naechsten noch erzeugt werden.

Zwei Wege:
- Microsoft-Online-Stimme (edge-tts), wie bisher - kostenlos, unbegrenzt.
- Lokale Stimme (Kokoro, deutsch, laeuft ohne Grafikkarte) - BETA. Modelle bei Bedarf von Hugging Face,
  per SHA-256 festgelegt. Kein Nachahmen echter Personen: nur die veroeffentlichten Stimmen der Modelle.
Ausserdem: Aussprache-Woerterbuch ('1LIVE = Einslive'), gilt fuer beide Wege.
"""

import asyncio
import hashlib
import os
import re
import tempfile
import threading
import time
from pathlib import Path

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


# ================================================================ Lokale Stimme (Kokoro, deutsch) - BETA

LOKALE_STIMMEN = {
    "lokal:martin": {
        "name": "Martin (lokal, ohne Internet - Beta)", "stimme": "martin",
        "modell": ("https://huggingface.co/Godelaune/Kokoro-82M-ONNX-German-Martin/resolve/main/kokoro-martin.onnx",
                   "c302f1d8bc7adf40a842cb550e18c39a5026bdb1afdd29dbb700b501cb49276b", 325512630),
        "stimmen": ("https://huggingface.co/Godelaune/Kokoro-82M-ONNX-German-Martin/resolve/main/voices-martin.npz",
                    "5b9c8553398d7abf67498ce500c186cefaa7b68fed3e3d415da5380670105acd", 522506),
        "lizenz": "Apache-2.0 (kikiri-tts, synthetische Stimme)",
    },
    "lokal:anna": {
        "name": "Anna (lokal, ohne Internet - Beta)", "stimme": "df_anna",
        "modell": ("https://huggingface.co/ovas10/kokoro-82m-german-onnx/resolve/main/onnx/model.onnx",
                   "5dc93a63c901e40eae8d3d75010ca29e616bae4c4320a057992fc9634f5aac84", 325537172),
        "stimmen": ("https://huggingface.co/ovas10/kokoro-82m-german-onnx/resolve/main/voices/df_anna.bin",
                    "d583ccff3cdca2f7fae535cb998ac07e9fcb90f09737b9a41fa2734ec44a8f0b", 522240),
        "lizenz": "Apache-2.0 (Software Mansion, Kokoro-82M)",
    },
}
LOKAL_RATE = 24000
_LOKAL_REGELN = []
_KOKORO = {}
_LOCK = threading.Lock()


# Die lokalen Stimmen lesen englische Woerter deutsch - die haeufigsten hier lautschriftlich
LOKAL_AUSSPRACHE = "Sir = Sör\nJarvis = Dschaarwis\nOK = Okay\nSmart Home = Smaart Hom\nSpotify = Spottifai\nWLAN = We Lan"


def ist_lokal(stimme):
    return str(stimme or "").startswith("lokal:")


def lokal_ordner(basis, stimme):
    return Path(basis) / f"stimme-{stimme.split(':', 1)[1]}"


def _dateien(basis, stimme):
    o = lokal_ordner(basis, stimme)
    info = LOKALE_STIMMEN[stimme]
    return o / Path(info["modell"][0]).name, o / Path(info["stimmen"][0]).name


def lokal_vorhanden(basis, stimme):
    if stimme not in LOKALE_STIMMEN:
        return False
    return all(p.exists() and p.stat().st_size > 0 for p in _dateien(basis, stimme))


def lokal_laden(basis, stimme, fortschritt=lambda t: None, http=None):
    """Laedt Modell und Stimmdatei mit Pruefsumme. Ohne festgelegte Pruefsumme wird nichts geladen."""
    import requests

    http = http or requests
    info = LOKALE_STIMMEN[stimme]
    ordner = lokal_ordner(basis, stimme)
    ordner.mkdir(parents=True, exist_ok=True)
    for (url, sha, groesse), ziel in zip((info["modell"], info["stimmen"]), _dateien(basis, stimme)):
        if ziel.exists() and ziel.stat().st_size > 0:
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", sha or ""):
            raise RuntimeError("Fuer diese Stimme ist noch keine Pruefsumme hinterlegt.")
        teil = ziel.with_suffix(ziel.suffix + ".teil")
        h = hashlib.sha256()
        with http.get(url, stream=True, timeout=(15, 120)) as r:
            r.raise_for_status()
            gesamt = int(r.headers.get("Content-Length") or groesse)
            fertig, letzte = 0, -1
            with open(teil, "wb") as f:
                for stueck in r.iter_content(1 << 20):
                    f.write(stueck)
                    h.update(stueck)
                    fertig += len(stueck)
                    prozent = fertig * 100 // max(1, gesamt)
                    if prozent != letzte:
                        letzte = prozent
                        fortschritt(f"Stimme wird geladen ... {prozent} % von {gesamt // 1_000_000} MB")
        if h.hexdigest() != sha:
            teil.unlink(missing_ok=True)
            raise RuntimeError("Pruefsumme der Stimme stimmt nicht - Download verworfen.")
        teil.replace(ziel)
    fortschritt("Lokale Stimme ist bereit.")
    return ordner


def _kokoro(basis, stimme):
    with _LOCK:
        if stimme not in _KOKORO:
            if not lokal_vorhanden(basis, stimme):
                raise RuntimeError("Die lokale Stimme ist noch nicht geladen.")
            from kokoro_onnx import Kokoro

            modell, stimmen = _dateien(basis, stimme)
            if stimmen.suffix == ".bin":
                # einzelne Stimme als rohe float32-Matrix [510, 256] -> npz, wie kokoro-onnx es erwartet
                import numpy as np

                npz = stimmen.with_suffix(".npz")
                if not npz.exists():
                    roh = np.fromfile(stimmen, dtype=np.float32).reshape(-1, 1, 256)
                    np.savez(npz, **{LOKALE_STIMMEN[stimme]["stimme"]: roh})
                stimmen = npz
            _KOKORO[stimme] = Kokoro(str(modell), str(stimmen))
        return _KOKORO[stimme]


def lokal_vorladen(basis, stimme):
    if ist_lokal(stimme) and lokal_vorhanden(basis, stimme):
        threading.Thread(target=lambda: _kokoro(basis, stimme), daemon=True).start()


def lokal_teil(text, basis, stimme, tempo=1.0):
    """Ein Teil -> 16-bit-PCM (24 kHz mono)."""
    import numpy as np

    text = aussprache_anwenden(text, _LOKAL_REGELN)

    k = _kokoro(basis, stimme)
    audio, rate = k.create(text, voice=LOKALE_STIMMEN[stimme]["stimme"], speed=tempo, lang="de")
    if rate != LOKAL_RATE:
        n = int(len(audio) * LOKAL_RATE / rate)
        audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio)
    return (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()


def umrechnen(pcm, von, nach):
    """16-bit-PCM mono von einer Abtastrate auf eine andere (lineare Interpolation)."""
    if von == nach or not pcm:
        return pcm
    import numpy as np

    x = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    n = int(len(x) * nach / von)
    y = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
    return np.clip(y, -32768, 32767).astype("<i2").tobytes()


def tempo_aus(cfg):
    """'+5%' -> 1.05 (fuer die lokale Stimme)."""
    m = re.fullmatch(r"\s*([+-]?\d+)\s*%\s*", str(cfg.get("stimmtempo") or "+0%"))
    return max(0.7, min(1.4, 1 + int(m.group(1)) / 100)) if m else 1.0


def lokal_messen(basis, stimme, text="Guten Abend. Das ist ein kurzer Test, wie schnell ich auf diesem Rechner spreche."):
    """Echtzeitfaktor: Rechenzeit / Sprechdauer (unter 0,5 ist fluessig)."""
    _kokoro(basis, stimme)
    start = time.perf_counter()
    pcm = lokal_teil(text, basis, stimme)
    dauer = len(pcm) / 2 / LOKAL_RATE
    return round((time.perf_counter() - start) / max(0.1, dauer), 2)


_LOKAL_REGELN.extend(woerterbuch_lesen(LOKAL_AUSSPRACHE))
