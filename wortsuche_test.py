"""Test fuer eigene Aktivierungswoerter: echte Modell-Erkennung mit kurzen Sprachproben (ohne Internet)."""
import wave
from pathlib import Path

import numpy as np

import wortsuche


def _wav(pfad):
    with wave.open(str(pfad)) as w:
        assert w.getframerate() == 16000 and w.getsampwidth() == 2
        return w.readframes(w.getnframes())


def pruefen(modell_ordner, testdaten):
    testdaten = Path(testdaten)
    # Woerter aufbereiten
    assert wortsuche.wort_normalisieren(" Hey, Mäx! ") == "HEY MAEX"
    for schlecht in ("", "!!", "Max", "a b c d e"):
        try:
            wortsuche.wort_normalisieren(schlecht)
            raise AssertionError(schlecht)
        except wortsuche.WortFehler:
            pass
    assert "sicherer" in wortsuche.hinweis("Jarvi") and "ungefaehr" in wortsuche.hinweis("Hey Schatz")
    assert wortsuche.hinweis("Hey Max") == ""
    assert wortsuche.schwelle(100) < wortsuche.schwelle(50) < wortsuche.schwelle(0)
    assert wortsuche.schwelle(50, sprechend=True) > wortsuche.schwelle(50)

    probe, ohne = _wav(testdaten / "wort_probe.wav"), _wav(testdaten / "wort_ohne.wav")   # "... lovely child ..."
    ws = wortsuche.Wortsucher(modell_ordner, "Lovely Child", 50)
    assert ws.tokens.startswith("\u2581") and ws.marke == "LOVELY_CHILD"
    # im Mikrofon-Takt (1280 Samples) wie im echten Betrieb
    treffer = sum(ws.pruefen(probe[i:i + 2560]) for i in range(0, len(probe), 2560))
    treffer += ws.pruefen(bytes(16000))
    assert treffer == 1, treffer
    assert not any(ws.pruefen(ohne[i:i + 2560]) for i in range(0, len(ohne), 2560))       # fremde Rede
    assert ws.zaehlen(bytes(32000 * 3), wortsuche.SCHWELLE_MIN) == 0                       # Stille
    assert wortsuche.Wortsucher(modell_ordner, "Hey Max", 100).zaehlen(probe + ohne, wortsuche.SCHWELLE_MIN) == 0

    # Feinabstimmung: dreimal gesagt, dazwischen Pause, plus normales Reden
    pause = bytes(16000)
    dreimal = pause.join([probe] * 3) + pause
    wert, text = ws.abstimmen(dreimal, 3, stoerung=ohne)
    assert wert is not None and 10 <= wert <= 95 and "3 von 3" in text, (wert, text)
    assert ws.zaehlen(dreimal, wortsuche.schwelle(wert)) == 3
    wert, text = wortsuche.Wortsucher(modell_ordner, "Hey Max", 50).abstimmen(dreimal, 3)
    assert wert is None and "0 von 3" in text
    leise = (np.frombuffer(probe, dtype=np.int16) // 20).astype(np.int16).tobytes()
    assert ws.zaehlen(leise, wortsuche.schwelle(100)) <= 1
    return True


if __name__ == "__main__":
    import sys
    ordner = wortsuche.modell_sicherstellen([], sys.argv[1] if len(sys.argv) > 1 else "modelle")
    print("OK" if pruefen(ordner, Path(__file__).parent / "testdaten") else "FEHLER")
