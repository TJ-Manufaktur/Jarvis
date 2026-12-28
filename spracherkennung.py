"""Spracherkennung in drei Stufen:

- google: wie bisher (kostenlose Google-Spracherkennung, braucht Internet, Saetze gehen zu Google)
- klein:  lokal mit Whisper base (int8, ca. 200 MB Download) - schnell, auch fuer schwaechere Rechner
- genau:  lokal mit Whisper small (int8, ca. 640 MB Download) - versteht Deutsch deutlich besser, fuer PC/Mini-PC

Lokal heisst: nichts verlaesst den PC. Die Modelle kommen von den offiziellen sherpa-onnx-Releases auf GitHub,
sind per SHA-256 festgelegt und werden erst geladen, wenn jemand die Stufe waehlt.
"""

import hashlib
import os
import re
import tarfile
import tempfile
import threading
import time
from pathlib import Path

STUFEN = {
    "google": {"name": "Google (online)", "groesse": 0},
    "klein": {"name": "Lokal klein (schnell)", "modell": "base", "groesse": 207557382,
              "sha256": "911b2083efd7c0dca2ac3b358b75222660dc09fb716d64fbfc417ba6c99ff3de"},
    "genau": {"name": "Lokal genau (besser im Deutschen)", "modell": "small", "groesse": 639387718,
              "sha256": "486a46afbb7ba798507190ffe02fea2dd726049af212e774537efac6afb210a6"},
}
URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-{m}.tar.bz2"
RATE = 16000

# Saetze, die Whisper bei Stille oder Rauschen gern "hoert" (Untertitel aus den Trainingsdaten)
_ERFUNDEN = re.compile(r"^(untertitel|copyright|vielen dank(?: fuers? zuschauen)?|danke fuers? zuschauen|tschuess|"
                       r"bis zum naechsten mal|swr|zdf|ard|amara|thank you|thanks for watching|you)\b", re.I)

_ERKENNER = {}
_LOCK = threading.Lock()


class ModellFehlt(RuntimeError):
    pass


def ordner(basis, stufe):
    return Path(basis) / f"stt-{stufe}"


def dateien(basis, stufe):
    m = STUFEN[stufe]["modell"]
    o = ordner(basis, stufe)
    return {"encoder": o / f"{m}-encoder.int8.onnx", "decoder": o / f"{m}-decoder.int8.onnx", "tokens": o / f"{m}-tokens.txt"}


def vorhanden(basis, stufe):
    return stufe == "google" or all(p.exists() and p.stat().st_size > 0 for p in dateien(basis, stufe).values())


def laden(basis, stufe, fortschritt=lambda text: None, abbrechen=None, http=None):
    """Laedt das Modell (Pruefsumme!) und entpackt nur die drei noetigen Dateien. Gibt den Ordner zurueck."""
    if stufe == "google" or vorhanden(basis, stufe):
        return ordner(basis, stufe)
    import requests

    http = http or requests
    info = STUFEN[stufe]
    tmp = Path(tempfile.gettempdir()) / f"jarvis-stt-{stufe}.tar.bz2"
    h = hashlib.sha256()
    with http.get(URL.format(m=info["modell"]), stream=True, timeout=(15, 120)) as r:
        r.raise_for_status()
        gesamt = int(r.headers.get("Content-Length") or info["groesse"])
        fertig, letzte = 0, 0
        with open(tmp, "wb") as f:
            for stueck in r.iter_content(1 << 20):
                if abbrechen is not None and abbrechen.is_set():
                    f.close()
                    tmp.unlink(missing_ok=True)
                    raise RuntimeError("Download abgebrochen.")
                f.write(stueck)
                h.update(stueck)
                fertig += len(stueck)
                prozent = fertig * 100 // max(1, gesamt)
                if prozent != letzte:
                    letzte = prozent
                    fortschritt(f"Spracherkennung wird geladen ... {prozent} % von {gesamt // 1_000_000} MB")
    if h.hexdigest() != info["sha256"]:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("Pruefsumme des Sprachmodells stimmt nicht - Download verworfen.")
    fortschritt("Spracherkennung wird entpackt ...")
    ziel = ordner(basis, stufe)
    ziel.mkdir(parents=True, exist_ok=True)
    gesucht = {p.name for p in dateien(basis, stufe).values()}
    with tarfile.open(tmp, "r:bz2") as tar:
        for mitglied in tar:
            name = os.path.basename(mitglied.name)
            if mitglied.isfile() and name in gesucht:
                quelle = tar.extractfile(mitglied)
                teil = ziel / (name + ".teil")
                with open(teil, "wb") as f:
                    while True:
                        block = quelle.read(1 << 20)
                        if not block:
                            break
                        f.write(block)
                teil.replace(ziel / name)
    tmp.unlink(missing_ok=True)
    if not vorhanden(basis, stufe):
        raise RuntimeError("Das Sprachmodell ist unvollstaendig.")
    fortschritt("Spracherkennung ist bereit.")
    return ziel


def loeschen(basis, stufe):
    import shutil

    shutil.rmtree(ordner(basis, stufe), ignore_errors=True)
    _ERKENNER.pop((str(basis), stufe), None)


def _erkenner(basis, stufe, sprache):
    schluessel = (str(basis), stufe, sprache)
    with _LOCK:
        if schluessel not in _ERKENNER:
            if not vorhanden(basis, stufe):
                raise ModellFehlt(f"Das Modell fuer '{STUFEN[stufe]['name']}' ist noch nicht geladen.")
            import sherpa_onnx

            d = dateien(basis, stufe)
            _ERKENNER[schluessel] = sherpa_onnx.OfflineRecognizer.from_whisper(
                encoder=str(d["encoder"]), decoder=str(d["decoder"]), tokens=str(d["tokens"]),
                language=sprache, task="transcribe", num_threads=max(1, min(4, (os.cpu_count() or 2) - 1)))
        return _ERKENNER[schluessel]


def vorladen(basis, stufe, sprache="de"):
    """Modell im Hintergrund laden, damit die erste Frage nicht laenger dauert."""
    if stufe != "google" and vorhanden(basis, stufe):
        threading.Thread(target=lambda: _erkenner(basis, stufe, sprache), daemon=True).start()


def erkennen(pcm, basis, stufe, sprache="de"):
    """16-bit-PCM (16 kHz mono) -> Text. Wirft ValueError, wenn nichts Verwertbares erkannt wurde."""
    import numpy as np

    werte = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
    if not len(werte) or float(np.sqrt(np.mean(werte ** 2))) < 0.003:
        raise ValueError("nichts erkannt")          # Stille: Whisper wuerde sonst etwas erfinden
    erkenner = _erkenner(basis, stufe, sprache)
    strom = erkenner.create_stream()
    strom.accept_waveform(RATE, werte)
    erkenner.decode_stream(strom)
    text = re.sub(r"\s+", " ", strom.result.text or "").strip()
    pegel = float(np.sqrt(np.mean(werte ** 2))) if len(werte) else 0.0
    if not text or (pegel < 0.01 and _ERFUNDEN.match(text)) or re.fullmatch(r"[\W_]*", text):
        raise ValueError("nichts erkannt")
    return text


def rechner_messen():
    """Grobe Messung ohne Download: wie viele Rechenoperationen schafft der PC? -> Vorschlag fuer die Stufe."""
    import numpy as np

    a = np.random.default_rng(1).standard_normal((384, 384)).astype(np.float32)
    b = a.copy()
    a @ b                                   # aufwaermen
    start, runden = time.perf_counter(), 0
    while time.perf_counter() - start < 0.6:
        a @ b
        runden += 1
    gflops = runden * 2 * 384 ** 3 / (time.perf_counter() - start) / 1e9
    kerne = os.cpu_count() or 1
    if gflops >= 40 and kerne >= 4:
        stufe = "genau"
    elif gflops >= 8:
        stufe = "klein"
    else:
        stufe = "google"
    return {"gflops": round(gflops, 1), "kerne": kerne, "vorschlag": stufe}


def vorschlag_text(messung):
    s = messung["vorschlag"]
    if s == "genau":
        return "Dein PC ist schnell genug fuer 'Lokal genau': am besten im Deutschen und nichts verlaesst den PC."
    if s == "klein":
        return "Fuer deinen PC passt 'Lokal klein': schnell und privat, versteht Deutsch etwas schlechter als 'genau'."
    return "Dein PC ist fuer lokale Erkennung eher langsam. 'Google (online)' ist hier die schnellere Wahl."
