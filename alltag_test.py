"""Tests fuer alltag.py ohne Internet (wird vom Selbsttest genutzt)."""
import datetime as dt
import json
import tempfile
from pathlib import Path

import alltag


class _R:
    def __init__(self, daten=None, inhalt=None):
        self._d, self.content = daten, inhalt or b""
    def raise_for_status(self):
        pass
    def json(self):
        return self._d


class FalschesHttp:
    def get(self, url, params=None, timeout=None, headers=None):
        if "geocoding" in url:
            return _R({"results": [{"name": "Berlin", "country": "Deutschland", "latitude": 52.5, "longitude": 13.4}]})
        if "forecast" in url:
            return _R({"current": {"temperature_2m": 3.4, "apparent_temperature": 0.2, "weather_code": 61, "wind_speed_10m": 14,
                                   "precipitation": 0.2, "relative_humidity_2m": 88},
                       "hourly": {"precipitation_probability": [20, 60, 80]},
                       "daily": {"time": ["2026-12-23", "2026-12-24"], "weather_code": [61, 71], "temperature_2m_max": [5, 2],
                                 "temperature_2m_min": [1, -2], "precipitation_probability_max": [80, 40],
                                 "precipitation_sum": [3.2, 1.0], "wind_speed_10m_max": [25, 18],
                                 "sunrise": ["2026-12-23T08:15", "2026-12-24T08:16"], "sunset": ["2026-12-23T15:55", "2026-12-24T15:56"]}})
        return _R(inhalt=("<?xml version='1.0'?><rss><channel>"
                          "<item><title>Bahn streikt am Montag</title><description>&lt;p&gt;Die GDL ruft auf.&lt;/p&gt;</description></item>"
                          "<item><title>Neuer Rekord bei Solarstrom</title><description>Mehr Strom als je zuvor.</description></item>"
                          "</channel></rss>").encode())


def pruefen():
    jetzt = dt.datetime(2026, 12, 23, 16, 0, 0)   # Mittwoch
    with tempfile.TemporaryDirectory() as ordner:
        p = alltag.Planer(Path(ordner) / "plan.json")
        e, satz = p.stellen("timer", "Pizza", in_minuten=10, jetzt=jetzt)
        assert satz == "Timer fuer 10 Minuten laeuft: Pizza.", satz
        e2, satz = p.stellen("wecker", uhrzeit="06:30", wiederholen="werktags", jetzt=jetzt)
        assert satz == "Wecker gestellt fuer morgen um 6:30 Uhr, an Werktagen.", satz
        e3, satz = p.stellen("erinnerung", "Pakete zur Post", uhrzeit="15:00", jetzt=jetzt)
        assert "morgen um 15 Uhr an: Pakete zur Post" in satz, satz          # 15 Uhr ist heute schon vorbei
        assert len(p.liste(jetzt=jetzt)) == 3 and "noch 10 Minuten" in p.liste("timer", jetzt=jetzt)[0]
        assert p.faellige(jetzt + dt.timedelta(minutes=5)) == []
        faellig = p.faellige(jetzt + dt.timedelta(minutes=11))
        assert [f["text"] for f in faellig] == ["Pizza"]
        # Wecker an Werktagen: Do 6:30 faellig -> naechster Fr 6:30, dann Mo (Wochenende uebersprungen)
        f = p.faellige(dt.datetime(2026, 12, 24, 6, 31))
        assert [x["art"] for x in f] == ["wecker"]
        w = [x for x in p.eintraege if x["art"] == "wecker"][0]
        assert w["zeit"] == "2026-12-25T06:30:00", w["zeit"]
        p.faellige(dt.datetime(2026, 12, 25, 6, 31))
        w = [x for x in p.eintraege if x["art"] == "wecker"][0]
        assert w["zeit"] == "2026-12-28T06:30:00", w["zeit"]
        # verpasst beim Start: Erinnerung von vor 2 Stunden melden, alter Timer still verwerfen
        p2 = alltag.Planer(Path(ordner) / "plan2.json")
        p2.stellen("erinnerung", "Tabletten", uhrzeit="13:00", datum="2026-12-23", jetzt=dt.datetime(2026, 12, 23, 12, 0))
        p2.stellen("timer", "alt", in_minuten=1, jetzt=dt.datetime(2026, 12, 23, 12, 0))
        verpasst = p2.verpasste_beim_start(dt.datetime(2026, 12, 23, 15, 0))
        assert [v["text"] for v in verpasst] == ["Tabletten"] and p2.eintraege == []
        assert p.loeschen(art="wecker") == 1

        # Listen (Einkauf gemeinsam, To-do pro Profil)
        l = alltag.Listen(Path(ordner) / "listen.json")
        assert l.ausfuehren("hinzufuegen", "Einkaufsliste", ["Milch", "Eier"], profil="a") == "Auf der Liste einkauf: Milch, Eier."
        assert "Milch" in l.ausfuehren("anzeigen", "einkauf", profil="b")
        l.ausfuehren("hinzufuegen", "todo", ["Steuer machen"], profil="a")
        assert l.ausfuehren("anzeigen", "aufgaben", profil="b") == "Die Liste todo ist leer."
        assert l.ausfuehren("entfernen", "einkauf", ["milch"]) == "Entfernt: Milch."

    # Wetter und Nachrichten (nachgebauter Server)
    t = alltag.wetter("Berlin", 2, http=FalschesHttp())
    assert "jetzt 3 Grad" in t and "leichter Regen" in t and "hoechstens 80 Prozent" in t and "Morgen: leichter Schneefall" in t, t
    n = alltag.nachrichten(http=FalschesHttp(), quellen={"test": "x"})
    assert "Bahn streikt am Montag (test): Die GDL ruft auf." in n, n
    assert "Solarstrom" in alltag.nachrichten("solar", http=FalschesHttp(), quellen={"test": "x"})

    # Sprachbefehle ohne KI
    erwartet = {
        "Stell einen Timer auf 10 Minuten": ("timer", {"in_sekunden": 600, "text": ""}),
        "Timer 5 Minuten für die Nudeln": ("timer", {"in_sekunden": 300, "text": "Nudeln"}),
        "Timer eine halbe Stunde": ("timer", {"in_sekunden": 1800, "text": ""}),
        "Timer 1 Stunde und 20 Minuten": ("timer", {"in_sekunden": 4800, "text": ""}),
        "Weck mich um 6:30": ("wecker", {"uhrzeit": "06:30", "datum": None, "wiederholen": None}),
        "Wecker um 7 Uhr werktags": ("wecker", {"uhrzeit": "07:00", "datum": None, "wiederholen": "werktags"}),
        "Erinnere mich in 20 Minuten an die Wäsche": ("erinnerung", {"in_sekunden": 1200, "text": "die Wäsche"}),
        "Timer aus": ("loeschen", {"art": "timer", "alle": False}),
        "Wie lange läuft der Timer noch?": ("status", {"art": "timer"}),
        "Schlummern": ("schlummern", {"minuten": 9}),
        "Mach das Licht an": None, "Wie wird das Wetter?": None,
    }
    for satz, soll in erwartet.items():
        ist = alltag.lokaler_befehl(satz)
        assert ist == soll, f"{satz!r}: {ist!r} statt {soll!r}"
    assert alltag.sprache_finden("Englisch") == "en" and alltag.sprache_finden("tuerkisch") == "tr"
    assert alltag.dolmetscher_antwort_lesen("en\nWhere is the train station?", "en") == ("en", "Where is the train station?")
    return True


if __name__ == "__main__":
    pruefen()
    print("Alltag-Test BESTANDEN")
