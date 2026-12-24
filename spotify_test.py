"""Test der Spotify-Steuerung ohne Internet: ein nachgebauter Spotify-Server (wird vom Selbsttest genutzt)."""
import json
import tempfile
import time
from pathlib import Path

import spotify


class _Antwort:
    def __init__(self, status, daten=None, headers=None):
        self.status_code = status
        self._daten = daten
        self.headers = headers or {}
        self.content = b"" if daten is None else json.dumps(daten).encode()
        self.text = self.content.decode()

    def json(self):
        if self._daten is None:
            raise ValueError("leer")
        return self._daten


class FalschesSpotify:
    """Verhalten wie die echte Web API: keine App offen -> 404 NO_ACTIVE_DEVICE; App startet verzoegert."""

    def __init__(self, premium=True, app_verzoegerung=2):
        self.premium = premium
        self.app_laeuft = False
        self.app_verzoegerung = app_verzoegerung
        self.abfragen_seit_start = 0
        self.geraet_aktiv = False
        self.spielt = None
        self.is_playing = False
        self.lautstaerke = 60
        self.token_gueltig = True
        self.suche_streng = False
        self.suche_scope_fehlt = False
        self.protokoll = []

    # requests.Session-Schnittstelle
    def post(self, url, data=None, timeout=None):
        self.protokoll.append(("POST", url, data.get("grant_type")))
        self.token_gueltig = True
        return _Antwort(200, {"access_token": "neu", "expires_in": 3600, "refresh_token": "r1"})

    def request(self, methode, url, headers=None, timeout=None, params=None, json=None):
        pfad = url.split("/v1", 1)[1]
        self.protokoll.append((methode, pfad, params, json))
        if not self.token_gueltig:
            return _Antwort(401, {"error": {"status": 401, "message": "The access token expired"}})
        geraete = []
        if self.app_laeuft:
            self.abfragen_seit_start += 1
            if self.abfragen_seit_start > self.app_verzoegerung:
                geraete = [{"id": "pc1", "name": "MEIN-PC", "type": "Computer", "is_active": self.geraet_aktiv,
                            "is_restricted": False, "volume_percent": self.lautstaerke}]
        if pfad == "/me/player/devices":
            return _Antwort(200, {"devices": geraete})
        if pfad == "/search":
            if "market" in (params or {}):
                return _Antwort(403, {"error": {"status": 403, "message": "market from_token not allowed"}})
            if self.suche_streng and "best_match" in (params or {}):
                return _Antwort(403, {"error": {"status": 403, "message": "Forbidden"}})
            if self.suche_scope_fehlt:
                return _Antwort(403, {"error": {"status": 403, "message": "Insufficient client scope"}})
            return _Antwort(200, {"best_match": {"items": [{"type": "track", "name": "Highway to Hell", "uri": "spotify:track:hth",
                                                             "track_number": 1, "artists": [{"name": "AC/DC"}],
                                                             "album": {"uri": "spotify:album:hth"}}]},
                                  "tracks": {"items": []}})
        if pfad == "/me/playlists":
            return _Antwort(200, {"items": [{"name": "Autofahrt", "uri": "spotify:playlist:auto"}]})
        if pfad == "/me/tracks":
            return _Antwort(200, {"items": [{"track": {"uri": "spotify:track:fav1"}}, {"track": {"uri": "spotify:track:fav2"}}]})
        if pfad.startswith("/me/player/play") and methode == "PUT":
            if not self.premium:
                return _Antwort(403, {"error": {"status": 403, "message": "Player command failed: Premium required", "reason": "PREMIUM_REQUIRED"}})
            if not geraete or (params or {}).get("device_id") not in ("pc1", None):
                return _Antwort(404, {"error": {"status": 404, "message": "Device not found", "reason": "NO_ACTIVE_DEVICE"}})
            self.geraet_aktiv = True
            if json:
                self.spielt = json
            self.is_playing = True
            return _Antwort(204)
        if pfad == "/me/player" and methode == "PUT":
            if geraete:
                self.geraet_aktiv = True
                self.is_playing = self.is_playing or json.get("play", False)
            return _Antwort(204)
        if pfad == "/me/player" and methode == "GET":
            if not self.geraet_aktiv:
                return _Antwort(204)
            return _Antwort(200, {"is_playing": self.is_playing, "device": {"volume_percent": self.lautstaerke}})
        if pfad == "/me/player/pause":
            self.is_playing = False
            return _Antwort(204)
        if pfad == "/me/player/volume":
            self.lautstaerke = params["volume_percent"]
            return _Antwort(204)
        if pfad in ("/me/player/next", "/me/player/previous", "/me/player/shuffle", "/me/player/repeat"):
            return _Antwort(204)
        if pfad == "/me/player/currently-playing":
            if not self.geraet_aktiv:
                return _Antwort(204)
            return _Antwort(200, {"is_playing": self.is_playing, "item": {"name": "Highway to Hell", "artists": [{"name": "AC/DC"}]}})
        return _Antwort(404, {"error": {"status": 404, "message": "unbekannt"}})


class FalscheBibliothek(FalschesSpotify):
    """Konto eines zweiten Profils: eigene (private) Playlist und Lieblingssongs, keine App am PC."""

    def request(self, methode, url, headers=None, timeout=None, params=None, json=None):
        pfad = url.split("/v1", 1)[1]
        self.protokoll.append((methode, pfad, params, json))
        if pfad == "/me/playlists":
            return _Antwort(200, {"items": [{"name": "Yoga", "uri": "spotify:playlist:yoga", "public": False}]})
        if pfad == "/playlists/yoga/items":
            return _Antwort(200, {"items": [{"item": {"uri": "spotify:track:y1"}}, {"item": {"uri": "spotify:track:y2"}},
                                            {"item": {"uri": "spotify:episode:podcast"}}]})
        if pfad == "/me/tracks":
            return _Antwort(200, {"items": [{"track": {"uri": "spotify:track:l1"}}]})
        return super().request(methode, url, headers, timeout, params, json)


def pruefen():
    with tempfile.TemporaryDirectory() as ordner:
        token = Path(ordner) / "token.json"
        token.write_text(json.dumps({"access_token": "alt", "refresh_token": "r1", "ablauf": time.time() + 999}))
        server = FalschesSpotify()
        s = spotify.Spotify("cid", token, sitzung=server, app_starten=lambda: setattr(server, "app_laeuft", True),
                            warten=lambda _s: None, geraetename="mein-pc")
        assert s.verbunden

        # 1) Spotify-App ist zu -> Jarvis startet sie, wartet, spielt, prueft
        antwort = s.spielen("Highway to Hell von AC/DC", "titel")
        assert antwort == "Spiele Highway to Hell von AC/DC.", antwort
        assert server.app_laeuft and server.is_playing
        assert server.spielt == {"context_uri": "spotify:album:hth", "offset": {"uri": "spotify:track:hth"}}, server.spielt
        suche = [p for m, pf, p, *_ in server.protokoll if pf == "/search"][0]
        assert suche["q"] == "Highway to Hell artist:AC/DC" and suche["limit"] <= 10

        # 2) Token laeuft ab -> wird erneuert, Befehl klappt trotzdem
        server.token_gueltig = False
        assert s.steuern("pause") == "Pausiert." and not server.is_playing
        assert any(e[0] == "POST" and e[2] == "refresh_token" for e in server.protokoll)

        # 3) Steuerung
        assert s.steuern("weiter").startswith("Weiter") and server.is_playing
        assert s.steuern("lauter") == "Lautstaerke 75 Prozent."
        assert s.steuern("lautstaerke", 30) == "Lautstaerke 30 Prozent."
        assert "Highway to Hell" in s.steuern("status")

        # 4) eigene Playlist und Lieblingssongs
        assert s.spielen("autofahrt", "eigene_playlist") == "Spiele deine Playlist Autofahrt."
        assert server.spielt == {"context_uri": "spotify:playlist:auto"}
        assert s.spielen("", "lieblingssongs") == "Spiele deine Lieblingssongs."
        assert server.spielt == {"uris": ["spotify:track:fav1", "spotify:track:fav2"]}

        # 4a) zweites Profil mit eigenem Konto: ihre Playlist/Lieblingssongs, Wiedergabe ueber die App am PC (Hauptkonto)
        lisa_server = FalscheBibliothek()
        lisa_token = Path(ordner) / "token_lisa.json"
        lisa_token.write_text(json.dumps({"access_token": "alt", "refresh_token": "r2", "ablauf": time.time() + 999}))
        lisa = spotify.Spotify("cid", lisa_token, sitzung=lisa_server, warten=lambda _s: None)
        assert s.spielen("yoga", "eigene_playlist", bibliothek=lisa) == "Spiele deine Playlist Yoga."
        assert server.spielt == {"uris": ["spotify:track:y1", "spotify:track:y2"]}, server.spielt   # private Liste als Titel
        assert s.spielen("", "lieblingssongs", bibliothek=lisa) == "Spiele deine Lieblingssongs."
        assert server.spielt == {"uris": ["spotify:track:l1"]}
        assert not any(pf.startswith("/me/player") for m, pf, *_ in lisa_server.protokoll)          # nichts am Konto von Lisa
        assert "show_dialog=true" in lisa.anmelde_link()[0]                                         # Konto waehlbar

        # 4b) Spotify lehnt Zusatzparameter der Suche ab -> automatisch einfacher suchen
        server.suche_streng = True
        assert s.spielen("Highway to Hell von AC/DC", "titel") == "Spiele Highway to Hell von AC/DC."
        server.suche_streng = False
        # 4c) wirklich fehlende Berechtigung -> klare Anleitung zum Neu-Verbinden
        server.suche_scope_fehlt = True
        try:
            s.spielen("Highway to Hell", "titel")
            raise AssertionError("Berechtigungsfehler erwartet")
        except spotify.SpotifyFehler as e:
            assert "Berechtigung" in str(e) and "Mit Spotify verbinden" in str(e), str(e)
        server.suche_scope_fehlt = False
        # 4d) Test-Knopf prueft auch die Suche
        assert s.selbsttest().startswith("Alles in Ordnung") and "Suche ok" in s.selbsttest()

        # 5) ohne Premium: verstaendliche Meldung
        server2 = FalschesSpotify(premium=False)
        server2.app_laeuft = True
        s2 = spotify.Spotify("cid", token, sitzung=server2, warten=lambda _s: None)
        try:
            s2.spielen("Highway to Hell", "titel")
            raise AssertionError("Premium-Fehler erwartet")
        except spotify.SpotifyFehler as e:
            assert "Premium" in str(e)

    # 6) Sprachbefehle ohne KI
    erwartet = {
        "Pause": ("pause", None), "Musik aus": ("pause", None), "Weiterspielen": ("weiter", None),
        "Nächstes Lied": ("naechster", None), "Jarvis, lauter": ("lauter", None), "Leiser bitte": ("leiser", None),
        "Lautstärke auf 40 Prozent": ("lautstaerke", 40), "Was läuft gerade?": ("status", None),
        "Spiel meine Lieblingssongs": ("spielen", ("", "lieblingssongs")),
        "Spiel Highway to Hell von AC/DC auf Spotify": ("spielen", ("highway to hell von ac dc", "auto")),
        "Spiel meine Playlist Autofahrt": ("spielen", ("autofahrt", "eigene_playlist")),
        "Spiele Musik von Rammstein": ("spielen", ("rammstein", "kuenstler")),
        "Starte Steam": None, "Mach das Licht im Wohnzimmer aus": None, "Spiel Minecraft": None,
    }
    for satz, soll in erwartet.items():
        ist = spotify.lokaler_befehl(satz)
        assert ist == soll, f"{satz!r}: {ist!r} statt {soll!r}"
    return True


if __name__ == "__main__":
    pruefen()
    print("Spotify-Test BESTANDEN")
