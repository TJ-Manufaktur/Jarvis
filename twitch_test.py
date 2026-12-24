"""Test der Twitch-Anbindung ohne Internet: nachgebaute Twitch-Anmeldung, Helix-API und EventSub-WebSocket."""
import asyncio
import json
import tempfile
import threading
import time
from pathlib import Path

import twitch


class _Antwort:
    def __init__(self, status, daten=None):
        self.status_code = status
        self.content = json.dumps(daten).encode() if daten is not None else b""

    def json(self):
        return json.loads(self.content)


class FalschesTwitch:
    def __init__(self):
        self.protokoll = []
        self.abfragen = 0
        self.refresh_gueltig = True
        self.zugang = "z1"
        self.gesendet = []
        self.abos = []

    def post(self, url, data=None, timeout=None):
        self.protokoll.append(("POST", url, dict(data or {})))
        if url.endswith("/device"):
            assert data["scopes"] == twitch.SCOPES and data["client_id"] == "cid"
            return _Antwort(200, {"device_code": "dc", "user_code": "ABCD-EFGH", "interval": 1, "expires_in": 60,
                                  "verification_uri": "https://www.twitch.tv/activate?public=true&device-code=ABCDEFGH"})
        if url.endswith("/revoke"):
            return _Antwort(200)
        if data.get("grant_type", "").endswith("device_code"):
            self.abfragen += 1
            if self.abfragen < 3:
                return _Antwort(400, {"status": 400, "message": "authorization_pending"})
            return _Antwort(200, {"access_token": "z1", "refresh_token": "r1", "expires_in": 14400, "scope": ["user:read:chat"]})
        if data.get("grant_type") == "refresh_token":
            assert "client_secret" not in data                    # oeffentliche App: kein Geheimnis
            if not self.refresh_gueltig:
                return _Antwort(400, {"status": 400, "message": "Invalid refresh token"})
            self.zugang = "z2"
            return _Antwort(200, {"access_token": "z2", "refresh_token": "r2", "expires_in": 14400})
        return _Antwort(404, {})

    def get(self, url, headers=None, timeout=None):
        assert headers["Client-Id"] == "cid"
        return _Antwort(200, {"data": [{"id": "42", "login": "tj_streamt", "display_name": "TJ_Streamt"}]})

    def request(self, methode, url, headers=None, json=None, timeout=None):
        self.protokoll.append((methode, url, json))
        if headers["Authorization"] != f"Bearer {self.zugang}":
            return _Antwort(401, {"message": "Invalid OAuth token"})
        if url.endswith("/chat/messages"):
            assert json["broadcaster_id"] == json["sender_id"] == "42" and len(json["message"]) <= 500
            if "verboten" in json["message"]:
                return _Antwort(200, {"data": [{"is_sent": False, "drop_reason": {"code": "automod", "message": "AutoMod"}}]})
            self.gesendet.append(json)
            return _Antwort(200, {"data": [{"message_id": "m1", "is_sent": True, "drop_reason": None}]})
        if url.endswith("/eventsub/subscriptions"):
            assert json["type"] == "channel.chat.message" and json["condition"] == {"broadcaster_user_id": "42",
                                                                                  "user_id": "42"}
            self.abos.append(json["transport"]["session_id"])
            return _Antwort(202, {"data": [{"status": "enabled"}]})
        return _Antwort(404, {})


def _nachricht(text, rollen=(), name="Zuschauer1", uid="7"):
    return {"metadata": {"message_type": "notification", "subscription_type": "channel.chat.message"},
            "payload": {"event": {"chatter_user_id": uid, "chatter_user_login": name.lower(), "chatter_user_name": name,
                                  "message_id": "id-" + text[:5], "message": {"text": text},
                                  "badges": [{"set_id": r, "id": "1", "info": ""} for r in rollen]}}}


def _ws_server():
    """Kleiner EventSub-WebSocket: Willkommen, eine Chat-Nachricht, dann Umzug auf eine neue Adresse."""
    from aiohttp import web

    zustand = {"verbindungen": 0}

    async def ws(request):
        antwort = web.WebSocketResponse()
        await antwort.prepare(request)
        zustand["verbindungen"] += 1
        neu = request.query.get("neu")
        await antwort.send_json({"metadata": {"message_type": "session_welcome"},
                                 "payload": {"session": {"id": "s2" if neu else "s1"}}})
        await asyncio.sleep(0.2)
        if neu:
            await antwort.send_json(_nachricht("!jarvis nach dem Umzug"))
        else:
            await antwort.send_json({"metadata": {"message_type": "session_keepalive"}, "payload": {}})
            await antwort.send_json(_nachricht("!jarvis wie geht es dir", ["subscriber"]))
            await antwort.send_json({"metadata": {"message_type": "session_reconnect"},
                                     "payload": {"session": {"reconnect_url": f"{zustand['url']}?neu=1"}}})
        await asyncio.sleep(5)
        await antwort.close()
        return antwort

    schleife = asyncio.new_event_loop()
    bereit = threading.Event()

    async def starten():
        app = web.Application()
        app.router.add_get("/ws", ws)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        zustand["url"] = f"ws://127.0.0.1:{port}/ws"
        bereit.set()

    threading.Thread(target=lambda: (schleife.run_until_complete(starten()), schleife.run_forever()), daemon=True).start()
    bereit.wait(10)
    return zustand


def pruefen():
    # Befehle, Rechte, Chat-Text
    assert twitch.befehl_text("!Jarvis wie spaet ist es?", "!jarvis") == "wie spaet ist es?"
    assert twitch.befehl_text("!jarvis, hallo", "!jarvis") == "hallo"
    assert twitch.befehl_text("!jarvisfan ist toll", "!jarvis") is None
    assert twitch.befehl_text("hallo !jarvis", "!jarvis") is None
    assert twitch.darf({"broadcaster"}, "ich") and not twitch.darf({"moderator"}, "ich")
    assert twitch.darf({"subscriber"}, "abonnenten") and twitch.darf({"vip"}, "abonnenten")
    assert not twitch.darf(set(), "abonnenten") and not twitch.darf({"subscriber"}, "mods")
    assert twitch.darf(set(), "alle")
    t = twitch.chat_tauglich("**Hallo** schau auf https://boese.example/x\n und " + "sehr " * 200)
    assert "http" not in t and "*" not in t and "\n" not in t and len(t) <= 484

    srv = FalschesTwitch()
    with tempfile.TemporaryDirectory() as ordner:
        pfad = Path(ordner) / twitch.TOKEN_DATEI
        t = twitch.Twitch("cid", pfad, sitzung=srv)
        assert not t.verbunden
        daten = t.anmeldung_starten()
        assert daten["user_code"] == "ABCD-EFGH"
        assert t.anmeldung_abwarten(daten, warten=lambda s: None) == "TJ_Streamt"
        assert t.verbunden and t.kanal == "tj_streamt" and srv.abfragen == 3

        # Schreiben, abgelaufener Zugang wird erneuert
        srv.zugang = "neu-noetig"
        token = json.loads(pfad.read_text())
        token["ablauf"] = 0
        pfad.write_text(json.dumps(token))
        assert t.senden("Hallo **Chat**", antwort_auf="m0")
        assert srv.gesendet[-1]["message"] == "[Jarvis] Hallo Chat" and srv.gesendet[-1]["reply_parent_message_id"] == "m0"
        try:
            t.senden("verboten")
            raise AssertionError("AutoMod-Ablehnung erwartet")
        except twitch.TwitchFehler as e:
            assert "AutoMod" in str(e)

        # Chat lesen ueber den WebSocket, inkl. Umzug (session_reconnect)
        zustand = _ws_server()
        t.ws_url = zustand["url"]
        empfangen = []
        lauscher = twitch.ChatLauscher(t, empfangen.append, status=lambda s: None)
        lauscher.starten()
        ende = time.time() + 15
        while time.time() < ende and len(empfangen) < 2:
            time.sleep(0.1)
        lauscher.stoppen()
        assert [e["text"] for e in empfangen] == ["!jarvis wie geht es dir", "!jarvis nach dem Umzug"], empfangen
        assert empfangen[0]["rollen"] == {"subscriber"} and empfangen[0]["name"] == "Zuschauer1"
        assert srv.abos == ["s1"], srv.abos                  # nach dem Umzug kein zweites Abo

        # Anmeldung widerrufen -> Token weg, klare Meldung
        srv.refresh_gueltig = False
        token = json.loads(pfad.read_text())
        token["ablauf"] = 0
        pfad.write_text(json.dumps(token))
        try:
            t.senden("x")
            raise AssertionError("Fehler erwartet")
        except twitch.TwitchFehler as e:
            assert "neu verbinden" in str(e)
        assert not pfad.exists()
    return True


if __name__ == "__main__":
    print("OK" if pruefen() else "FEHLER")
