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


def pcm_aus_mp3(pfad, rate=44100, kanaele=2):
    """MP3 -> 16-bit-PCM (44,1 kHz Stereo kann jedes Ausgabegeraet)."""
    import miniaudio

    ton = miniaudio.decode_file(str(pfad), output_format=miniaudio.SampleFormat.SIGNED16, nchannels=kanaele, sample_rate=rate)
    return ton.samples.tobytes()


def stille_kuerzen(pcm, rate=44100, kanaele=2, vorne_ms=20, hinten_ms=170, schwelle=350):
    """Kuerzt die Stille am Anfang und Ende eines Sprachteils auf eine natuerliche Satzpause.
    Gibt (pcm, abgeschnitten_vorne_ms) zurueck - Letzteres braucht das HUD fuer die Wortmarken."""
    import numpy as np

    x = np.frombuffer(pcm, dtype="<i2")
    x = x[: len(x) // kanaele * kanaele].reshape(-1, kanaele)
    fenster = max(1, rate // 100)                      # 10 ms
    n = len(x) // fenster
    if n == 0:
        return pcm, 0
    laut = np.abs(x[: n * fenster]).max(axis=1).reshape(n, fenster).max(axis=1) > schwelle
    if not laut.any():
        return b"", 0
    erstes = int(np.argmax(laut))
    letztes = n - 1 - int(np.argmax(laut[::-1]))
    a = max(0, erstes * fenster - rate * vorne_ms // 1000)
    b = min(len(x), (letztes + 1) * fenster + rate * hinten_ms // 1000)
    return x[a:b].tobytes(), round(a * 1000 / rate)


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

def _wert(text, einheit, standard, grenze):
    """'10 %', '10', '+10.0%', '−5%' -> '+10%' (Format, das edge-tts verlangt; sonst ValueError 'Invalid rate')."""
    m = re.fullmatch(r"\s*([+\-\u2212]?)\s*(\d+(?:[.,]\d+)?)\s*(?:%|hz)?\s*", str(text or ""), re.I)
    if not m:
        return standard
    zahl = round(float(m.group(2).replace(",", ".")))
    if m.group(1) in ("-", "\u2212"):
        zahl = -zahl
    zahl = max(-grenze, min(grenze, zahl))
    return f"{zahl:+d}{einheit}"


def tempo_wert(text):
    return _wert(text, "%", "+0%", 100)


def hoehe_wert(text):
    return _wert(text, "Hz", "+0Hz", 100)


def fuer_edge(text):
    """Zeichen, an denen edge-tts scheitern kann ('&' wird zu XML-Entitaeten und kann das Aufteilen sprengen)."""
    text = (text or "").replace("&", " und ")
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)


def edge_teil(text, cfg, versuche=2):
    """Ein Teil -> (mp3-Pfad, Wortgrenzen [(offset, dauer, wort)]). Kurze Netzaussetzer: einmal neu versuchen."""
    for versuch in range(versuche):
        try:
            return _edge_teil(text, cfg)
        except (ValueError, TypeError):
            raise
        except Exception:
            if versuch + 1 >= versuche:
                raise
            time.sleep(0.4)


def _edge_teil(text, cfg):
    import edge_tts

    text = fuer_edge(text)
    pfad = os.path.join(tempfile.gettempdir(), f"jarvis_teil_{time.time_ns()}_{threading.get_ident()}.mp3")
    stimme = cfg.get("stimme", "de-DE-FlorianMultilingualNeural")
    optionen = dict(rate=tempo_wert(cfg.get("stimmtempo", "+0%")), pitch=hoehe_wert(cfg.get("stimmhoehe", "+0Hz")))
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


# ================================================================ Windows-Ersatzstimme (ohne Internet)

ERSATZ_SKRIPT = (
    "$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Speech; "
    "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    "$v=$s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'de*' } | Select-Object -First 1; "
    "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; "
    "$s.Rate=[int]$env:JARVIS_ERSATZ_TEMPO; $s.SetOutputToDefaultAudioDevice(); $s.Speak($env:JARVIS_ERSATZ_TEXT)"
)


def ersatz_tempo(woerter_pro_minute):
    """Sprechtempo (Woerter/Minute, 180 = normal) -> SAPI-Rate -10..10."""
    try:
        return max(-10, min(10, round((float(woerter_pro_minute) - 180) / 18)))
    except (TypeError, ValueError):
        return 0


def ersatzstimme(text, woerter_pro_minute=180, stopp=None):
    """Windows-Stimme in einem EIGENEN Prozess: kann nie das Programm einfrieren (pyttsx3/SAPI im Thread konnte
    haengenbleiben), ist per stopp abbrechbar und hat ein Zeitlimit. Text nur per Umgebungsvariable."""
    import subprocess

    text = (text or "").strip()
    if not text:
        return True
    umgebung = dict(os.environ, JARVIS_ERSATZ_TEXT=text[:4000], JARVIS_ERSATZ_TEMPO=str(ersatz_tempo(woerter_pro_minute)))
    try:
        p = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                              ERSATZ_SKRIPT], env=umgebung, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=0x08000000 if os.name == "nt" else 0)
    except OSError:
        return False
    frist = time.time() + 20 + len(text) / 6          # grob: 6 Zeichen pro Sekunde plus Startzeit
    try:
        while p.poll() is None:
            if (stopp is not None and stopp.is_set()) or time.time() > frist:
                p.kill()
                break
            time.sleep(0.05)
    finally:
        try:
            p.wait(timeout=2)
        except Exception:
            pass
    return p.returncode == 0
