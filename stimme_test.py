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
    return True


if __name__ == "__main__":
    print("BESTANDEN" if pruefen() else "FEHLER")
