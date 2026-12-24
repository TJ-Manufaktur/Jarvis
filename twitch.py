"""Twitch-Chat fuer Jarvis: Anmeldung per Geraete-Code, Chat lesen (EventSub WebSocket), in den Chat schreiben.

Offizielle Twitch-Schnittstellen:
- Anmeldung: Device Code Flow (id.twitch.tv/oauth2/device), die App ist bei Twitch als "Oeffentlich" registriert,
  es gibt kein Client-Secret. Der Nutzer gibt einen kurzen Code auf twitch.tv/activate ein.
- Lesen: EventSub ueber WebSocket, Ereignis channel.chat.message (Scope user:read:chat).
- Schreiben: POST helix/chat/messages (Scope user:write:chat), hoechstens 500 Zeichen.
Token gehen nie an die KI, in den Chat oder in Logs.
"""

import asyncio
import json
import os
import re
import threading
import time
from pathlib import Path

import requests

AUTH = "https://id.twitch.tv/oauth2"
HELIX = "https://api.twitch.tv/helix"
EVENTSUB_WS = "wss://eventsub.wss.twitch.tv/ws?keepalive_timeout_seconds=30"
SCOPES = "user:read:chat user:write:chat"
TOKEN_DATEI = "twitch_token.json"
PRAEFIX = "[Jarvis] "

# wer den Chat-Befehl nutzen darf (Einstellung twitch_wer)
WER = {
    "alle": "Alle Zuschauer",
    "abonnenten": "Abonnenten, VIPs und Mods",
    "mods": "Nur Mods",
    "ich": "Nur ich (Streamer)",
}


class TwitchFehler(Exception):
    """Fehler mit einer Meldung, die man dem Nutzer direkt sagen kann."""


def darf(rollen, wer):
    """rollen: Menge aus broadcaster, moderator, vip, subscriber, founder ..."""
    if "broadcaster" in rollen:
        return True
    if wer == "alle":
        return True
    if wer == "mods":
        return "moderator" in rollen
    if wer == "abonnenten":
        return bool(rollen & {"moderator", "vip", "subscriber", "founder"})
    return False


def befehl_text(text, befehl):
    """'!jarvis wie spaet ist es' -> 'wie spaet ist es'; None, wenn die Nachricht kein Befehl ist."""
    befehl = (befehl or "!jarvis").strip().lower()
    t = (text or "").strip()
    if not befehl or not t.lower().startswith(befehl):
        return None
    rest = t[len(befehl):]
    if rest and not rest[0].isspace() and rest[0] not in ",:":
        return None                     # z. B. "!jarvisfan" ist kein Befehl
    return rest.lstrip(" ,:").strip()


def chat_tauglich(text, laenge=480):
    """KI-Antwort fuer den Chat: eine Zeile, ohne Markdown und Links, gekuerzt."""
    t = re.sub(r"[*_`#>]+", "", text or "")
    t = re.sub(r"https?://\S+|www\.\S+", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > laenge:
        t = t[:laenge].rsplit(" ", 1)[0].rstrip(",;:") + " ..."
    return t


class Twitch:
    def __init__(self, client_id, token_pfad, sitzung=None, ws_url=EVENTSUB_WS):
        self.client_id = (client_id or "").strip()
        self.token_pfad = Path(token_pfad)
        self.http = sitzung or requests.Session()
        self.ws_url = ws_url
        self._lock = threading.RLock()

    # ------------------------------------------------------------ Token
    def _token(self):
        try:
            return json.loads(self.token_pfad.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _token_speichern(self, daten, nutzer=None):
        alt = self._token()
        neu = {"access_token": daten["access_token"], "refresh_token": daten.get("refresh_token") or alt.get("refresh_token"),
               "ablauf": time.time() + int(daten.get("expires_in", 14400)) - 120,
               "user_id": (nutzer or {}).get("id") or alt.get("user_id"),
               "login": (nutzer or {}).get("login") or alt.get("login")}
        tmp = Path(str(self.token_pfad) + ".tmp")
        tmp.write_text(json.dumps(neu), encoding="utf-8")
        os.replace(tmp, self.token_pfad)

    @property
    def verbunden(self):
        t = self._token()
        return bool(t.get("refresh_token") and t.get("user_id"))

    @property
    def kanal(self):
        return self._token().get("login") or ""

    def trennen(self):
        t = self._token()
        if t.get("access_token"):
            try:
                self.http.post(AUTH + "/revoke", data={"client_id": self.client_id, "token": t["access_token"]}, timeout=10)
            except requests.exceptions.RequestException:
                pass
        try:
            self.token_pfad.unlink()
        except OSError:
            pass

    # ------------------------------------------------------------ Anmeldung (Geraete-Code)
    def anmeldung_starten(self):
        if not self.client_id:
            raise TwitchFehler("Bitte zuerst die Client-ID deiner Twitch-App eintragen.")
        try:
            r = self.http.post(AUTH + "/device", data={"client_id": self.client_id, "scopes": SCOPES}, timeout=15)
        except requests.exceptions.RequestException:
            raise TwitchFehler("Twitch ist gerade nicht erreichbar.")
        if r.status_code != 200:
            raise TwitchFehler("Twitch lehnt die Anmeldung ab. Stimmt die Client-ID, und ist die App bei Twitch als "
                               f"'Oeffentlich' (Public) angelegt? ({r.status_code})")
        return r.json()

    def anmeldung_abwarten(self, daten, abbrechen=None, warten=time.sleep):
        ende = time.time() + int(daten.get("expires_in", 1800))
        pause = max(1, int(daten.get("interval", 5)))
        while time.time() < ende:
            if abbrechen is not None and abbrechen.is_set():
                raise TwitchFehler("Anmeldung abgebrochen.")
            try:
                r = self.http.post(AUTH + "/token", data={
                    "client_id": self.client_id, "scopes": SCOPES, "device_code": daten["device_code"],
                    "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}, timeout=15)
            except requests.exceptions.RequestException:
                warten(pause)
                continue
            if r.status_code == 200:
                token = r.json()
                nutzer = self._nutzer(token["access_token"])
                self._token_speichern(token, nutzer)
                return nutzer.get("display_name") or nutzer.get("login")
            meldung = ""
            try:
                meldung = r.json().get("message", "")
            except ValueError:
                pass
            if meldung == "authorization_pending":
                warten(pause)
                continue
            if meldung == "slow_down":
                pause += 5
                warten(pause)
                continue
            raise TwitchFehler("Die Anmeldung bei Twitch hat nicht geklappt (" + (meldung or str(r.status_code)) + ").")
        raise TwitchFehler("Der Code ist abgelaufen. Bitte erneut verbinden.")

    def _nutzer(self, access_token):
        r = self.http.get(HELIX + "/users", headers={"Authorization": f"Bearer {access_token}", "Client-Id": self.client_id},
                          timeout=15)
        if r.status_code != 200 or not r.json().get("data"):
            raise TwitchFehler(f"Twitch-Konto konnte nicht gelesen werden ({r.status_code}).")
        return r.json()["data"][0]

    def zugang(self, erneuern=False):
        with self._lock:
            t = self._token()
            if not t.get("refresh_token"):
                raise TwitchFehler("Twitch ist nicht verbunden.")
            if not erneuern and t.get("access_token") and time.time() < t.get("ablauf", 0):
                return t["access_token"]
            try:
                r = self.http.post(AUTH + "/token", data={"client_id": self.client_id, "grant_type": "refresh_token",
                                                          "refresh_token": t["refresh_token"]}, timeout=15)
            except requests.exceptions.RequestException:
                raise TwitchFehler("Twitch ist gerade nicht erreichbar.")
            if r.status_code in (400, 401):
                try:
                    self.token_pfad.unlink()
                except OSError:
                    pass
                raise TwitchFehler("Die Twitch-Anmeldung ist abgelaufen. Bitte in den Einstellungen neu verbinden.")
            if r.status_code != 200:
                raise TwitchFehler(f"Twitch ist gerade nicht erreichbar ({r.status_code}).")
            self._token_speichern(r.json())
            return self._token()["access_token"]

    def _api(self, methode, pfad, json_daten=None):
        for versuch in range(2):
            kopf = {"Authorization": f"Bearer {self.zugang(erneuern=versuch > 0)}", "Client-Id": self.client_id}
            try:
                r = self.http.request(methode, HELIX + pfad, headers=kopf, json=json_daten, timeout=15)
            except requests.exceptions.RequestException:
                raise TwitchFehler("Twitch ist gerade nicht erreichbar.")
            if r.status_code == 401 and versuch == 0:
                continue
            return r
        raise TwitchFehler("Die Twitch-Anmeldung ist abgelaufen. Bitte neu verbinden.")

    # ------------------------------------------------------------ Schreiben
    def senden(self, text, antwort_auf=None):
        t = self._token()
        nachricht = PRAEFIX + chat_tauglich(text, 500 - len(PRAEFIX))
        body = {"broadcaster_id": t.get("user_id"), "sender_id": t.get("user_id"), "message": nachricht}
        if antwort_auf:
            body["reply_parent_message_id"] = antwort_auf
        r = self._api("POST", "/chat/messages", body)
        if r.status_code >= 400:
            raise TwitchFehler(f"Twitch hat die Chat-Nachricht abgelehnt ({r.status_code}).")
        daten = (r.json().get("data") or [{}])[0]
        if not daten.get("is_sent", False):
            grund = (daten.get("drop_reason") or {}).get("message") or "unbekannter Grund"
            raise TwitchFehler(f"Chat-Nachricht nicht gesendet: {grund}")
        return True

    # ------------------------------------------------------------ Lesen
    def abonnieren(self, session_id):
        t = self._token()
        body = {"type": "channel.chat.message", "version": "1",
                "condition": {"broadcaster_user_id": t.get("user_id"), "user_id": t.get("user_id")},
                "transport": {"method": "websocket", "session_id": session_id}}
        r = self._api("POST", "/eventsub/subscriptions", body)
        if r.status_code == 403:
            raise TwitchFehler("Twitch verweigert das Lesen des Chats. Bitte in den Einstellungen neu verbinden.")
        if r.status_code not in (200, 202):
            raise TwitchFehler(f"Chat-Abo fehlgeschlagen ({r.status_code}).")

    @staticmethod
    def ereignis(nachricht):
        """EventSub-Nachricht -> {'name','login','user_id','text','id','rollen'} oder None."""
        meta = nachricht.get("metadata", {})
        if meta.get("message_type") != "notification" or meta.get("subscription_type") != "channel.chat.message":
            return None
        ev = nachricht.get("payload", {}).get("event", {})
        return {"name": ev.get("chatter_user_name") or ev.get("chatter_user_login") or "",
                "login": ev.get("chatter_user_login") or "", "user_id": ev.get("chatter_user_id") or "",
                "text": (ev.get("message") or {}).get("text") or "", "id": ev.get("message_id") or "",
                "rollen": {b.get("set_id") for b in ev.get("badges") or [] if b.get("set_id")}}


class ChatLauscher:
    """Haelt die Verbindung zum Twitch-Chat im Hintergrund und ruft bei jeder Nachricht bei_nachricht(ereignis) auf."""

    def __init__(self, twitch, bei_nachricht, status=print):
        self.twitch = twitch
        self.bei_nachricht = bei_nachricht
        self.status = status
        self.stopp = threading.Event()
        self.verbunden = threading.Event()
        self.thread = None

    def starten(self):
        self.stopp.clear()
        self.thread = threading.Thread(target=lambda: asyncio.run(self._schleife()), daemon=True)
        self.thread.start()

    def stoppen(self):
        self.stopp.set()

    async def _schleife(self):
        import aiohttp

        warten = 2
        url = self.twitch.ws_url
        while not self.stopp.is_set():
            try:
                async with aiohttp.ClientSession() as sitzung:
                    url = await self._verbindung(sitzung, url)
                warten = 2
            except TwitchFehler as e:
                self.verbunden.clear()
                self.status(f"Twitch-Chat: {e}")
                if "neu verbinden" in str(e) or "nicht verbunden" in str(e):
                    return
                url = self.twitch.ws_url
            except Exception as e:
                self.verbunden.clear()
                self.status(f"Twitch-Chat getrennt ({type(e).__name__}), verbinde neu ...")
                url = self.twitch.ws_url
            for _ in range(warten * 10):
                if self.stopp.is_set():
                    return
                await asyncio.sleep(0.1)
            warten = min(warten * 2, 60)

    async def _verbindung(self, sitzung, url):
        """Eine Verbindung bis zum Abbruch. Gibt die Adresse fuer die naechste Verbindung zurueck."""
        import aiohttp

        async with sitzung.ws_connect(url, heartbeat=None, autoping=True) as ws:
            frist = 40
            while not self.stopp.is_set():
                try:
                    msg = await ws.receive(timeout=1)
                except asyncio.TimeoutError:
                    frist -= 1
                    if frist <= 0:
                        raise ConnectionError("keine Nachricht von Twitch (Keepalive)")
                    continue
                if msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                    raise ConnectionError(f"Verbindung geschlossen ({ws.close_code})")
                if msg.type != aiohttp.WSMsgType.TEXT:
                    continue
                frist = 40
                daten = json.loads(msg.data)
                art = daten.get("metadata", {}).get("message_type")
                if art == "session_welcome":
                    sitzung_id = daten["payload"]["session"]["id"]
                    if url == self.twitch.ws_url:          # nach einem Reconnect bleiben die Abos bestehen
                        await asyncio.to_thread(self.twitch.abonnieren, sitzung_id)
                    self.verbunden.set()
                    self.status(f"Twitch-Chat verbunden (#{self.twitch.kanal}).")
                elif art == "session_reconnect":
                    return daten["payload"]["session"]["reconnect_url"]
                elif art == "revocation":
                    raise TwitchFehler("Twitch hat den Chat-Zugriff beendet. Bitte neu verbinden.")
                elif art == "notification":
                    ereignis = Twitch.ereignis(daten)
                    if ereignis:
                        try:
                            self.bei_nachricht(ereignis)
                        except Exception as e:
                            self.status(f"Twitch-Chat: Fehler bei einer Nachricht ({e})")
            await ws.close()
        return self.twitch.ws_url
