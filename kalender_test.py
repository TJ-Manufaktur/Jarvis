"""Test der Kalender-Anbindung ohne Internet: nachgebautes Google, iCloud (CalDAV) und eine iCal-Adresse."""
import datetime as dt
import json
import tempfile
import threading
import urllib.parse
from pathlib import Path

import requests

import kalender

BENUTZER, PASSWORT = "test@icloud.com", "abcd-efgh-ijkl-mnop"


class _Antwort:
    def __init__(self, status, inhalt=b"", headers=None):
        self.status_code = status
        if isinstance(inhalt, (dict, list)):
            inhalt = json.dumps(inhalt).encode()
        self.content = inhalt if isinstance(inhalt, bytes) else inhalt.encode()
        self.text = self.content.decode("utf-8", "replace")
        self.headers = headers or {}

    def json(self):
        return json.loads(self.content)


def _utc(wert):
    return wert.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _ics(uid, titel, start, ende, extra=""):
    return ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Test//DE\r\nX-WR-CALNAME:Feiertage und Familie\r\n"
            f"BEGIN:VEVENT\r\nUID:{uid}\r\nDTSTAMP:20260101T000000Z\r\nDTSTART:{_utc(start)}\r\nDTEND:{_utc(ende)}\r\n"
            f"SUMMARY:{titel}\r\n{extra}END:VEVENT\r\nEND:VCALENDAR\r\n")


class FalscherServer:
    def __init__(self):
        heute = dt.datetime.combine(dt.date.today(), dt.time(10, 0)).astimezone()
        self.heute = heute
        self.protokoll = []
        self.token_gueltig = True
        self.ha_neu = []
        self.ha_termine = {
            "calendar.tobias": [{"summary": "Werkstatt", "start": {"dateTime": (heute + dt.timedelta(hours=6)).isoformat()},
                                 "end": {"dateTime": (heute + dt.timedelta(hours=7)).isoformat()}, "uid": "ha1"}],
            "calendar.lisa": [{"summary": "Yoga Lisa", "start": {"dateTime": heute.isoformat()},
                               "end": {"dateTime": (heute + dt.timedelta(hours=1)).isoformat()}, "uid": "ha2"}],
            "calendar.muell": [{"summary": "Gelber Sack", "start": {"date": heute.date().isoformat()},
                                "end": {"date": (heute.date() + dt.timedelta(days=1)).isoformat()}}]}
        self.google = {"primary": [
            {"id": "g1", "iCalUID": "gemeinsam@google.com", "status": "confirmed", "summary": "Zahnarzt",
             "start": {"dateTime": heute.isoformat()}, "end": {"dateTime": (heute + dt.timedelta(hours=1)).isoformat()}},
            {"id": "g2_20261224", "recurringEventId": "g2", "iCalUID": "serie@google.com", "summary": "Stand-up",
             "start": {"dateTime": (heute + dt.timedelta(hours=3)).isoformat()},
             "end": {"dateTime": (heute + dt.timedelta(hours=3, minutes=15)).isoformat()}}],
            "feiertage@group": [{"id": "f1", "summary": "Feiertag", "start": {"date": heute.date().isoformat()},
                                 "end": {"date": (heute.date() + dt.timedelta(days=1)).isoformat()}}]}
        s = heute + dt.timedelta(hours=5)
        self.apple = {
            "/123/calendars/privat/einzel.ics": ['"e1"', _ics("apple-einzel", "Friseur", s, s + dt.timedelta(minutes=45))],
            "/123/calendars/privat/serie.ics": ['"e2"', _ics("apple-serie", "Training", heute - dt.timedelta(days=7, hours=-8),
                                                             heute - dt.timedelta(days=7, hours=-9), "RRULE:FREQ=DAILY;COUNT=30\r\n")]}
        # iCal-Adresse: enthaelt denselben Termin wie Google (soll nur einmal erscheinen) und einen eigenen
        self.ical = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Test//DE\r\nX-WR-CALNAME:Feiertage und Familie\r\n"
                     f"BEGIN:VEVENT\r\nUID:gemeinsam@google.com\r\nDTSTAMP:20260101T000000Z\r\nDTSTART:{_utc(heute)}\r\n"
                     f"DTEND:{_utc(heute + dt.timedelta(hours=1))}\r\nSUMMARY:Zahnarzt\r\nEND:VEVENT\r\n"
                     f"BEGIN:VEVENT\r\nUID:oma@ical\r\nDTSTAMP:20260101T000000Z\r\nDTSTART;VALUE=DATE:{heute:%Y%m%d}\r\n"
                     "SUMMARY:Oma Geburtstag\r\nRRULE:FREQ=YEARLY\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")

    # ---- requests.Session-Schnittstelle
    def get(self, url, timeout=None):
        self.protokoll.append(("GET", url))
        if url == "https://beispiel.de/geheim/basic.ics":
            return _Antwort(200, self.ical)
        return _Antwort(404, "nicht gefunden")

    def post(self, url, data=None, timeout=None):
        self.protokoll.append(("POST", url, (data or {}).get("grant_type")))
        if url == kalender.GOOGLE_REVOKE:
            return _Antwort(200)
        if data.get("grant_type") == "refresh_token" and not self.token_gueltig:
            return _Antwort(400, {"error": "invalid_grant"})
        assert data.get("client_secret") == "geheim-123"
        if data.get("grant_type") == "authorization_code":
            assert data.get("code") == "abc" and data.get("code_verifier")
        return _Antwort(200, {"access_token": "zugang", "expires_in": 3600, "refresh_token": "erneuern",
                              "scope": kalender.GOOGLE_SCOPES})

    def request(self, methode, url, headers=None, timeout=None, params=None, json=None, auth=None, data=None,
                allow_redirects=True):
        teile = urllib.parse.urlparse(url)
        self.protokoll.append((methode, url, json))
        if teile.hostname == "www.googleapis.com":
            assert headers["Authorization"] == "Bearer zugang"
            return self._google(methode, teile.path.split("/calendar/v3", 1)[1], params, json)
        if teile.hostname == "ha.local":
            assert headers["Authorization"] == "Bearer ha-token"
            return self._ha(methode, teile.path, params, json)
        if auth != (BENUTZER, PASSWORT):
            return _Antwort(401)
        if teile.hostname == "caldav.icloud.com":
            return _Antwort(301, headers={"Location": "https://p42-caldav.icloud.com" + teile.path})
        if teile.hostname == "boese.icloud.com.example":
            return _Antwort(200)
        assert teile.hostname == "p42-caldav.icloud.com", teile.hostname
        return self._dav(methode, teile.path, data, headers or {})

    def _ha(self, methode, pfad, params, body):
        if pfad == "/api/calendars":
            return _Antwort(200, [{"entity_id": "calendar.tobias", "name": "Tobias"},
                                  {"entity_id": "calendar.lisa", "name": "Lisa"},
                                  {"entity_id": "calendar.muell", "name": "Muellabfuhr"}])
        if pfad.startswith("/api/states/"):
            e = pfad.rsplit("/", 1)[1]
            if e == "calendar.weg":
                return _Antwort(404, {"message": "Entity not found."})
            return _Antwort(200, {"entity_id": e, "attributes": {"friendly_name": e.split(".")[1].capitalize(),
                                                                  "supported_features": 0 if e == "calendar.muell" else 7}})
        if pfad.startswith("/api/calendars/"):
            assert params["start"] and params["end"]
            e = pfad.rsplit("/", 1)[1]
            return _Antwort(200, self.ha_termine.get(e, []))
        if pfad == "/api/services/calendar/create_event":
            self.ha_neu.append(body)
            return _Antwort(200, [])
        return _Antwort(404)

    def _google(self, methode, pfad, params, body):
        if pfad == "/users/me/calendarList":
            return _Antwort(200, {"items": [
                {"id": "primary", "summary": "ich@gmail.com", "accessRole": "owner", "primary": True, "selected": True},
                {"id": "feiertage@group", "summary": "Feiertage", "accessRole": "reader", "selected": True},
                {"id": "versteckt", "summary": "Alt", "accessRole": "owner", "hidden": True}]})
        teile = [urllib.parse.unquote(t) for t in pfad.split("/")]
        kal = teile[2]
        if methode == "GET":
            assert params["singleEvents"] == "true"
            return _Antwort(200, {"items": self.google[kal]})
        if methode == "POST":
            neu = dict(body, id=f"neu{len(self.google[kal])}", iCalUID=f"neu{len(self.google[kal])}@google.com")
            self.google[kal].append(neu)
            return _Antwort(200, neu)
        ereignis = next(e for e in self.google[kal] if e["id"] == teile[4])
        if methode == "DELETE":
            self.google[kal].remove(ereignis)
            return _Antwort(204)
        if methode == "PATCH":
            ereignis.update(body)
            return _Antwort(200, ereignis)
        return _Antwort(405)

    def _dav(self, methode, pfad, body, kopf):
        def multi(antworten):
            return _Antwort(207, '<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" '
                                 'xmlns:c="urn:ietf:params:xml:ns:caldav">' + "".join(antworten) + "</d:multistatus>")
        text = body.decode() if isinstance(body, bytes) else (body or "")
        if methode == "PROPFIND" and "current-user-principal" in text:
            return multi(['<d:response><d:href>/</d:href><d:propstat><d:prop><d:current-user-principal>'
                          '<d:href>/123/principal/</d:href></d:current-user-principal></d:prop></d:propstat></d:response>'])
        if methode == "PROPFIND" and "calendar-home-set" in text:
            return multi(['<d:response><d:href>/123/principal/</d:href><d:propstat><d:prop><c:calendar-home-set>'
                          '<d:href>https://p42-caldav.icloud.com:443/123/calendars/</d:href></c:calendar-home-set>'
                          '</d:prop></d:propstat></d:response>'])
        if methode == "PROPFIND":
            return multi([
                '<d:response><d:href>/123/calendars/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/>'
                '</d:resourcetype></d:prop></d:propstat></d:response>',
                '<d:response><d:href>/123/calendars/privat/</d:href><d:propstat><d:prop><d:displayname>Privat'
                '</d:displayname><d:resourcetype><d:collection/><c:calendar/></d:resourcetype>'
                '<c:supported-calendar-component-set><c:comp name="VEVENT"/></c:supported-calendar-component-set>'
                '</d:prop></d:propstat></d:response>',
                '<d:response><d:href>/123/calendars/aufgaben/</d:href><d:propstat><d:prop><d:displayname>Erinnerungen'
                '</d:displayname><d:resourcetype><d:collection/><c:calendar/></d:resourcetype>'
                '<c:supported-calendar-component-set><c:comp name="VTODO"/></c:supported-calendar-component-set>'
                '</d:prop></d:propstat></d:response>'])
        if methode == "REPORT":
            assert pfad == "/123/calendars/privat/" and kopf.get("Depth") == "1" and "time-range" in text
            return multi([f'<d:response><d:href>{h}</d:href><d:propstat><d:prop><d:getetag>{e}</d:getetag>'
                          f'<c:calendar-data>{i.replace("&", "&amp;").replace("<", "&lt;")}</c:calendar-data></d:prop>'
                          '</d:propstat></d:response>' for h, (e, i) in self.apple.items()])
        if methode == "PUT":
            if kopf.get("If-None-Match") == "*" and pfad in self.apple:
                return _Antwort(412)
            if kopf.get("If-Match") and self.apple.get(pfad, [None])[0] != kopf["If-Match"]:
                return _Antwort(412)
            self.apple[pfad] = [f'"e{len(self.apple) + 10}"', text]
            return _Antwort(201)
        if methode == "DELETE":
            if kopf.get("If-Match") and self.apple.get(pfad, [None])[0] != kopf["If-Match"]:
                return _Antwort(412)
            self.apple.pop(pfad, None)
            return _Antwort(204)
        return _Antwort(405)


def _fehler(funktion, *args, **kw):
    try:
        funktion(*args, **kw)
    except kalender.KalenderFehler as e:
        return str(e)
    raise AssertionError(f"{funktion.__name__} haette einen Fehler melden muessen")


def pruefen():
    srv = FalscherServer()
    tmp = Path(tempfile.mkdtemp())
    client_pfad = tmp / kalender.CLIENT_DATEI
    k = kalender.Kalender(tmp / "profil", client_pfad, sitzung=srv, ha=lambda: ("http://ha.local:8123/", "ha-token"))
    heute = srv.heute.date()

    # Geheimnisse
    assert kalender.entschuetzen(kalender.schuetzen("äb-12 ")) == "äb-12 "
    # Zugangsdatei
    assert "Desktop" in _fehler(kalender.google_client_lesen, json.dumps({"web": {"client_id": "x", "client_secret": "y"}}))
    _fehler(kalender.google_client_lesen, "kein json")
    datei = {"installed": {"client_id": "123-abc.apps.googleusercontent.com", "client_secret": "geheim-123"}}
    assert kalender.google_client_lesen(json.dumps(datei))["client_secret"] == "geheim-123"
    assert "Noch kein Kalender" in k.zustand() and "noch kein Kalender" in k.termine_text()
    client_pfad.write_text(json.dumps(datei), encoding="utf-8")

    # Google-Anmeldung ueber den echten lokalen Rueckruf
    def browser(url):
        werte = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        assert werte["code_challenge_method"] == ["S256"] and werte["access_type"] == ["offline"]
        ziel = werte["redirect_uri"][0] + "?" + urllib.parse.urlencode({"code": "abc", "state": werte["state"][0]})
        threading.Thread(target=lambda: requests.get(ziel, timeout=5, proxies={"http": None, "https": None}),
                         daemon=True).start()
    k.google_verbinden(browser, zeitlimit=20)
    assert k.google_verbunden and json.loads(k.token_pfad.read_text())["refresh_token"] == "erneuern"

    # iCal-Adresse und Apple
    assert "https://" in _fehler(k.ical_hinzufuegen, "ftp://x")
    assert k.ical_hinzufuegen("webcal://beispiel.de/geheim/basic.ics") == "Feiertage und Familie"
    assert "Apple hat die Anmeldung abgelehnt" in _fehler(k.apple_verbinden, BENUTZER, "falsch")
    assert k.apple_verbinden(BENUTZER, " abcd-efgh-ijkl-mnop ") == ["Privat"]          # Erinnerungen ausgeblendet
    roh = k.zugang_pfad.read_text(encoding="utf-8")
    assert PASSWORT not in roh and "geheim/basic" in roh

    # Home Assistant: pro Profil nur die eigenen Kalender
    assert [e for e, _ in k.ha_alle()] == ["calendar.tobias", "calendar.lisa", "calendar.muell"]
    k.ha_auswahl_setzen(["calendar.tobias", "calendar.muell", "calendar.weg", "sensor.x"])
    assert k.ha_auswahl() == ["calendar.tobias", "calendar.muell", "calendar.weg"]
    lisa = kalender.Kalender(tmp / "lisa", client_pfad, sitzung=srv, ha=lambda: ("http://ha.local:8123", "ha-token"))
    lisa.ha_auswahl_setzen(["calendar.lisa"])
    assert "Yoga Lisa" in lisa.termine_text(heute, 1) and "Werkstatt" not in lisa.termine_text(heute, 1)
    assert "Eingetragen" in lisa.eintragen("Kaffee", (srv.heute + dt.timedelta(days=2)).isoformat())
    assert srv.ha_neu[-1]["entity_id"] == "calendar.lisa" and "start_date_time" in srv.ha_neu[-1]
    lisa.eintragen("Ausflug", (heute + dt.timedelta(days=5)).isoformat())
    assert srv.ha_neu[-1]["start_date"] == (heute + dt.timedelta(days=5)).isoformat()
    assert srv.ha_neu[-1]["end_date"] == (heute + dt.timedelta(days=6)).isoformat()
    ohne_ha = kalender.Kalender(tmp / "gast", client_pfad, sitzung=srv)
    assert "nicht eingerichtet" in _fehler(ohne_ha.ha_alle)

    # Lesen
    text = k.termine_text(heute, 1)
    for wort in ("Zahnarzt", "Stand-up", "Feiertag", "Friseur", "Training", "Oma Geburtstag", "[ich@gmail.com]", "[Privat]",
                 "Werkstatt", "Gelber Sack"):
        assert wort in text, (wort, text)
    assert text.count("Zahnarzt") == 1, text                                   # doppelt ueber iCal -> nur einmal
    assert PASSWORT not in text and "beispiel.de" not in text and "ganztags" in text and "Yoga Lisa" not in text
    assert "Training" in k.termine_text(heute + dt.timedelta(days=3), 1)          # Serie wird aufgeloest
    assert "Keine Termine" in k.termine_text(heute, 3, suche="gibtsnicht")

    # Schreiben
    morgen = (srv.heute + dt.timedelta(days=1)).replace(hour=15, minute=0)
    assert "Eingetragen" in k.eintragen("Elternabend", morgen.strftime("%Y-%m-%dT%H:%M"), ort="Schule")
    neu = srv.google["primary"][-1]
    assert neu["summary"] == "Elternabend" and neu["location"] == "Schule"
    assert zeit_ok(neu["start"]["dateTime"], morgen) and zeit_ok(neu["end"]["dateTime"], morgen + dt.timedelta(hours=1))
    namen = [z["name"] for z in k.schreibbare()]
    assert "Feiertage" not in namen and "Muell" not in namen and "Tobias" in namen     # nur Lesen
    assert "Eingetragen" in k.eintragen("Urlaub", (heute + dt.timedelta(days=10)).isoformat(),
                                        (heute + dt.timedelta(days=12)).isoformat(), kalender="privat")
    urlaub = [i for _, i in srv.apple.values() if "Urlaub" in i][0]
    assert f"DTSTART;VALUE=DATE:{heute + dt.timedelta(days=10):%Y%m%d}" in urlaub
    assert f"DTEND;VALUE=DATE:{heute + dt.timedelta(days=13):%Y%m%d}" in urlaub        # Ende = Tag danach
    assert "Einen Kalender 'Arbeit'" in _fehler(k.eintragen, "X", morgen.isoformat(), kalender="Arbeit")
    assert "vor dem Beginn" in _fehler(k.eintragen, "X", morgen.isoformat(), (morgen - dt.timedelta(hours=1)).isoformat())
    k.standard_setzen("Privat")
    k.eintragen("Kino", morgen.isoformat(), dauer_minuten=120)
    assert any("Kino" in i for _, i in srv.apple.values())

    # Aendern und Loeschen
    text = k.termine_text(heute, 1)
    nummer = {zeile.split(")")[0] for zeile in text.splitlines() if "Friseur" in zeile}.pop()
    friseur = k.termin_finden(nummer)
    assert "Geaendert" in k.aendern(friseur, start=morgen.isoformat())
    geaendert = srv.apple["/123/calendars/privat/einzel.ics"][1]
    assert _utc(morgen) in geaendert and _utc(morgen + dt.timedelta(minutes=45)) in geaendert  # Dauer bleibt
    assert "nicht mehr" not in geaendert
    k.termine_text(heute, 1)
    training = next(t for t in k._letzte.values() if t["titel"] == "Training")
    assert "Serientermin" in _fehler(k.loeschen, training)
    oma = next(t for t in k._letzte.values() if t["titel"] == "Oma Geburtstag")
    assert "nur zum Lesen" in _fehler(k.loeschen, oma)
    feiertag = next(t for t in k._letzte.values() if t["titel"] == "Feiertag")
    assert "darf ich nichts" in _fehler(k.aendern, feiertag, titel="X")
    werkstatt = next(t for t in k._letzte.values() if t["titel"] == "Werkstatt")
    assert "Home-Assistant-Kalender" in _fehler(k.loeschen, werkstatt)
    standup = next(t for t in k._letzte.values() if t["titel"] == "Stand-up")
    assert "nur dieser eine Termin" in k.loeschen(standup)
    assert ("DELETE", "https://www.googleapis.com/calendar/v3/calendars/primary/events/g2_20261224", None) in srv.protokoll
    assert "mehrere passende" in _fehler(k.termin_finden, suche="a")                    # Zahnarzt, Elternabend, ...
    assert k.termin_finden(suche="Elternabend")["titel"] == "Elternabend"

    # Fremde Weiterleitung wird nicht mit Passwort verfolgt
    srv.request = _umleiten(srv.request)
    k._apple_kal = None
    assert "fremde Adresse" in _fehler(k._apple_kalender)

    # Google-Anmeldung abgelaufen
    srv.token_gueltig = False
    token = json.loads(k.token_pfad.read_text())
    token["ablauf"] = 0
    k.token_pfad.write_text(json.dumps(token))
    k._google_kal = None
    k._apple_kal = []
    assert "neu anmelden" in k.termine_text(heute, 1) and not k.token_pfad.exists()

    # Trennen
    k.apple_trennen()
    k.ical_entfernen()
    k.ha_auswahl_setzen([])
    assert not k.eingerichtet
    return True


def _umleiten(alt):
    def neu(methode, url, **kw):
        if "p42" in url and methode == "PROPFIND":
            return _Antwort(301, headers={"Location": "https://boese.example.com/abgreifen"})
        return alt(methode, url, **kw)
    return neu


def zeit_ok(text, erwartet):
    return dt.datetime.fromisoformat(text) == erwartet


if __name__ == "__main__":
    print("OK" if pruefen() else "FEHLER")
