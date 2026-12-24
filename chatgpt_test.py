"""Test fuer chatgpt_abo.py ohne Internet: nachgebaute OpenAI-Anmeldung und Responses API (wird vom Selbsttest genutzt)."""
import re
import base64
import json
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

import chatgpt_abo


def _jwt(inhalt):
    k = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{k({'alg': 'RS256'})}.{k(inhalt)}.signatur"


class _R:
    def __init__(self, status, daten=None, zeilen=None, text=""):
        self.status_code, self._d, self._z = status, daten, zeilen or []
        self.text = text or (json.dumps(daten) if daten is not None else "")
        self.headers = {}

    def json(self):
        return self._d

    def iter_lines(self):
        return iter(self._z)


def _sse(*ereignisse):
    return [f"data: {json.dumps(e)}".encode() for e in ereignisse] + [b"data: [DONE]"]


class FalschesOpenAI:
    def __init__(self, plan=True):
        self.plan = plan
        self.nonce = None
        self.refresh_nr = 0
        self.anfragen = []
        self.antworten = []          # Liste von SSE-Zeilenlisten, der Reihe nach
        self.reasoning_abgelehnt = False

    # Browser: Anmeldung "durchklicken" und an den lokalen Rueckruf zurueckleiten
    def browser(self, url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        assert q["response_type"] == "code" and q["code_challenge_method"] == "S256" and "chatgpt.tokens.use.direct" in q["scope"]
        assert q["resource"] == "https://api.openai.com/v1" and re.fullmatch(r"urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", q["ext_agent_host_id"])
        assert q["redirect_uri"].startswith("http://127.0.0.1:") and q["redirect_uri"].endswith("/auth/callback")
        if q["client_id"] == "dynamic_agent_client":
            assert q["agent_name_hint"] == "Jarvis" and q["redirect_uri"] == "http://127.0.0.1:1455/auth/callback"
        self.nonce = q["nonce"]
        rueck = {"code": "c123", "state": q["state"], "scope": q["scope"]}
        if q["client_id"] == "dynamic_agent_client":
            rueck["client_id"] = "oaiapp_test"
        ziel = q["redirect_uri"] + "?" + urllib.parse.urlencode(rueck)
        ohne_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # direkt an 127.0.0.1
        threading.Thread(target=lambda: ohne_proxy.open(ziel, timeout=5).read(), daemon=True).start()

    # requests.Session-Schnittstelle
    def post(self, url, data=None, json=None, stream=False, timeout=None, headers=None):
        if url == chatgpt_abo.TOKEN_URL:
            if data["grant_type"] == "authorization_code":
                assert data["client_id"] == "oaiapp_test" and data["code_verifier"] and data["resource"] == chatgpt_abo.RESSOURCE
                scope = "openid profile email offline_access resource.invoke" + (" chatgpt.tokens.use.direct" if self.plan else "")
                return _R(200, {"access_token": "a1", "refresh_token": "r1", "expires_in": 3600, "token_type": "Bearer",
                                "scope": scope, "id_token": _jwt({"iss": "https://auth.openai.com", "aud": "oaiapp_test",
                                                                  "exp": time.time() + 600, "nonce": self.nonce,
                                                                  "sub": "user-1", "email": "tobias@example.com"})})
            assert data["grant_type"] == "refresh_token" and data["client_id"] == "oaiapp_test" and "scope" not in data
            self.refresh_nr += 1
            return _R(200, {"access_token": f"a{self.refresh_nr + 1}", "refresh_token": f"r{self.refresh_nr + 1}", "expires_in": 3600})
        if url == chatgpt_abo.RESPONSES_URL:
            assert json["stream"] is True and json["store"] is False and isinstance(json["input"], list)
            assert not any(e.get("role") == "system" for e in json["input"] if isinstance(e, dict))
            if self.reasoning_abgelehnt and "reasoning" in json:
                return _R(400, {"error": {"message": "Unsupported parameter: reasoning.effort"}})
            self.anfragen.append(json)
            return _R(200, zeilen=self.antworten.pop(0))
        raise AssertionError(url)

    def get(self, url, headers=None, timeout=None):
        if url == chatgpt_abo.MODELLE_URL:
            return _R(200, {"models": [{"slug": "gpt-6.2-sol", "display_name": "GPT-6.2", "visibility": "list"},
                                       {"slug": "gpt-6.2-sol-mini", "display_name": "GPT-6.2 mini", "visibility": "list"},
                                       {"slug": "intern", "visibility": "hide"}]})
        raise AssertionError(url)


def pruefen():
    with tempfile.TemporaryDirectory() as ordner:
        server = FalschesOpenAI()
        c = chatgpt_abo.ChatGPTAbo(Path(ordner) / "chatgpt.json", sitzung=server)
        c.anmelden(server.browser, zeitlimit=10)
        assert c.verbunden and c.email == "tobias@example.com" and c.daten["client_id"] == "oaiapp_test"
        assert c.standardmodell() == "gpt-6.2-sol-mini"

        # 1) Werkzeug-Aufruf (z. B. Licht) und danach die Antwort mit Ergebnis
        server.antworten.append(_sse(
            {"type": "response.output_item.done", "item": {"type": "function_call", "call_id": "call_1", "name": "ha_aktion",
                                                           "arguments": "{\"domain\": \"light\", \"service\": \"turn_on\"}"}},
            {"type": "response.completed", "response": {"output": []}}))
        tools = [{"type": "function", "function": {"name": "ha_aktion", "description": "x",
                                                   "parameters": {"type": "object", "properties": {"domain": {"type": "string"}}}}}]
        verlauf = [{"role": "system", "content": "Du bist Jarvis."},
                   {"role": "user", "content": [{"type": "text", "text": "Licht an"},
                                                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AAA"}}]}]
        a = c.anfrage("gpt-6.2-sol-mini", verlauf, tools)
        assert a["tool_calls"][0]["id"] == "call_1" and a["tool_calls"][0]["function"]["name"] == "ha_aktion"
        gesendet = server.anfragen[-1]
        assert gesendet["instructions"] == "Du bist Jarvis." and gesendet["tools"][0]["name"] == "ha_aktion"
        assert gesendet["input"][0]["content"][1] == {"type": "input_image", "image_url": "data:image/jpeg;base64,AAA"}
        assert gesendet["reasoning"] == {"effort": "low"}
        verlauf += [a, {"role": "tool", "tool_call_id": "call_1", "content": "Licht ist an"}]
        server.antworten.append(_sse({"type": "response.output_text.delta", "delta": "Sehr wohl, "},
                                     {"type": "response.output_text.delta", "delta": "das Licht ist an."},
                                     {"type": "response.completed", "response": {}}))
        a = c.anfrage("gpt-6.2-sol-mini", verlauf, tools)
        assert a == {"role": "assistant", "content": "Sehr wohl, das Licht ist an."}
        eingabe = server.anfragen[-1]["input"]
        assert eingabe[1] == {"type": "function_call", "call_id": "call_1", "name": "ha_aktion",
                              "arguments": "{\"domain\": \"light\", \"service\": \"turn_on\"}"}
        assert eingabe[2] == {"type": "function_call_output", "call_id": "call_1", "output": "Licht ist an"}

        # 2) Kontingent aufgebraucht -> verstaendliche Meldung
        server.antworten.append(_sse({"type": "response.output_text.delta", "delta": "Halb"},
                                     {"type": "response.failed", "response": {"error": {"code": "subscription_sharing_usage_limit_exceeded"}}}))
        try:
            c.anfrage("gpt-6.2-sol-mini", [{"role": "user", "content": "Hallo"}])
            raise AssertionError("Fehler erwartet")
        except chatgpt_abo.ChatGPTFehler as e:
            assert "Kontingent" in str(e)
        # 3) abgebrochener Stream (ohne response.completed) gilt als Fehler
        server.antworten.append(_sse({"type": "response.output_text.delta", "delta": "Halb"}))
        try:
            c.anfrage("gpt-6.2-sol-mini", [{"role": "user", "content": "Hallo"}])
            raise AssertionError("Fehler erwartet")
        except chatgpt_abo.ChatGPTFehler as e:
            assert "abgebrochen" in str(e)
        # 4) Modell ohne einstellbares Nachdenken -> ohne reasoning nochmal
        server.reasoning_abgelehnt = True
        server.antworten.append(_sse({"type": "response.output_text.delta", "delta": "ok"}, {"type": "response.completed"}))
        assert c.anfrage("gpt-6.2-sol", [{"role": "user", "content": "Hi"}])["content"] == "ok"
        # 5) Zugang abgelaufen -> wird mit rotierendem Refresh-Token erneuert
        c.daten["ablauf"] = 0
        server.antworten.append(_sse({"type": "response.completed", "response": {"output": [
            {"type": "message", "content": [{"type": "output_text", "text": "erneuert"}]}]}}))
        assert c.anfrage("gpt-6.2-sol", [{"role": "user", "content": "Hi"}])["content"] == "erneuert"
        assert c.daten["refresh_token"] == "r2" and c.daten["access_token"] == "a2"
        # 6) Erneute Anmeldung nutzt die gespeicherte Client-ID (keine Neuregistrierung)
        c.anmelden(server.browser, zeitlimit=10)
        assert c.daten["client_id"] == "oaiapp_test" and c.verbunden

    # 7) Konto ohne Plus/Pro: Anmeldung klappt, aber Plan-Nutzung nicht -> klare Meldung
    with tempfile.TemporaryDirectory() as ordner:
        server = FalschesOpenAI(plan=False)
        c = chatgpt_abo.ChatGPTAbo(Path(ordner) / "chatgpt.json", sitzung=server)
        try:
            c.anmelden(server.browser, zeitlimit=10)
            raise AssertionError("Fehler erwartet")
        except chatgpt_abo.ChatGPTFehler as e:
            assert "Plus oder Pro" in str(e) and not c.verbunden
    return True


if __name__ == "__main__":
    pruefen()
    print("ChatGPT-Test BESTANDEN")
