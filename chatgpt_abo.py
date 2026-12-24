"""KI-Anbieter "ChatGPT ueber dein Plus/Pro-Abo" - offiziell ueber "Sign in with ChatGPT" (SIWC) von OpenAI.

OpenAI erlaubt Open-Source- und lokal laufenden Programmen, das ChatGPT-Abo ihrer Nutzer fuer KI-Anfragen zu
verwenden - ohne API-Schluessel und ohne Kosten fuer den Entwickler. Voraussetzungen und Regeln (Stand Dez. 2026):
- Plan-Nutzung nur mit ChatGPT Plus oder Pro (Free/Go koennen sich anmelden, aber nicht den Plan nutzen).
- Zugangsdaten nur ueber den offiziellen Anmeldeweg, nur lokal gespeichert, nie Passwoerter oder Cookies.
- Hintergrund-Nutzung (z. B. Lernen) nur mit ausdruecklicher Zustimmung des Nutzers.
- Keine allgemeine API fuer andere Programme, kein Teilen/Weitergeben des Kontingents.
Doku: https://developers.openai.com/siwc/token-sharing-open-source

Anfragen gehen an die Responses API (stream=true, store=false). Jarvis' Nachrichten im Chat-Format und seine
Werkzeuge werden dafuer umgewandelt; Antworten kommen im gleichen Format zurueck wie bei den anderen Anbietern.
"""

import base64
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import requests

APP_NAME = "Jarvis"
AUTORISIEREN = "https://auth.openai.com/api/accounts/authorize"
TOKEN_URL = "https://auth.openai.com/api/accounts/oauth/token"
AUSSTELLER = "https://auth.openai.com"
RESSOURCE = "https://api.openai.com/v1"
RESPONSES_URL = "https://api.openai.com/v1/responses"
MODELLE_URL = "https://api.openai.com/v1/models"
ERSTER_PORT = 1455
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
PLAN_SCOPE = "chatgpt.tokens.use.direct"


class ChatGPTFehler(Exception):
    """Fehler mit einer Meldung, die man dem Nutzer direkt sagen kann."""


def _jwt_inhalt(token):
    teil = token.split(".")[1]
    teil += "=" * (-len(teil) % 4)
    return json.loads(base64.urlsafe_b64decode(teil))


class ChatGPTAbo:
    def __init__(self, pfad, sitzung=None):
        self.pfad = Path(pfad)
        self.http = sitzung or requests.Session()
        self._lock = threading.Lock()
        self.daten = self._laden()

    # ------------------------------------------------------------ Speicher
    def _laden(self):
        try:
            return json.loads(self.pfad.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _speichern(self):
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.pfad.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.daten), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.pfad)

    @property
    def host_id(self):
        # OpenAI erwartet eine stabile UUID im Format urn:uuid:... (eine pro Installation).
        # Aeltere Jarvis-Versionen speicherten "jarvis-..." - das lehnt OpenAI ab, also einmalig ersetzen.
        if not str(self.daten.get("ext_agent_host_id", "")).startswith("urn:uuid:"):
            self.daten["ext_agent_host_id"] = "urn:uuid:" + str(uuid.uuid4())
            self._speichern()
        return self.daten["ext_agent_host_id"]

    @property
    def verbunden(self):
        return bool(self.daten.get("refresh_token") and PLAN_SCOPE in self.daten.get("scopes", []))

    @property
    def email(self):
        return self.daten.get("email", "")

    # ------------------------------------------------------------ Anmeldung
    def anmelden(self, browser_oeffnen, zeitlimit=240):
        """Oeffnet die ChatGPT-Anmeldung im Browser und wartet auf die Rueckmeldung (127.0.0.1)."""
        client_id = self.daten.get("client_id")
        erstmalig = not client_id
        verifier = secrets.token_urlsafe(64)[:96]
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        ergebnis = {}

        class Antwort(BaseHTTPRequestHandler):
            def do_GET(self):
                teile = urllib.parse.urlparse(self.path)
                if teile.path != "/auth/callback":
                    self.send_response(404)
                    self.end_headers()
                    return
                werte = {k: v[0] for k, v in urllib.parse.parse_qs(teile.query).items()}
                ergebnis.update(werte)
                ok = werte.get("code") and werte.get("state") == state
                text = (f"{APP_NAME} ist jetzt mit deinem ChatGPT-Konto verbunden. Du kannst dieses Fenster schliessen."
                        if ok else f"Die Verbindung hat nicht geklappt. Bitte in {APP_NAME} erneut versuchen.")
                inhalt = (f"<html><meta charset='utf-8'><body style='font-family:sans-serif;background:#0b1620;"
                          f"color:#9fe6ff;padding:40px'><h2>{text}</h2></body></html>").encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(inhalt)

            def log_message(self, *args):
                pass

        # Erstregistrierung verlangt Port 1455; spaeter darf es ein anderer sein.
        server = None
        for port in ([ERSTER_PORT] if erstmalig else [ERSTER_PORT, 0]):
            try:
                server = HTTPServer(("127.0.0.1", port), Antwort)
                break
            except OSError:
                continue
        if server is None:
            raise ChatGPTFehler(f"Port {ERSTER_PORT} ist belegt (laeuft gerade Codex oder ein anderes Programm mit "
                                "ChatGPT-Anmeldung?). Bitte schliessen und erneut versuchen.")
        redirect = f"http://127.0.0.1:{server.server_address[1]}/auth/callback"
        parameter = {
            "client_id": client_id or "dynamic_agent_client", "ext_agent_host_id": self.host_id,
            "response_type": "code", "redirect_uri": redirect, "scope": SCOPES, "resource": RESSOURCE,
            "state": state, "nonce": nonce, "code_challenge_method": "S256", "code_challenge": challenge,
        }
        if erstmalig:
            parameter["agent_name_hint"] = APP_NAME
        elif self.daten.get("id_token"):
            parameter["id_token_hint"] = self.daten["id_token"]
            if self.email:
                parameter["login_hint"] = self.email
        server.timeout = 1
        browser_oeffnen(AUTORISIEREN + "?" + urllib.parse.urlencode(parameter))
        ende = time.time() + zeitlimit
        try:
            while time.time() < ende and "state" not in ergebnis and "error" not in ergebnis:
                server.handle_request()
        finally:
            server.server_close()
        self._rueckmeldung_verarbeiten(ergebnis, state, nonce, verifier, redirect, client_id)

    def _rueckmeldung_verarbeiten(self, ergebnis, state, nonce, verifier, redirect, client_id_alt):
        if not ergebnis:
            raise ChatGPTFehler("Keine Rueckmeldung von ChatGPT erhalten (Zeit abgelaufen).")
        if ergebnis.get("state") != state:
            raise ChatGPTFehler("Die Rueckmeldung war ungueltig (state). Bitte erneut verbinden.")
        if ergebnis.get("error"):
            if ergebnis["error"] == "access_denied":
                raise ChatGPTFehler("Die Anmeldung wurde abgelehnt oder abgebrochen.")
            raise ChatGPTFehler(f"ChatGPT-Anmeldung fehlgeschlagen ({ergebnis['error']}).")
        neue_id = ergebnis.get("client_id")
        if client_id_alt:
            if neue_id and neue_id != client_id_alt:
                raise ChatGPTFehler("Unerwartete Client-ID bei der erneuten Anmeldung - abgebrochen.")
            client_id = client_id_alt
        else:
            if not neue_id or neue_id == "dynamic_agent_client":
                raise ChatGPTFehler("Die Registrierung bei ChatGPT ist nicht abgeschlossen (keine Client-ID).")
            client_id = neue_id
        r = self.http.post(TOKEN_URL, data={
            "grant_type": "authorization_code", "client_id": client_id, "code": ergebnis.get("code", ""),
            "code_verifier": verifier, "redirect_uri": redirect, "resource": RESSOURCE}, timeout=30)
        if r.status_code != 200:
            raise ChatGPTFehler(f"ChatGPT hat die Anmeldung nicht bestaetigt ({r.status_code}). Bitte erneut verbinden.")
        token = r.json()
        # Der ID-Token kommt direkt und per TLS vom Token-Endpunkt; wir pruefen Aussteller, Empfaenger, Ablauf und nonce.
        inhalt = _jwt_inhalt(token["id_token"])
        if inhalt.get("iss") != AUSSTELLER:
            raise ChatGPTFehler("Ungueltige Anmeldung (Aussteller).")
        empfaenger = inhalt.get("aud")
        if client_id not in (empfaenger if isinstance(empfaenger, list) else [empfaenger]):
            raise ChatGPTFehler("Ungueltige Anmeldung (Empfaenger).")
        if inhalt.get("nonce") != nonce or float(inhalt.get("exp", 0)) < time.time():
            raise ChatGPTFehler("Ungueltige Anmeldung (abgelaufen oder nonce falsch).")
        if self.daten.get("subject") and client_id_alt and inhalt.get("sub") != self.daten["subject"]:
            raise ChatGPTFehler("Das ist ein anderes ChatGPT-Konto als vorher. Bitte erst 'Trennen', dann neu verbinden.")
        scopes = (token.get("scope") or "").split()
        self.daten.update({
            "client_id": client_id, "issuer": AUSSTELLER, "subject": inhalt.get("sub"), "email": inhalt.get("email", ""),
            "id_token": token["id_token"], "access_token": token.get("access_token"),
            "refresh_token": token.get("refresh_token"), "token_type": token.get("token_type", "Bearer"),
            "ablauf": time.time() + int(token.get("expires_in", 3600)) - 120, "scopes": scopes, "saved_at": time.time(),
        })
        self._speichern()
        if PLAN_SCOPE not in scopes:
            raise ChatGPTFehler("Angemeldet, aber ChatGPT hat die Nutzung deines Plans nicht freigegeben. Das geht nur mit "
                                "ChatGPT Plus oder Pro - und du musst bei der Anmeldung zustimmen.")

    def _zugang(self):
        with self._lock:
            if not self.verbunden:
                raise ChatGPTFehler("ChatGPT ist nicht verbunden. Einstellungen > 'Mit ChatGPT verbinden'.")
            if self.daten.get("access_token") and time.time() < self.daten.get("ablauf", 0):
                return self.daten["access_token"]
            r = self.http.post(TOKEN_URL, data={
                "grant_type": "refresh_token", "client_id": self.daten["client_id"],
                "refresh_token": self.daten["refresh_token"], "resource": RESSOURCE}, timeout=30)
            if r.status_code != 200:
                if r.status_code in (400, 401):
                    self.daten.pop("refresh_token", None)
                    self.daten.pop("access_token", None)
                    self._speichern()
                    raise ChatGPTFehler("Die ChatGPT-Verbindung ist abgelaufen. Bitte in den Einstellungen neu verbinden.")
                raise ChatGPTFehler(f"ChatGPT ist gerade nicht erreichbar ({r.status_code}).")
            token = r.json()
            self.daten["access_token"] = token["access_token"]
            self.daten["ablauf"] = time.time() + int(token.get("expires_in", 3600)) - 120
            if token.get("refresh_token"):
                self.daten["refresh_token"] = token["refresh_token"]       # rotiert: immer den neuesten speichern
            if token.get("scope"):
                self.daten["scopes"] = token["scope"].split()
            self._speichern()
            return self.daten["access_token"]

    def trennen(self):
        """Abmelden: Zugang bei OpenAI widerrufen (wenn moeglich) und lokal loeschen. Die Registrierung bleibt."""
        hinweis = ""
        if self.daten.get("refresh_token") and self.daten.get("client_id"):
            try:
                konfig = self.http.get(AUSSTELLER + "/.well-known/openid-configuration", timeout=15).json()
                r = self.http.post(konfig["revocation_endpoint"], data={
                    "token": self.daten["refresh_token"], "token_type_hint": "refresh_token",
                    "client_id": self.daten["client_id"]}, timeout=15)
                if r.status_code != 200:
                    raise RuntimeError(r.status_code)
            except Exception:
                hinweis = (" Der Widerruf bei OpenAI konnte nicht bestaetigt werden - du kannst die App zusaetzlich in den "
                           "ChatGPT-Einstellungen trennen.")
        for k in ("access_token", "refresh_token", "id_token", "scopes", "ablauf", "email", "subject"):
            self.daten.pop(k, None)
        self._speichern()
        return "Getrennt." + hinweis

    # ------------------------------------------------------------ Modelle
    def modelle(self):
        r = self.http.get(MODELLE_URL, headers={"Authorization": f"Bearer {self._zugang()}"}, timeout=20)
        if r.status_code != 200:
            raise ChatGPTFehler(f"Modellliste nicht abrufbar ({r.status_code}).")
        daten = r.json()
        eintraege = daten.get("models") or daten.get("data") or []
        return [{"slug": m.get("slug") or m.get("id"), "name": m.get("display_name") or m.get("slug") or m.get("id")}
                for m in eintraege if m.get("visibility", "list") == "list" and (m.get("slug") or m.get("id"))]

    def standardmodell(self):
        """Ein schnelles Modell bevorzugen (mini/fast/instant), sonst das erste der Liste."""
        liste = self.modelle()
        if not liste:
            raise ChatGPTFehler("Fuer dein Konto sind keine Modelle freigegeben.")
        for stichwort in ("mini", "instant", "fast", "flash", "lite"):
            for m in liste:
                if stichwort in m["slug"].lower():
                    return m["slug"]
        return liste[0]["slug"]

    # ------------------------------------------------------------ Anfragen
    @staticmethod
    def umwandeln(nachrichten, werkzeuge):
        """Chat-Format (wie bei den anderen Anbietern) -> Responses-API (instructions, input, tools)."""
        anweisungen, eingabe = [], []
        for n in nachrichten:
            rolle, inhalt = n.get("role"), n.get("content")
            if rolle == "system":
                anweisungen.append(inhalt if isinstance(inhalt, str) else json.dumps(inhalt))
                continue
            if rolle == "tool":
                eingabe.append({"type": "function_call_output", "call_id": n.get("tool_call_id"),
                                "output": inhalt if isinstance(inhalt, str) else json.dumps(inhalt, ensure_ascii=False)})
                continue
            if rolle == "assistant":
                if inhalt:
                    eingabe.append({"type": "message", "role": "assistant",
                                    "content": [{"type": "output_text", "text": inhalt if isinstance(inhalt, str) else str(inhalt)}]})
                for tc in n.get("tool_calls") or []:
                    eingabe.append({"type": "function_call", "call_id": tc["id"], "name": tc["function"]["name"],
                                    "arguments": tc["function"].get("arguments") or "{}"})
                continue
            teile = []
            if isinstance(inhalt, list):
                for t in inhalt:
                    if t.get("type") == "text":
                        teile.append({"type": "input_text", "text": t.get("text", "")})
                    elif t.get("type") == "image_url":
                        teile.append({"type": "input_image", "image_url": t["image_url"]["url"]})
            else:
                teile.append({"type": "input_text", "text": inhalt or ""})
            eingabe.append({"type": "message", "role": "user", "content": teile})
        tools = [{"type": "function", "name": t["function"]["name"], "description": t["function"].get("description", ""),
                  "parameters": t["function"].get("parameters", {"type": "object", "properties": {}})}
                 for t in (werkzeuge or [])]
        return "\n\n".join(anweisungen), eingabe, tools

    @staticmethod
    def stream_auswerten(zeilen):
        """Liest den SSE-Stream. Gibt eine Antwort im Chat-Format zurueck: {role, content, tool_calls?}."""
        text, aufrufe, fertig, fehler = [], {}, False, None
        for zeile in zeilen:
            if isinstance(zeile, bytes):
                zeile = zeile.decode("utf-8", "replace")
            if not zeile or not zeile.startswith("data:"):
                continue
            nutz = zeile[5:].strip()
            if nutz == "[DONE]":
                break
            try:
                e = json.loads(nutz)
            except json.JSONDecodeError:
                continue
            typ = e.get("type", "")
            if typ == "response.output_text.delta":
                text.append(e.get("delta", ""))
            elif typ == "response.output_item.done" and (e.get("item") or {}).get("type") == "function_call":
                item = e["item"]
                aufrufe[item.get("call_id") or item.get("id")] = (item.get("name"), item.get("arguments") or "{}")
            elif typ == "response.completed":
                fertig = True
                # Sicherheitsnetz: Funktionsaufrufe auch aus der Endfassung lesen
                for item in (e.get("response") or {}).get("output") or []:
                    if item.get("type") == "function_call":
                        aufrufe.setdefault(item.get("call_id") or item.get("id"), (item.get("name"), item.get("arguments") or "{}"))
                    if item.get("type") == "message" and not text:
                        for c in item.get("content") or []:
                            if c.get("type") == "output_text":
                                text.append(c.get("text", ""))
            elif typ in ("response.failed", "response.incomplete", "error"):
                fehlerinfo = (e.get("response") or {}).get("error") or e.get("error") or {}
                fehler = (fehlerinfo.get("code") if isinstance(fehlerinfo, dict) else str(fehlerinfo)) or typ
                if typ == "response.incomplete":
                    fehler = ((e.get("response") or {}).get("incomplete_details") or {}).get("reason") or "incomplete"
        if fehler and not fertig:
            raise ChatGPTFehler(fehler_text(fehler))
        if not fertig:
            raise ChatGPTFehler("Die Antwort von ChatGPT ist abgebrochen. Bitte nochmal versuchen.")
        antwort = {"role": "assistant", "content": "".join(text) or None}
        if aufrufe:
            antwort["tool_calls"] = [{"id": cid, "type": "function", "function": {"name": name, "arguments": args}}
                                     for cid, (name, args) in aufrufe.items()]
        return antwort

    def anfrage(self, modell, nachrichten, werkzeuge=None, aufwand="low"):
        anweisungen, eingabe, tools = self.umwandeln(nachrichten, werkzeuge)
        nutzlast = {"model": modell, "input": eingabe, "stream": True, "store": False}
        if anweisungen:
            nutzlast["instructions"] = anweisungen
        if tools:
            nutzlast["tools"] = tools
        if aufwand:
            nutzlast["reasoning"] = {"effort": aufwand}
        for versuch in range(3):
            r = self.http.post(RESPONSES_URL, json=nutzlast, stream=True, timeout=(10, 90),
                               headers={"Authorization": f"Bearer {self._zugang()}", "Content-Type": "application/json",
                                        "Accept": "text/event-stream"})
            if r.status_code == 401 and versuch == 0:
                self.daten["ablauf"] = 0
                continue
            if r.status_code == 400 and "reasoning" in nutzlast and "reasoning" in (r.text or "").lower():
                nutzlast.pop("reasoning")        # Modell ohne einstellbares Nachdenken
                continue
            if r.status_code != 200:
                raise ChatGPTFehler(fehler_text(_fehlercode(r)) + f" (HTTP {r.status_code})")
            return self.stream_auswerten(r.iter_lines())
        raise ChatGPTFehler("ChatGPT hat die Anfrage mehrfach abgelehnt.")


def _fehlercode(r):
    try:
        f = r.json().get("error") or {}
        return (f.get("code") or f.get("type") or f.get("message") or "").strip() if isinstance(f, dict) else str(f)
    except Exception:
        return (getattr(r, "text", "") or "")[:200]


def fehler_text(code):
    code = str(code or "")
    if "usage_limit_exceeded" in code:
        return ("Dein ChatGPT-Kontingent ist fuer den Moment aufgebraucht. Wann es wieder geht, steht in ChatGPT unter "
                "Einstellungen, Nutzung. Bis dahin kannst du in den Einstellungen voruebergehend Gemini waehlen.")
    if "usage_unavailable" in code:
        return "Dein ChatGPT-Plan kann gerade nicht fuer Jarvis genutzt werden (nur Plus und Pro, ggf. Konto pruefen)."
    if "max_output_tokens" in code or "content_filter" in code:
        return f"ChatGPT hat die Antwort nicht vollstaendig geliefert ({code})."
    return f"ChatGPT-Fehler: {code or 'unbekannt'}"
