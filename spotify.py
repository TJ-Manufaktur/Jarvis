"""Spotify-Steuerung wie bei Alexa: "Spiel ...", Pause, Weiter, Lauter, Naechstes Lied, Was laeuft gerade.

Technik:
- Spotify Web API (Personal-Tier) mit Anmeldung per Authorization Code + PKCE. Dafuer reicht die Client-ID;
  das Client-Secret wird nicht benoetigt und nie verschickt.
- Abspielen ueber die Spotify-App auf diesem PC (Spotify Connect). Laeuft sie nicht, startet Jarvis sie,
  wartet bis sie sich bei Spotify meldet und uebernimmt die Wiedergabe dorthin.
- Nach jedem "Spiel ..." prueft Jarvis, ob wirklich etwas laeuft, und versucht es sonst ein zweites Mal.
- Wichtig: Die Wiedergabe-Steuerung der Spotify-Schnittstelle funktioniert nur mit Spotify Premium.

Der Token (Zugangsschluessel) liegt nur lokal und wird nie an die KI, in den Chat oder in Logs gegeben.
"""

import base64
import difflib
import hashlib
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import requests

API = "https://api.spotify.com/v1"
KONTO = "https://accounts.spotify.com"
PORT = 8766
REDIRECT_URI = f"http://127.0.0.1:{PORT}/callback"   # genau so im Spotify-Dashboard eintragen
SCOPES = ("user-read-playback-state user-modify-playback-state user-read-currently-playing "
          "user-library-read playlist-read-private playlist-read-collaborative user-read-private")
# ohne diese geht die Steuerung nicht (user-read-private ist nur eine Absicherung fuer die Suche)
NOETIGE_SCOPES = ("user-read-playback-state", "user-modify-playback-state", "user-library-read", "playlist-read-private")
NEU_VERBINDEN = ("Bitte in Jarvis unter Einstellungen > Spotify einrichten auf 'Trennen' und dann auf "
                 "'Mit Spotify verbinden' klicken, damit Spotify die noetigen Berechtigungen erteilt.")


class SpotifyFehler(Exception):
    """Fehler mit einer Meldung, die man dem Nutzer direkt sagen kann."""


def _norm(text):
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


class Spotify:
    def __init__(self, client_id, token_pfad, sitzung=None, app_starten=None, warten=time.sleep, geraetename=None):
        self.client_id = (client_id or "").strip()
        self.token_pfad = Path(token_pfad)
        self.http = sitzung or requests.Session()
        self.app_starten = app_starten or self._app_starten
        self.warten = warten
        self.geraetename = (geraetename or os.environ.get("COMPUTERNAME") or "").lower()
        self._lock = threading.Lock()
        self._token = self._token_laden()

    # ------------------------------------------------------------ Anmeldung

    def _token_laden(self):
        try:
            return json.loads(self.token_pfad.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _token_speichern(self, daten):
        alt = self._token or {}
        if "refresh_token" not in daten and alt.get("refresh_token"):
            daten["refresh_token"] = alt["refresh_token"]   # Spotify liefert ihn nicht bei jeder Erneuerung neu
        daten["ablauf"] = time.time() + int(daten.get("expires_in", 3600)) - 60
        self._token = daten
        self.token_pfad.parent.mkdir(parents=True, exist_ok=True)
        self.token_pfad.write_text(json.dumps(daten), encoding="utf-8")

    @property
    def verbunden(self):
        return bool(self._token.get("refresh_token"))

    def fehlende_berechtigungen(self):
        """Berechtigungen (Scopes), die beim Verbinden nicht erteilt wurden. Leer, wenn unbekannt oder alles da."""
        erteilt = (self._token.get("scope") or "").split()
        if not erteilt:
            return []
        return [s for s in NOETIGE_SCOPES if s not in erteilt]

    def abmelden(self):
        self._token = {}
        try:
            self.token_pfad.unlink()
        except OSError:
            pass

    def anmelde_link(self):
        """Gibt (url, verifier, state) fuer den Browser zurueck."""
        if not self.client_id:
            raise SpotifyFehler("Es ist noch keine Spotify Client-ID eingetragen.")
        verifier = secrets.token_urlsafe(64)[:100]
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        state = secrets.token_urlsafe(16)
        url = f"{KONTO}/authorize?" + urllib.parse.urlencode({
            "client_id": self.client_id, "response_type": "code", "redirect_uri": REDIRECT_URI, "scope": SCOPES,
            "code_challenge_method": "S256", "code_challenge": challenge, "state": state,
            "show_dialog": "true",          # erlaubt, ein anderes Spotify-Konto zu waehlen (z. B. fuer ein zweites Profil)
        })
        return url, verifier, state

    def code_einloesen(self, code, verifier):
        r = self.http.post(f"{KONTO}/api/token", data={
            "grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT_URI,
            "client_id": self.client_id, "code_verifier": verifier,
        }, timeout=20)
        if r.status_code != 200:
            raise SpotifyFehler(f"Spotify hat die Anmeldung abgelehnt ({r.status_code}): {r.text[:200]}")
        self._token_speichern(r.json())

    def verbinden(self, browser_oeffnen, zeitlimit=180):
        """Oeffnet die Spotify-Anmeldung im Browser und wartet auf die Rueckmeldung an 127.0.0.1:8766."""
        url, verifier, state = self.anmelde_link()
        ergebnis = {}

        class Antwort(BaseHTTPRequestHandler):
            def do_GET(self):
                teile = urllib.parse.urlparse(self.path)
                if teile.path != "/callback":
                    self.send_response(404)
                    self.end_headers()
                    return
                werte = urllib.parse.parse_qs(teile.query)
                ergebnis["code"] = (werte.get("code") or [None])[0]
                ergebnis["state"] = (werte.get("state") or [None])[0]
                ergebnis["fehler"] = (werte.get("error") or [None])[0]
                ok = ergebnis["code"] and ergebnis["state"] == state
                text = ("Jarvis ist jetzt mit Spotify verbunden. Du kannst dieses Fenster schliessen." if ok else
                        "Die Verbindung mit Spotify hat nicht geklappt. Bitte in Jarvis erneut versuchen.")
                inhalt = f"<html><meta charset='utf-8'><body style='font-family:sans-serif;background:#0b1620;color:#9fe6ff;" \
                         f"padding:40px'><h2>{text}</h2></body></html>".encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(inhalt)

            def log_message(self, *args):
                pass

        try:
            server = HTTPServer(("127.0.0.1", PORT), Antwort)
        except OSError:
            raise SpotifyFehler(f"Port {PORT} ist belegt. Bitte kurz warten und erneut versuchen.")
        server.timeout = 1
        browser_oeffnen(url)
        ende = time.time() + zeitlimit
        try:
            while time.time() < ende and "state" not in ergebnis:
                server.handle_request()
        finally:
            server.server_close()
        if "state" not in ergebnis:
            raise SpotifyFehler("Keine Rueckmeldung von Spotify erhalten (Zeit abgelaufen).")
        if ergebnis.get("fehler"):
            raise SpotifyFehler(f"Spotify-Anmeldung abgebrochen ({ergebnis['fehler']}).")
        if ergebnis.get("state") != state or not ergebnis.get("code"):
            raise SpotifyFehler("Die Rueckmeldung von Spotify war ungueltig. Bitte erneut verbinden.")
        self.code_einloesen(ergebnis["code"], verifier)

    def _zugang(self):
        with self._lock:
            if not self.verbunden:
                raise SpotifyFehler("Spotify ist noch nicht verbunden. In den Einstellungen unter Spotify auf 'Mit Spotify verbinden' klicken.")
            if time.time() < self._token.get("ablauf", 0) and self._token.get("access_token"):
                return self._token["access_token"]
            r = self.http.post(f"{KONTO}/api/token", data={
                "grant_type": "refresh_token", "refresh_token": self._token["refresh_token"], "client_id": self.client_id,
            }, timeout=20)
            if r.status_code != 200:
                if r.status_code in (400, 401):
                    self.abmelden()
                    raise SpotifyFehler("Die Spotify-Verbindung ist abgelaufen. Bitte in den Einstellungen neu verbinden.")
                raise SpotifyFehler(f"Spotify ist gerade nicht erreichbar ({r.status_code}).")
            self._token_speichern(r.json())
            return self._token["access_token"]

    # ------------------------------------------------------------ Schnittstelle

    def _api(self, methode, pfad, **kwargs):
        for versuch in range(3):
            r = self.http.request(methode, API + pfad, headers={"Authorization": f"Bearer {self._zugang()}"},
                                  timeout=15, **kwargs)
            if r.status_code == 401 and versuch == 0:
                self._token["ablauf"] = 0          # Token abgelaufen -> erneuern und nochmal
                continue
            if r.status_code == 429 and versuch < 2:
                self.warten(min(5, int(r.headers.get("Retry-After", "1") or 1)))
                continue
            return r
        return r

    @staticmethod
    def _grund(r):
        try:
            daten = r.json()
            fehler = daten.get("error", {})
            if isinstance(fehler, str):          # Fehlerformat der Anmelde-Schnittstelle
                return f"{fehler} {daten.get('error_description', '')}".strip()
            return ((fehler.get("reason") or "") + " " + (fehler.get("message") or "")).strip()
        except Exception:
            return (getattr(r, "text", "") or "")[:200]

    def _pruefen(self, r, was="Spotify"):
        if r.status_code in (200, 201, 202, 204):
            return r
        grund = self._grund(r)
        if r.status_code == 403 and "PREMIUM" in grund.upper():
            raise SpotifyFehler("Spotify erlaubt das Steuern der Wiedergabe nur mit einem Premium-Konto.")
        if r.status_code == 404 and "NO_ACTIVE_DEVICE" in grund.upper():
            raise KeinGeraet()
        print(f"Spotify-Fehler bei {was}: HTTP {r.status_code} {grund}")     # landet im Fehlerprotokoll
        if r.status_code == 403 and "scope" in grund.lower():
            raise SpotifyFehler(f"Spotify sagt, fuer {was} fehlt eine Berechtigung ({grund}). {NEU_VERBINDEN}")
        if r.status_code == 403 and ("not registered" in grund.lower() or "user may not" in grund.lower()):
            raise SpotifyFehler("Spotify kennt dein Konto fuer diese Entwickler-App nicht. Im Spotify-Dashboard bei der App unter "
                                "'User Management' dein Spotify-Konto (E-Mail) eintragen oder die App mit genau diesem Konto anlegen.")
        raise SpotifyFehler(f"{was} hat einen Fehler gemeldet ({r.status_code}). {grund.strip()}".strip())

    def geraete(self):
        r = self._pruefen(self._api("GET", "/me/player/devices"), "Geraeteliste")
        return r.json().get("devices", [])

    def _bestes_geraet(self, geraete):
        if not geraete:
            return None
        aktiv = [g for g in geraete if g.get("is_active")]
        if aktiv:
            return aktiv[0]
        hier = [g for g in geraete if self.geraetename and g.get("name", "").lower() == self.geraetename]
        pc = [g for g in geraete if g.get("type") == "Computer"]
        return (hier or pc or geraete)[0]

    def geraet_sicherstellen(self):
        """Sorgt fuer ein Abspielgeraet: aktives Geraet, sonst die Spotify-App auf diesem PC (startet sie bei Bedarf)."""
        geraete = [g for g in self.geraete() if not g.get("is_restricted")]
        geraet = self._bestes_geraet(geraete)
        if geraet and (geraet.get("is_active") or geraet.get("type") == "Computer"):
            return geraet
        self.app_starten()
        for _ in range(20):                  # bis zu ca. 20 Sekunden auf die App warten
            self.warten(1)
            geraete = [g for g in self.geraete() if not g.get("is_restricted")]
            pc = [g for g in geraete if g.get("type") == "Computer"]
            if pc:
                return self._bestes_geraet(pc)
        if geraet:
            return geraet
        raise SpotifyFehler("Die Spotify-App meldet sich nicht. Ist sie installiert und mit deinem Konto angemeldet?")

    @staticmethod
    def _app_starten():
        try:
            os.startfile("spotify:")         # funktioniert fuer die normale und die Store-Version
        except Exception:
            pass

    # ------------------------------------------------------------ Suchen

    def _suchen(self, text, typen):
        # Das Land kommt bei angemeldeten Nutzern automatisch aus dem Konto - kein market-Parameter noetig.
        r = self._api("GET", "/search", params={"q": text, "type": ",".join(typen), "limit": 5, "best_match": "true"})
        if r.status_code in (400, 403):
            # Ausweichweg: nur die einfachsten Angaben (falls Spotify einzelne Zusatzparameter ablehnt)
            print(f"Spotify-Suche abgelehnt (HTTP {r.status_code} {self._grund(r)}) - versuche es einfacher.")
            r = self._api("GET", "/search", params={"q": text, "type": ",".join(typen), "limit": 5})
        return self._pruefen(r, "die Suche").json()

    def selbsttest(self):
        """Fuer den Knopf 'Testen': Geraete UND eine echte Suche, wie beim Abspielen. Gibt einen Satz zurueck."""
        teile = []
        fehlt = self.fehlende_berechtigungen()
        if fehlt:
            return f"Es fehlen Berechtigungen ({', '.join(fehlt)}). {NEU_VERBINDEN}"
        geraete = self.geraete()
        teile.append(("Geraete: " + ", ".join(f"{g['name']} ({g['type']})" for g in geraete)) if geraete else
                     "Gerade ist keine Spotify-App offen - beim ersten 'Spiel ...' startet Jarvis sie selbst.")
        ziel = self.ziel_finden("Highway to Hell von AC/DC", "titel")
        teile.append(f"Suche ok (gefunden: {ziel['name']}).")
        return "Alles in Ordnung. " + " ".join(teile)

    def _eigene_playlist(self, name):
        r = self._pruefen(self._api("GET", "/me/playlists", params={"limit": 50}), "Playlists")
        listen = [p for p in r.json().get("items", []) if p]
        namen = {_norm(p.get("name")): p for p in listen}
        n = _norm(name)
        if n in namen:
            return namen[n]
        for k, p in namen.items():
            if n and (n in k or k in n):
                return p
        treffer = difflib.get_close_matches(n, list(namen), n=1, cutoff=0.6)
        return namen[treffer[0]] if treffer else None

    def ziel_finden(self, suche, art="auto"):
        """Gibt {'name', 'uri' oder 'uris', 'art'} zurueck."""
        suche = (suche or "").strip()
        if art == "lieblingssongs":
            r = self._pruefen(self._api("GET", "/me/tracks", params={"limit": 50}), "Lieblingssongs")
            uris = [i["track"]["uri"] for i in r.json().get("items", []) if i.get("track")]
            if not uris:
                raise SpotifyFehler("In deinen Lieblingssongs ist noch nichts gespeichert.")
            return {"name": "deine Lieblingssongs", "uris": uris, "art": "lieblingssongs"}
        if not suche:
            raise SpotifyFehler("Was soll ich spielen?")
        if art in ("eigene_playlist", "auto", "playlist"):
            p = self._eigene_playlist(suche) if art != "playlist" or "meine" in _norm(suche) else None
            if p:
                return {"name": f"deine Playlist {p['name']}", "uri": p["uri"], "art": "playlist"}
            if art == "eigene_playlist":
                raise SpotifyFehler(f"Ich finde keine Playlist namens {suche} in deiner Bibliothek.")
        typen = {"titel": ["track"], "kuenstler": ["artist"], "album": ["album"], "playlist": ["playlist"]}.get(
            art, ["track", "artist", "album", "playlist"])
        anfrage = suche
        if art in ("titel", "auto", "album") and " von " in f" {suche} ":
            # "Highway to Hell von AC/DC" -> gezielt nach Titel und Kuenstler suchen
            werk, kuenstler = suche.rsplit(" von ", 1) if " von " in suche else (suche, "")
            if werk.strip() and kuenstler.strip():
                anfrage = f"{werk.strip()} artist:{kuenstler.strip()}"
                if art == "auto":
                    typen = ["track", "album"]
        daten = self._suchen(anfrage, typen)
        best = (daten.get("best_match") or {}).get("items") or []
        kandidaten = []
        if best and best[0]:
            kandidaten.append(best[0])
        for typ in typen:
            kandidaten += [x for x in (daten.get(typ + "s") or {}).get("items", []) if x]
        if not kandidaten:
            raise SpotifyFehler(f"Ich habe zu {suche} auf Spotify nichts gefunden.")
        x = kandidaten[0]
        typ = x.get("type", typen[0])
        if typ == "track":
            kuenstler = ", ".join(a["name"] for a in x.get("artists", [])[:2])
            return {"name": f"{x['name']} von {kuenstler}" if kuenstler else x["name"], "uris": [x["uri"]], "art": "titel",
                    "album_uri": (x.get("album") or {}).get("uri"), "position": max(0, (x.get("track_number") or 1) - 1)}
        if typ == "artist":
            return {"name": f"Musik von {x['name']}", "uri": x["uri"], "art": "kuenstler"}
        if typ == "album":
            return {"name": f"das Album {x['name']}", "uri": x["uri"], "art": "album"}
        return {"name": f"die Playlist {x['name']}", "uri": x["uri"], "art": "playlist"}

    # ------------------------------------------------------------ Abspielen

    def _abspielen_auf(self, geraet_id, ziel, zufall):
        if zufall is not None:
            self._api("PUT", "/me/player/shuffle", params={"state": "true" if zufall else "false", "device_id": geraet_id})
        if "uri" in ziel:
            koerper = {"context_uri": ziel["uri"]}
        elif ziel.get("art") == "titel" and ziel.get("album_uri"):
            # Song im Album-Zusammenhang starten: danach geht es weiter, statt nach einem Lied zu verstummen
            koerper = {"context_uri": ziel["album_uri"], "offset": {"uri": ziel["uris"][0]}}
        else:
            koerper = {"uris": ziel["uris"]}
        r = self._api("PUT", "/me/player/play", params={"device_id": geraet_id}, json=koerper)
        if r.status_code == 404 and "offset" in koerper:
            r = self._api("PUT", "/me/player/play", params={"device_id": geraet_id}, json={"uris": ziel["uris"]})
        self._pruefen(r, "Wiedergabe")

    def playlist_titel(self, uri, anzahl=100):
        """Titel einer eigenen Playlist als Liste von URIs (fuer die Wiedergabe ueber ein anderes Konto)."""
        pid = (uri or "").split(":")[-1]
        r = self._pruefen(self._api("GET", f"/playlists/{pid}/items", params={"limit": anzahl}), "Playlist")
        uris = []
        for eintrag in r.json().get("items", []):
            titel = (eintrag or {}).get("item") or (eintrag or {}).get("track") or {}
            if titel.get("uri", "").startswith("spotify:track:"):
                uris.append(titel["uri"])
        if not uris:
            raise SpotifyFehler("Die Playlist ist leer.")
        return uris

    def spielen(self, suche, art="auto", zufall=None, bibliothek=None):
        """Sucht und spielt. Prueft danach, ob wirklich Musik laeuft. Gibt einen Satz fuer die Antwort zurueck.

        bibliothek: ein anderes angemeldetes Konto (z. B. vom Stimmprofil der Freundin), dessen Playlists und
        Lieblingssongs gemeint sind, waehrend die Musik ueber dieses Konto (die Spotify-App am PC) laeuft."""
        ziel = (bibliothek or self).ziel_finden(suche, art)
        if bibliothek is not None and bibliothek is not self and ziel["name"].startswith("deine Playlist"):
            # eigene (evtl. private) Playlist eines anderen Kontos: als Titelliste abspielen
            ziel = {"name": ziel["name"], "uris": bibliothek.playlist_titel(ziel["uri"]), "art": "playlist"}
        if zufall is None and ziel["art"] in ("lieblingssongs",):
            zufall = True
        geraet = self.geraet_sicherstellen()
        for versuch in range(2):
            try:
                self._abspielen_auf(geraet["id"], ziel, zufall)
            except KeinGeraet:
                geraet = self.geraet_sicherstellen()
                self._api("PUT", "/me/player", json={"device_ids": [geraet["id"]], "play": False})
                self.warten(1)
                continue
            for _ in range(4):
                self.warten(0.75)
                if self.laeuft():
                    return f"Spiele {ziel['name']}."
            # laeuft nicht: Wiedergabe ausdruecklich auf das Geraet holen und nochmal
            self._api("PUT", "/me/player", json={"device_ids": [geraet["id"]], "play": True})
            self.warten(1)
        if self.laeuft():
            return f"Spiele {ziel['name']}."
        raise SpotifyFehler(f"Ich habe {ziel['name']} an Spotify geschickt, aber es startet nicht. Ist die Spotify-App offen?")

    def laeuft(self):
        r = self._api("GET", "/me/player")
        if r.status_code != 200 or not getattr(r, "content", b"x"):
            return False
        try:
            return bool(r.json().get("is_playing"))
        except Exception:
            return False

    def was_laeuft(self):
        r = self._api("GET", "/me/player/currently-playing")
        if r.status_code == 204 or not getattr(r, "content", b"x"):
            return "Gerade laeuft nichts auf Spotify."
        self._pruefen(r, "Spotify")
        d = r.json()
        x = d.get("item") or {}
        if not x:
            return "Gerade laeuft nichts auf Spotify."
        kuenstler = ", ".join(a["name"] for a in x.get("artists", [])[:2])
        zustand = "Gerade laeuft" if d.get("is_playing") else "Pausiert ist"
        return f"{zustand} {x.get('name')}" + (f" von {kuenstler}." if kuenstler else ".")

    def _lautstaerke_jetzt(self):
        r = self._api("GET", "/me/player")
        try:
            return int(r.json()["device"]["volume_percent"])
        except Exception:
            return 50

    def steuern(self, aktion, wert=None):
        aktion = (aktion or "").lower()
        if aktion == "status":
            return self.was_laeuft()
        if aktion in ("pause", "stopp"):
            r = self._api("PUT", "/me/player/pause")
            if r.status_code in (403, 404) and "PREMIUM" not in self._grund(r).upper():
                return "Es laeuft gerade nichts."
            self._pruefen(r, "Pause")
            return "Pausiert."
        if aktion in ("weiter", "fortsetzen"):
            r = self._api("PUT", "/me/player/play")
            if r.status_code == 404:
                geraet = self.geraet_sicherstellen()
                r = self._api("PUT", "/me/player", json={"device_ids": [geraet["id"]], "play": True})
            self._pruefen(r, "Wiedergabe")
            return "Weiter geht's."
        if aktion in ("naechster", "naechstes"):
            self._pruefen(self._api("POST", "/me/player/next"), "Naechstes Lied")
            self.warten(0.8)
            return self.was_laeuft()
        if aktion in ("vorheriger", "zurueck"):
            self._pruefen(self._api("POST", "/me/player/previous"), "Vorheriges Lied")
            self.warten(0.8)
            return self.was_laeuft()
        if aktion in ("lauter", "leiser", "lautstaerke"):
            if aktion == "lautstaerke":
                neu = int(wert if wert is not None else 50)
            else:
                schritt = int(wert or 15)
                neu = self._lautstaerke_jetzt() + (schritt if aktion == "lauter" else -schritt)
            neu = max(0, min(100, neu))
            self._pruefen(self._api("PUT", "/me/player/volume", params={"volume_percent": neu}), "Lautstaerke")
            return f"Lautstaerke {neu} Prozent."
        if aktion in ("zufall_an", "zufall_aus"):
            self._pruefen(self._api("PUT", "/me/player/shuffle", params={"state": "true" if aktion == "zufall_an" else "false"}), "Zufall")
            return "Zufallswiedergabe an." if aktion == "zufall_an" else "Zufallswiedergabe aus."
        if aktion in ("wiederholen_an", "wiederholen_aus"):
            self._pruefen(self._api("PUT", "/me/player/repeat", params={"state": "context" if aktion == "wiederholen_an" else "off"}), "Wiederholen")
            return "Wiederholen an." if aktion == "wiederholen_an" else "Wiederholen aus."
        return f"Die Aktion {aktion} kenne ich nicht."


class KeinGeraet(SpotifyFehler):
    pass


# ---------------------------------------------------------------- Sprachbefehle ohne KI (schnell wie Alexa)

def _n(text):
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    t = re.sub(r"\b(hey|jarvis|bitte|mal|sir|jetzt|doch|kannst du|koenntest du|wuerdest du|please)\b", " ", t)
    return re.sub(r"\s+", " ", t).strip()


_STEUERUNG = [
    ("pause", r"pause|pausier(e|en)?( die)?( musik)?|musik (aus|stopp|stop|pausieren|anhalten|pause)|(halt|stopp|stop)( die)? musik( an)?"),
    ("weiter", r"weiterspielen|musik (weiter|an|fortsetzen)|fortsetzen|setz(e)? (die )?musik fort|spiel(e)? weiter|resume"),
    ("naechster", r"(das )?naechste(s|r)? (lied|song|titel|track)|naechster|skip|ueberspring(en|e)?( das lied| den song)?|anderes lied"),
    ("vorheriger", r"(das )?vorherige(s|r)? (lied|song|titel|track)|(das )?letzte(s|r)? (lied|song)|lied zurueck|song zurueck"),
    ("lauter", r"(musik |mach (die musik |es )?)?lauter|dreh (die musik )?(lauter|auf)"),
    ("leiser", r"(musik |mach (die musik |es )?)?leiser|dreh (die musik )?leiser"),
    ("status", r"was (laeuft|spielt|ist das) (gerade|da|fuer ein lied)?|welches lied (ist das|laeuft)|wie heisst (das lied|der song|dieses lied)|was hoere ich gerade"),
    ("zufall_an", r"(zufallswiedergabe|shuffle|zufall) an|misch(e)? (die musik|die playlist)?"),
    ("zufall_aus", r"(zufallswiedergabe|shuffle|zufall) aus"),
]


def lokaler_befehl(text):
    """Erkennt eindeutige Musik-Befehle. Gibt (aktion, wert) zurueck oder None.
    aktion = Steuer-Aktion oder 'spielen' (wert = (suche, art))."""
    t = _n(text)
    if not t or len(t.split()) > 12:
        return None
    for aktion, muster in _STEUERUNG:
        if re.fullmatch(muster, t):
            return aktion, None
    m = re.fullmatch(r"(?:musik |lautstaerke |volume )(?:auf )?(\d{1,3})(?: prozent)?|(?:mach |stell )?(?:die )?(?:musik|lautstaerke) auf (\d{1,3})(?: prozent)?", t)
    if m:
        return "lautstaerke", int(m.group(1) or m.group(2))
    if re.fullmatch(r"spiel(e)? (meine )?(lieblingssongs|lieblingslieder|lieblingsmusik|gespeicherten songs|lieblings songs)( auf spotify)?|spiel(e)? meine musik( auf spotify)?", t):
        return "spielen", ("", "lieblingssongs")
    m = re.fullmatch(r"spiel(?:e)? (?:auf spotify |bei spotify )?(.+?)(?: auf spotify| bei spotify| ueber spotify)", t)
    if m:
        return "spielen", _art_erkennen(m.group(1))
    m = re.fullmatch(r"spiel(?:e)? (das lied|den song|den titel|lied|song|musik von|lieder von|songs von|etwas von|was von|das album|album|die playlist|playlist|meine playlist) (.+)", t)
    if m:
        return "spielen", _art_erkennen(m.group(1) + " " + m.group(2))
    return None


def _art_erkennen(text):
    t = _n(text)
    for praefix, art in (("meine playlist ", "eigene_playlist"), ("die playlist ", "playlist"), ("playlist ", "playlist"),
                         ("das album ", "album"), ("album ", "album"), ("musik von ", "kuenstler"), ("lieder von ", "kuenstler"),
                         ("songs von ", "kuenstler"), ("etwas von ", "kuenstler"), ("was von ", "kuenstler"),
                         ("das lied ", "titel"), ("den song ", "titel"), ("den titel ", "titel"), ("lied ", "titel"), ("song ", "titel")):
        if t.startswith(praefix):
            return t[len(praefix):], art
    return t, "auto"
