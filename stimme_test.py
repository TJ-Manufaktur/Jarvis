"""Test der Sprachausgabe-Bausteine ohne Internet und ohne Modell (Teile, Woerterbuch, Laden mit Pruefsumme)."""

import hashlib
import io
import tempfile
from pathlib import Path

import stimme as sm


class _Antwort:
    def __init__(self, daten):
        self.daten, self.headers = daten, {"Content-Length": str(len(daten))}

    def raise_for_status(self):
        pass

    def iter_content(self, n):
        f = io.BytesIO(self.daten)
        while True:
            b = f.read(n)
            if not b:
                return
            yield b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Http:
    def __init__(self, inhalte):
        self.inhalte = inhalte

    def get(self, url, **k):
        return _Antwort(self.inhalte[url])


def pruefen():
    # Teile: erster kurz, an Satzgrenzen, nichts geht verloren
    text = "Guten Abend. Alle Systeme laufen. " + "Das ist ein laengerer Satz ueber das Wetter morgen frueh. " * 6
    t = sm.teile(text)
    assert len(t) >= 2 and len(t[0]) <= 120 and " ".join(t).split() == text.split(), t
    assert sm.teile("Kurz.") == ["Kurz."] and sm.teile("") == []
    assert sm.teile("Es ist 3. Mai. Danach kommt mehr.")[0].startswith("Es ist 3.")
    # Woerterbuch: ganze Woerter, Gross/Klein egal
    w = sm.woerterbuch_lesen("1LIVE = Einslaif\n# Kommentar\nkaputt\nWDR = We De Er")
    assert len(w) == 2
    assert sm.aussprache_anwenden("Auf 1live und WDR, nicht WDRX.", w) == "Auf Einslaif und We De Er, nicht WDRX."
    assert "Sör" in sm.aussprache_anwenden("Guten Abend, Sir.", sm._LOKAL_REGELN)
    assert sm.tempo_aus({"stimmtempo": "+5%"}) == 1.05 and sm.tempo_aus({"stimmtempo": "quatsch"}) == 1.0
    assert sm.ist_lokal("lokal:martin") and not sm.ist_lokal("de-DE-FlorianMultilingualNeural")
    m = sm.marken_schaetzen("Hallo du da", 1000)
    assert len(m) == 3 and m[0][2:] == [0, 5] and m[-1][2:] == [9, 11] and abs(m[-1][0] + m[-1][1] - 1000) <= 2
    pcm = (b"\x00\x10" * 2400)
    assert len(sm.umrechnen(pcm, 24000, 22050)) == 2 * 2205
    # Alle Stimmen haben feste Pruefsummen
    for info in sm.LOKALE_STIMMEN.values():
        for url, sha, groesse in (info["modell"], info["stimmen"]):
            assert url.startswith("https://huggingface.co/") and len(sha) == 64 and groesse > 0
    # Laden: richtige Pruefsumme -> Datei da; falsche -> verworfen
    with tempfile.TemporaryDirectory() as ordner:
        alt = dict(sm.LOKALE_STIMMEN["lokal:anna"])
        try:
            m, v = b"modell" * 100, b"stimme" * 50
            sm.LOKALE_STIMMEN["lokal:anna"] = dict(alt, modell=("https://huggingface.co/x/m.onnx", hashlib.sha256(m).hexdigest(), len(m)),
                                                   stimmen=("https://huggingface.co/x/v.bin", hashlib.sha256(v).hexdigest(), len(v)))
            http = _Http({"https://huggingface.co/x/m.onnx": m, "https://huggingface.co/x/v.bin": v})
            sm.lokal_laden(ordner, "lokal:anna", http=http)
            assert sm.lokal_vorhanden(ordner, "lokal:anna")
            boese = Path(ordner) / "b"
            http.inhalte["https://huggingface.co/x/m.onnx"] = b"manipuliert"
            try:
                sm.lokal_laden(boese, "lokal:anna", http=http)
                raise AssertionError("falsche Pruefsumme wurde akzeptiert")
            except RuntimeError:
                pass
            assert not sm.lokal_vorhanden(boese, "lokal:anna")
        finally:
            sm.LOKALE_STIMMEN["lokal:anna"] = alt
    return True


if __name__ == "__main__":
    print("BESTANDEN" if pruefen() else "FEHLER")
