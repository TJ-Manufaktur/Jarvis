"""Test der Sprachausgabe-Bausteine ohne Internet (Teile, Aussprache-Woerterbuch, geschaetzte Wortmarken)."""

import stimme as sm


def pruefen():
    # Teile: erster kurz, an Satzgrenzen, nichts geht verloren
    text = "Guten Abend. Alle Systeme laufen. " + "Das ist ein laengerer Satz ueber das Wetter morgen frueh. " * 6
    t = sm.teile(text)
    assert len(t) >= 2 and len(t[0]) <= 120 and " ".join(t).split() == text.split(), t
    assert sm.teile("Kurz.") == ["Kurz."] and sm.teile("") == []
    assert sm.teile("Es ist der 3. Mai. Danach kommt mehr.") == ["Es ist der 3. Mai. Danach kommt mehr."]
    # Woerterbuch: ganze Woerter, Gross/Klein egal
    w = sm.woerterbuch_lesen("1LIVE = Einslaif\n# Kommentar\nkaputt\nWDR = We De Er")
    assert len(w) == 2
    assert sm.aussprache_anwenden("Auf 1live und WDR, nicht WDRX.", w) == "Auf Einslaif und We De Er, nicht WDRX."
    m = sm.marken_schaetzen("Hallo du da", 1000)
    assert len(m) == 3 and m[0][2:] == [0, 5] and m[-1][2:] == [9, 11] and abs(m[-1][0] + m[-1][1] - 1000) <= 2
    # Stille an den Raendern kuerzen (vorne fast ganz, hinten auf eine Satzpause)
    import numpy as np

    rate = 44100
    stille, ton = np.zeros((rate // 2, 2), "<i2"), np.full((rate, 2), 3000, "<i2")
    pcm, vorne = sm.stille_kuerzen(np.concatenate([stille, ton, stille]).tobytes(), rate, 2)
    dauer = len(pcm) / 4 / rate * 1000
    assert 470 <= vorne <= 490 and 1150 <= dauer <= 1220, (vorne, dauer)
    assert sm.stille_kuerzen(stille.tobytes(), rate, 2) == (b"", 0)
    # Tempo/Hoehe aus Freitextfeldern immer im Format, das edge-tts verlangt (sonst ValueError 'Invalid rate')
    assert [sm.tempo_wert(x) for x in ("+5%", "10", "10 %", "-5%", "\u22128%", "+7,6%", "abc", None, "300%")] == \
        ["+5%", "+10%", "+10%", "-5%", "-8%", "+8%", "+0%", "+0%", "+100%"]
    assert [sm.hoehe_wert(x) for x in ("-6Hz", "-6 hz", "6", "+0Hz", "tief")] == ["-6Hz", "-6Hz", "+6Hz", "+0Hz", "+0Hz"]
    assert sm.fuer_edge("Tom & Jerry\x07") == "Tom  und  Jerry "
    import edge_tts

    for x in ("10", "-6 hz", "abc"):   # edge-tts nimmt die bereinigten Werte an
        edge_tts.Communicate("Test", "de-DE-FlorianMultilingualNeural", rate=sm.tempo_wert(x), pitch=sm.hoehe_wert(x))
    # Ersatzstimme laeuft in einem eigenen Prozess: Stopp und Zeitlimit greifen, nichts friert ein
    assert sm.ersatz_tempo(180) == 0 and sm.ersatz_tempo(400) == 10 and sm.ersatz_tempo("x") == 0
    import threading
    import time

    stopp = threading.Event()
    stopp.set()
    start = time.time()
    sm.ersatzstimme("Das ist ein Test der Ersatzstimme. " * 5, 180, stopp)
    assert time.time() - start < 5
    assert sm.ersatzstimme("", 180) is True
    return True


if __name__ == "__main__":
    print("BESTANDEN" if pruefen() else "FEHLER")
