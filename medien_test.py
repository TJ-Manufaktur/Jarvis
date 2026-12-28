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
    geraete_pruefen()
    strom_pruefen()
    return True


def strom_pruefen():
    """Radio-Stream ueber den internen Spieler: lokaler Testsender (WAV), Ausgabe in ein falsches PyAudio."""
    import http.server
    import sys
    import threading
    import time
    import types

    if not medien.intern_moeglich():
        return
    geschrieben = []

    class Strom:
        def write(self, b):
            geschrieben.append(len(b))
            time.sleep(0.005)

        def stop_stream(self):
            pass

        def close(self):
            pass

    class PA(_FalschesPyAudio):
        def open(self, **optionen):
            return Strom()

        def terminate(self):
            pass

    with tempfile.TemporaryDirectory() as ordner:
        daten = medien.klang_datei("rauschen", ordner, sekunden=3, rate=8000).read_bytes()

    class Sender(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav" if self.path == "/radio" else "audio/aacp")
            self.end_headers()
            try:
                self.wfile.write(daten)
            except Exception:
                pass

        def log_message(self, *a):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Sender)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    echt = sys.modules.get("pyaudio")
    sys.modules["pyaudio"] = types.SimpleNamespace(PyAudio=PA, paMME=2, paInt16=8)
    try:
        adresse = f"http://127.0.0.1:{server.server_address[1]}"
        s = medien.StromSpieler(adresse + "/radio", None, 0.5)
        assert s.starten(10), s.fehler
        time.sleep(0.3)
        s.anhalten()
        assert sum(geschrieben) > 10000, sum(geschrieben)
        aac = medien.StromSpieler(adresse + "/aac", None, 0.5)
        assert not aac.starten(5) and "AAC" in str(aac.fehler)      # dann uebernimmt der Windows Media Player
    finally:
        server.shutdown()
        if echt is None:
            sys.modules.pop("pyaudio", None)
        else:
            sys.modules["pyaudio"] = echt


class _FalschesPyAudio:
    LISTE = [{"name": "Microsoft Soundmapper - Input", "hostApi": 0, "maxInputChannels": 2, "maxOutputChannels": 0},
             {"name": "Mikrofon (Blue Yeti Stereo Micr", "hostApi": 0, "maxInputChannels": 2, "maxOutputChannels": 0},
             {"name": "Lautsprecher (Realtek(R) Audio)", "hostApi": 0, "maxInputChannels": 0, "maxOutputChannels": 2},
             {"name": "Mikrofon (Blue Yeti Stereo Microphone)", "hostApi": 1, "maxInputChannels": 2, "maxOutputChannels": 0},
             {"name": "Kopfhoerer (Arctis 7 Game)", "hostApi": 0, "maxInputChannels": 0, "maxOutputChannels": 2}]

    def __init__(self):
        self.geoeffnet = []

    def get_host_api_info_by_type(self, art):
        return {"index": 0}

    def get_default_host_api_info(self):
        return {"index": 0}

    def get_device_count(self):
        return len(self.LISTE)

    def get_device_info_by_index(self, i):
        return self.LISTE[i]

    def open(self, **optionen):
        if optionen.get("input_device_index") == 4:
            raise OSError("kaputt")
        self.geoeffnet.append(optionen)
        return optionen


def geraete_pruefen():
    import sys
    import types

    import audiogeraete

    echt = sys.modules.get("pyaudio")
    sys.modules["pyaudio"] = types.SimpleNamespace(PyAudio=_FalschesPyAudio, paMME=2, paInt16=8)
    try:
        pa = _FalschesPyAudio()
        assert audiogeraete.geraete(pa, eingang=True) == ["Mikrofon (Blue Yeti Stereo Micr"]
        assert audiogeraete.geraete(pa, eingang=False) == ["Lautsprecher (Realtek(R) Audio)", "Kopfhoerer (Arctis 7 Game)"]
        assert audiogeraete.index_finden(pa, "Mikrofon (Blue Yeti Stereo Micr") == 1
        assert audiogeraete.index_finden(pa, "Mikrofon (Blue Yeti Stereo Microphone)") == 3
        assert audiogeraete.index_finden(pa, "Kopfhoerer (Arctis 7 Game)", eingang=False) == 4
        assert audiogeraete.index_finden(pa, "abgesteckt") is None and audiogeraete.index_finden(pa, "") is None
        audiogeraete.eingang_oeffnen(pa, "Mikrofon (Blue Yeti Stereo Micr", rate=16000)
        assert pa.geoeffnet[-1] == {"input": True, "input_device_index": 1, "rate": 16000}
        audiogeraete.eingang_oeffnen(pa, "abgesteckt", rate=16000)     # nicht da -> Windows-Standard
        assert pa.geoeffnet[-1] == {"input": True, "rate": 16000}
    finally:
        if echt is None:
            sys.modules.pop("pyaudio", None)
        else:
            sys.modules["pyaudio"] = echt
    assert audiogeraete.leiser(b"\x10\x27\xf0\xd8", 0.5) == b"\x88\x13\x78\xec"     # 10000/-10000 -> 5000/-5000


if __name__ == "__main__":
    pruefen()
    print("Medien-Test BESTANDEN")
