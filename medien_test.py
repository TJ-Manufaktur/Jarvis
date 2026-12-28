"""Tests fuer medien.py, schnell.py, benannte Timer und Routinen - ohne Internet (wird vom Selbsttest genutzt)."""
import datetime as dt
import tempfile
import wave
from pathlib import Path

import alltag
import medien
import schnell


class _R:
    def __init__(self, daten=None, inhalt=b""):
        self._d, self.content = daten, inhalt

    def raise_for_status(self):
        pass

    def json(self):
        return self._d


class FalschesNetz:
    """Ahmt radio-browser.info, das Apple-Podcast-Verzeichnis, den Feed, Frankfurter und Open-Meteo nach."""

    def get(self, url, params=None, timeout=None, headers=None):
        if "radio-browser" in url:
            return _R([
                {"name": "1LIVE diggi", "url_resolved": "https://x/diggi.mp3", "countrycode": "DE", "clickcount": 900},
                {"name": "1LIVE", "url_resolved": "https://x/1live.mp3", "countrycode": "DE", "clickcount": 500},
                {"name": "1Live Hits Brasil", "url_resolved": "https://x/br.mp3", "countrycode": "BR", "clickcount": 5000}])
        if "itunes" in url:
            return _R({"results": [{"collectionName": "Lage der Nation", "feedUrl": "https://feed/lage.xml"}]})
        if "feed" in url:
            return _R(inhalt=b"<?xml version='1.0'?><rss><channel><title>Lage</title>"
                             b"<item><title>LdN 999 Neuigkeiten</title><enclosure url='https://cdn/999.mp3' type='audio/mpeg'/></item>"
                             b"<item><title>LdN 998</title><enclosure url='https://cdn/998.mp3'/></item></channel></rss>")
        if "frankfurter" in url:
            return _R({"rates": {params["to"]: 1.05}, "date": "2026-12-23"})
        if "geocoding" in url:
            return _R({"results": [{"name": "Tokio", "timezone": "Asia/Tokyo"}]})
        raise AssertionError(url)


def pruefen():
    netz = FalschesNetz()
    # --- Sprachbefehle Medien
    erwartet = {
        "Spiel Radio": ("radio", {"sender": None}),
        "Spiel 1LIVE im Radio": ("radio", {"sender": "1live"}),
        "Spiel den Sender Antenne Bayern": ("radio", {"sender": "antenne bayern"}),
        "Radio Bob": ("radio", {"sender": "radio bob"}),
        "Radio aus": ("stopp", {"allgemein": False}),
        "Stopp": ("stopp", {"allgemein": True}),
        "Spiel Meeresrauschen für 30 Minuten": ("klang", {"art": "meer", "sekunden": 1800}),
        "Mach Regengeräusche an": ("klang", {"art": "regen", "sekunden": None}),
        "Sleeptimer 30 Minuten": ("schlaf", {"sekunden": 1800}),
        "Mach in 20 Minuten aus": ("schlaf", {"sekunden": 1200}),
        "Sleep Timer aus": ("schlaf_aus", {}),
        "Spiel den Podcast Lage der Nation": ("podcast", {"name": "lage der nation"}),
        "Spiel Bohemian Rhapsody": None, "Spiel Musik von Queen": None, "Mach das Licht an": None,
    }
    for satz, soll in erwartet.items():
        ist = medien.lokaler_befehl(satz)
        assert ist == soll, f"{satz!r}: {ist!r} statt {soll!r}"
    assert alltag.lokaler_befehl("Sleeptimer 30 Minuten") is None      # kein normaler Timer

    # --- Sender und Podcast finden
    s = medien.sender_suchen("1live", http=netz)
    assert s["name"] == "1LIVE" and s["url"].endswith("1live.mp3"), s
    fav = medien.favoriten_lesen("Mein Sender = https://stream.example/a.mp3\nkaputt\nSWR3 = ftp://nein")
    assert fav == {"Mein Sender": "https://stream.example/a.mp3"}, fav
    assert medien.sender_suchen("mein sender", fav, http=netz)["url"] == "https://stream.example/a.mp3"
    f = medien.podcast_suchen("lage der nation", http=netz)
    assert f == {"podcast": "Lage der Nation", "titel": "LdN 999 Neuigkeiten", "url": "https://cdn/999.mp3"}, f

    # --- Einschlafgeraeusche: gueltige, nahtlos wiederholbare WAV
    with tempfile.TemporaryDirectory() as ordner:
        pfad = medien.klang_datei("meer", ordner, sekunden=4, rate=8000)
        with wave.open(str(pfad)) as w:
            assert w.getnframes() == 32000 and w.getframerate() == 8000 and w.getsampwidth() == 2

    # --- Benannte Timer
    jetzt = dt.datetime(2026, 12, 28, 18, 0)
    assert alltag.lokaler_befehl("Ofentimer 20 Minuten") == ("timer", {"in_sekunden": 1200, "text": "Ofen"})
    assert alltag.lokaler_befehl("Stell einen Timer für die Nudeln auf 8 Minuten") == ("timer", {"in_sekunden": 480, "text": "Nudeln"})
    assert alltag.lokaler_befehl("Wie lange noch beim Ofen?") == ("status", {"art": "timer", "stichwort": "ofen"})
    assert alltag.lokaler_befehl("Nudeltimer aus") == ("loeschen", {"art": "timer", "stichwort": "nudel"})
    with tempfile.TemporaryDirectory() as ordner:
        p = alltag.Planer(Path(ordner) / "plan.json")
        p.stellen("timer", "Ofen", in_minuten=20, jetzt=jetzt)
        p.stellen("timer", "Nudeln", in_minuten=8, jetzt=jetzt)
        z = p.liste("timer", jetzt=jetzt + dt.timedelta(minutes=5), stichwort="ofen")
        assert len(z) == 1 and "noch 15 Minuten" in z[0], z
        assert p.liste("timer", jetzt=jetzt, stichwort="film") == []
        assert p.loeschen(art="timer", stichwort="nudel") == 1 and len(p.eintraege) == 1

    # --- Schnelle Antworten
    erwartet = {
        "Was ist 17 mal 23?": "Das ergibt 391.",
        "Wie viel sind 15 Prozent von 80": "15 Prozent von 80 sind 12.",
        "Wurzel aus 144": "Die Wurzel aus 144 ist 12.",
        "Wie viel ist 7 durch 0": "Durch null kann man nicht teilen.",
        "Was sind 100 Fahrenheit in Celsius": "100 Grad Fahrenheit sind 37,8 Grad Celsius.",
        "Wie viel sind 5 Meilen in Kilometer": "5 Meilen sind 8,05 Kilometer.",
        "Wie viele Gramm sind ein Pfund": "Ein Pfund sind 453,59 Gramm.",
        "Wie viel sind 50 Euro in Dollar": "50 Euro sind etwa 52,5 US-Dollar (Kurs der EZB vom 23.12.).",
        "Wie spät ist es": "Es ist 18:00 Uhr.",
        "Welcher Tag ist heute": "Heute ist Montag, der 28. Dezember 2026.",
        "Welche Kalenderwoche haben wir": "Wir haben Kalenderwoche 53.",
        "Wann ist der nächste Feiertag": "Der naechste Feiertag in Bayern ist Neujahr, am Freitag, 1. Januar 2027.",
        "Wann ist Ostern": "Ostern ist am Sonntag, 28. Maerz 2027.",
        "Ist heute ein Feiertag": "Nein, heute ist kein gesetzlicher Feiertag in Bayern.",
        "Was ist die Hauptstadt von Frankreich": None, "Was ist Liebe": None, "Wie wird das Wetter": None,
    }
    for satz, soll in erwartet.items():
        ist = schnell.antwort(satz, "BY", jetzt, http=netz)
        assert ist == soll, f"{satz!r}: {ist!r} statt {soll!r}"
    assert schnell.ostersonntag(2025) == dt.date(2025, 4, 20) and schnell.ostersonntag(2026) == dt.date(2026, 4, 5)
    bb = schnell.feiertage(2026, "SN")["Buss- und Bettag"]
    assert bb == dt.date(2026, 11, 18), bb
    assert "Fronleichnam" not in schnell.feiertage(2026, "") and "Reformationstag" in schnell.feiertage(2026, "NI")
    return True


if __name__ == "__main__":
    pruefen()
    print("Medien-Test BESTANDEN")
