"""Jarvis-Boxen: eigene Lautsprecher-Boxen (ESP32-S3) im Heimnetz, Jarvis ist ihr Hirn.

Protokoll (WebSocket ws://<PC>:8766/box, Beschreibung fuer die Firmware in BOXEN.md):
- Box -> Jarvis, erste Nachricht: {"typ": "koppeln", "id", "name", "raum", "code"} oder {"typ": "hallo", "id", "token"}
- Danach: {"typ": "aufnahme_start"}, Binaerdaten (PCM 16 kHz, mono, 16 bit), {"typ": "aufnahme_ende"},
  {"typ": "knopf", "aktion": "stopp"}, {"typ": "ping"}
- Jarvis -> Box: {"typ": "led", "zustand"}, {"typ": "ton_start", "rate", "kanaele", "art"}, Binaerdaten, {"typ": "ton_ende"},
  {"typ": "stopp"}, {"typ": "mikro", "an": true/false} (Gegensprechen), {"typ": "lautstaerke", "wert": 0..100}

Sicherheit: nur gekoppelte Boxen (6-stelliger Code, 10 Minuten gueltig, hoechstens 5 Versuche), Token nur als Hash
gespeichert. Anfragen von Boxen steuern nie den PC - das erzwingt assistent.py ueber eine eigene Werkzeugliste.
"""

import asyncio
import hashlib
import json
import re
import secrets
import threading
import time
from pathlib import Path

PORT = 8766
EINGANG_RATE = 16000          # Mikrofon der Box
AUSGABE_RATE = 22050          # Lautsprecher der Box (Sprache und Musik, mono)
DATEI = "boxen.json"
ZUSTAENDE = ("bereit", "hoert", "denkt", "spricht", "musik", "gegensprechen", "durchsage", "fehler", "stumm")


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _norm(text):
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", t)).strip()


# ================================================================ Audio umrechnen

def zu_box_format(pcm, rate, kanaele):
    """16-bit-PCM beliebiger Rate/Kanaele -> 22,05 kHz mono (lineare Interpolation, reicht fuer 3-Watt-Boxen)."""
    import numpy as np

    x = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    if kanaele > 1:
        x = x[: len(x) // kanaele * kanaele].reshape(-1, kanaele).mean(axis=1)
    if rate != AUSGABE_RATE and len(x):
        n = int(len(x) * AUSGABE_RATE / rate)
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
    return np.clip(x, -32768, 32767).astype("<i2").tobytes()


def gong(rate=AUSGABE_RATE):
    """Zwei kurze Toene vor Durchsage und Gegensprechen (man soll hoeren, dass gleich jemand spricht)."""
    import numpy as np

    teile = []
    for hz in (660, 880):
        t = np.arange(int(rate * 0.18)) / rate
        teile.append(np.sin(2 * np.pi * hz * t) * np.exp(-t * 9) * 9000)
    return np.concatenate(teile).astype("<i2").tobytes()


# ================================================================ Gespeicherte Boxen

class Verzeichnis:
    def __init__(self, ordner):
        self.pfad = Path(ordner) / DATEI
        self._lock = threading.RLock()
        try:
            self.daten = json.loads(self.pfad.read_text(encoding="utf-8"))
        except Exception:
            self.daten = {"boxen": {}}
        self.code = None
        self.code_bis = 0
        self.fehlversuche = 0

    def speichern(self):
        with self._lock:
            self.pfad.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.pfad.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.daten, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.pfad)

    def boxen(self):
        with self._lock:
            return {k: dict(v) for k, v in self.daten.get("boxen", {}).items()}

    def code_erzeugen(self, minuten=10):
        self.code = f"{secrets.randbelow(10 ** 6):06d}"
        self.code_bis = time.time() + minuten * 60
        self.fehlversuche = 0
        return self.code

    def koppeln(self, box_id, name, raum, code):
        """Gibt das neue Token zurueck oder wirft ValueError."""
        if not self.code or time.time() > self.code_bis:
            raise ValueError("Kein Kopplungscode aktiv. In Jarvis unter Einstellungen > Boxen 'Neue Box koppeln' druecken.")
        if not secrets.compare_digest(str(code or ""), self.code):
            self.fehlversuche += 1
            if self.fehlversuche >= 5:
                self.code = None
            raise ValueError("Falscher Code.")
        box_id = re.sub(r"[^\w-]", "", str(box_id or ""))[:40] or secrets.token_hex(4)
        token = secrets.token_urlsafe(24)
        with self._lock:
            self.daten.setdefault("boxen", {})[box_id] = {
                "name": (name or "Box").strip()[:40], "raum": (raum or name or "").strip()[:40],
                "token": _hash(token), "gegensprechen": True, "gekoppelt": time.strftime("%Y-%m-%d %H:%M")}
            self.speichern()
        self.code = None
        return box_id, token

    def pruefen(self, box_id, token):
        box = self.daten.get("boxen", {}).get(str(box_id))
        return bool(box and token and secrets.compare_digest(box.get("token", ""), _hash(token)))

    def entfernen(self, box_id):
        with self._lock:
            weg = self.daten.get("boxen", {}).pop(box_id, None)
            self.speichern()
        return weg is not None

    def aendern(self, box_id, **werte):
        with self._lock:
            box = self.daten.get("boxen", {}).get(box_id)
            if box:
                for k in ("name", "raum", "gegensprechen"):
                    if k in werte:
                        box[k] = werte[k]
                self.speichern()

    def finden(self, wort, nur=None):
        """'kueche', 'in der Kueche', 'Bad' -> Box-IDs, deren Raum oder Name passt."""
        w = _norm(re.sub(r"^(?:in |im |auf |an )?(?:der |dem |die |den |das )?", "", _norm(wort)))
        treffer = []
        for box_id, box in self.boxen().items():
            if nur is not None and box_id not in nur:
                continue
            for feld in (box.get("raum"), box.get("name")):
                n = _norm(feld)
                if n and (n == w or (len(w) > 3 and (n.startswith(w) or w.startswith(n)))):
                    treffer.append(box_id)
                    break
        return treffer


# ================================================================ Server

class BoxServer:
    """WebSocket-Server in einem eigenen Thread. Rueckrufe (in Hintergrund-Threads):
    bei_anfrage(box_id, pcm16k), bei_knopf(box_id, aktion), bei_status() bei jeder Aenderung."""

    def __init__(self, verzeichnis, bei_anfrage, bei_knopf=None, bei_status=None, port=PORT, host="0.0.0.0"):
        self.verzeichnis = verzeichnis
        self.bei_anfrage, self.bei_knopf, self.bei_status = bei_anfrage, bei_knopf, bei_status
        self.port, self.host = port, host
        self.verbunden = {}        # box_id -> websocket
        self.mitschnitt = {}       # box_id -> Funktion(pcm) fuer Gegensprechen (sonst None)
        self.loop = None
        self._runner = None
        self.laeuft = threading.Event()
        self.fehler = None

    # --- Starten / Beenden
    def starten(self):
        threading.Thread(target=self._thread, daemon=True).start()
        self.laeuft.wait(5)
        if self.fehler:
            raise self.fehler
        return self

    def _thread(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._starten())
        except Exception as e:
            self.fehler = e
            self.laeuft.set()
            return
        self.laeuft.set()
        self.loop.run_forever()

    async def _starten(self):
        from aiohttp import web

        app = web.Application()
        app.router.add_get("/box", self._ws)
        app.router.add_get("/", lambda r: web.Response(text="Jarvis-Boxen"))
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        await web.TCPSite(self._runner, self.host, self.port).start()

    def beenden(self):
        if not self.loop:
            return
        async def ende():
            for ws in list(self.verbunden.values()):
                await ws.close()
            if self._runner:
                await self._runner.cleanup()
        try:
            asyncio.run_coroutine_threadsafe(ende(), self.loop).result(5)
        except Exception:
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)

    # --- Verbindung einer Box
    async def _ws(self, anfrage):
        from aiohttp import WSMsgType, web

        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=1 << 20)
        await ws.prepare(anfrage)
        box_id = None
        try:
            erste = await ws.receive(timeout=10)
            if erste.type != WSMsgType.TEXT:
                await ws.close()
                return ws
            hallo = json.loads(erste.data)
            if hallo.get("typ") == "koppeln":
                try:
                    box_id, token = self.verzeichnis.koppeln(hallo.get("id"), hallo.get("name"), hallo.get("raum"),
                                                             hallo.get("code"))
                except ValueError as e:
                    await ws.send_json({"typ": "fehler", "grund": str(e)})
                    await ws.close()
                    return ws
                await ws.send_json({"typ": "gekoppelt", "id": box_id, "token": token})
            elif hallo.get("typ") == "hallo" and self.verzeichnis.pruefen(hallo.get("id"), hallo.get("token")):
                box_id = str(hallo["id"])
            else:
                await ws.send_json({"typ": "fehler", "grund": "Nicht gekoppelt. Bitte neu koppeln."})
                await ws.close()
                return ws
            alt = self.verbunden.get(box_id)
            if alt is not None:
                await alt.close()
            self.verbunden[box_id] = ws
            await ws.send_json({"typ": "willkommen", "eingang": {"rate": EINGANG_RATE, "kanaele": 1, "bits": 16},
                                "ausgabe": {"rate": AUSGABE_RATE, "kanaele": 1, "bits": 16}})
            await ws.send_json({"typ": "led", "zustand": "bereit"})
            self._status()
            puffer, nimmt_auf = bytearray(), False
            async for nachricht in ws:
                if nachricht.type == WSMsgType.BINARY:
                    weiter = self.mitschnitt.get(box_id)
                    if weiter:
                        weiter(bytes(nachricht.data))
                    elif nimmt_auf and len(puffer) < EINGANG_RATE * 2 * 20:      # hoechstens 20 Sekunden
                        puffer.extend(nachricht.data)
                    continue
                if nachricht.type != WSMsgType.TEXT:
                    continue
                try:
                    daten = json.loads(nachricht.data)
                except ValueError:
                    continue
                typ = daten.get("typ")
                if typ == "aufnahme_start":
                    puffer, nimmt_auf = bytearray(), True
                    await ws.send_json({"typ": "led", "zustand": "hoert"})
                elif typ == "aufnahme_ende" and nimmt_auf:
                    nimmt_auf = False
                    await ws.send_json({"typ": "led", "zustand": "denkt"})
                    aufnahme = bytes(puffer)
                    threading.Thread(target=self._sicher, args=(self.bei_anfrage, box_id, aufnahme), daemon=True).start()
                elif typ == "knopf" and self.bei_knopf:
                    threading.Thread(target=self._sicher, args=(self.bei_knopf, box_id, daten.get("aktion")),
                                     daemon=True).start()
                elif typ == "ping":
                    await ws.send_json({"typ": "pong"})
        except (asyncio.TimeoutError, ValueError, KeyError):
            pass
        finally:
            if box_id and self.verbunden.get(box_id) is ws:
                self.verbunden.pop(box_id, None)
                self.mitschnitt.pop(box_id, None)
                self._status()
        return ws

    def _sicher(self, funktion, *args):
        try:
            funktion(*args)
        except Exception as e:
            print(f"Box-Rueckruf: {e}")

    def _status(self):
        if self.bei_status:
            try:
                self.bei_status()
            except Exception:
                pass

    # --- Senden (aus beliebigen Threads)
    def online(self):
        return list(self.verbunden)

    def _senden(self, box_id, daten):
        ws = self.verbunden.get(box_id)
        if not ws or not self.loop:
            return False

        async def los():
            if isinstance(daten, (bytes, bytearray)):
                await ws.send_bytes(bytes(daten))
            else:
                await ws.send_json(daten)
        try:
            asyncio.run_coroutine_threadsafe(los(), self.loop).result(5)
            return True
        except Exception:
            return False

    def led(self, box_id, zustand):
        return self._senden(box_id, {"typ": "led", "zustand": zustand if zustand in ZUSTAENDE else "bereit"})

    def befehl(self, box_id, daten):
        return self._senden(box_id, daten)

    def ton(self, box_ids, pcm, art="sprache", stopp=None, vorher_gong=False):
        """PCM im Box-Format (22,05 kHz mono) an eine oder mehrere Boxen, ungefaehr in Echtzeit (Boxen puffern ~0,5 s)."""
        box_ids = [b for b in box_ids if b in self.verbunden]
        if not box_ids:
            return False
        if vorher_gong:
            pcm = gong() + pcm
        for b in box_ids:
            self._senden(b, {"typ": "ton_start", "rate": AUSGABE_RATE, "kanaele": 1, "art": art})
            self.led(b, {"sprache": "spricht", "musik": "musik"}.get(art, art))
        block = AUSGABE_RATE // 10 * 2          # 100 ms
        start = time.time()
        for i in range(0, len(pcm), block):
            if stopp is not None and stopp.is_set():
                break
            for b in box_ids:
                self._senden(b, pcm[i:i + block])
            voraus = (i + block) / 2 / AUSGABE_RATE - (time.time() - start)
            if voraus > 0.4:
                time.sleep(voraus - 0.4)
        for b in box_ids:
            self._senden(b, {"typ": "ton_ende"})
            self.led(b, "bereit")
        return True

    def stoppen(self, box_ids=None):
        for b in (box_ids if box_ids is not None else self.online()):
            self._senden(b, {"typ": "stopp"})
            self.led(b, "bereit")


class BoxSenke:
    """Ausgabe fuer StromSpieler/KlangSchleife: schickt Musik als Box-Format an Boxen, im Takt der Wiedergabe."""

    def __init__(self, server, box_ids, art="musik"):
        self.server, self.box_ids, self.art = server, list(box_ids), art
        self.start = None
        self.gesendet = 0.0

    def oeffnen(self):
        for b in self.box_ids:
            self.server.befehl(b, {"typ": "ton_start", "rate": AUSGABE_RATE, "kanaele": 1, "art": self.art})
            self.server.led(b, "musik")
        self.start = time.time()

    def schreiben(self, pcm, rate, kanaele):
        if self.start is None:
            self.oeffnen()
        daten = zu_box_format(pcm, rate, kanaele)
        for b in self.box_ids:
            self.server.befehl(b, daten)
        self.gesendet += len(daten) / 2 / AUSGABE_RATE
        voraus = self.gesendet - (time.time() - self.start)
        if voraus > 0.4:
            time.sleep(voraus - 0.4)

    def schliessen(self):
        for b in self.box_ids:
            self.server.befehl(b, {"typ": "ton_ende"})
            self.server.led(b, "bereit")


# ================================================================ Sprachbefehle fuer Boxen

def ziel_abtrennen(text):
    """'Spiel 1LIVE in der Kueche' -> ('Spiel 1LIVE', 'kueche'); 'ueberall' -> ('...', '*'). Sonst (text, None)."""
    t = text.strip().rstrip(".!?")
    m = re.search(r"\s+(?:(ueberall|überall|in allen raeumen|in allen räumen|auf allen boxen|im ganzen haus)|"
                  r"(?:auf der box |auf der |)(?:in der|im|in dem|in den|auf der box im|auf der box in der) ([\wäöüß -]{2,30}?))$",
                  t, flags=re.I)
    if not m:
        return text, None
    return t[:m.start()].strip(), "*" if m.group(1) else _norm(m.group(2))


def lokaler_befehl(text):
    """Durchsage und Gegensprechen. (aktion, daten) oder None."""
    t = text.strip().rstrip(".!")
    m = re.fullmatch(r"(?:hey |jarvis,? )?(?:mach(?:e)? (?:eine )?)?durchsage(?: an (?:die |den |das )?([\wäöüß -]+?)| (?:fuer|für) (?:alle|alle raeume|alle räume))?\s*[:,]?\s+(.+)",
                     t, flags=re.I) \
        or re.fullmatch(r"(?:hey |jarvis,? )?sag (?:allen|ueberall|überall|in allen raeumen|in allen räumen|im ganzen haus)\s*[:,]?\s+(?:dass\s+)?(.+)",
                        t, flags=re.I)
    if m:
        if m.lastindex == 2:
            ort, nachricht = m.group(1), m.group(2)
        else:
            ort, nachricht = None, m.group(1)
        return "durchsage", {"ziel": _norm(ort) if ort else "*", "text": nachricht.strip()}
    m = re.fullmatch(r"(?:hey |jarvis,? )?sag (?:in der|im|in dem) ([\wäöüß -]{2,30}?)\s*[:,]?\s+(?:dass\s+)?(.+)", t, flags=re.I)
    if m:
        return "durchsage", {"ziel": _norm(m.group(1)), "text": m.group(2).strip()}
    n = _norm(t)
    m = re.fullmatch(r"(?:jarvis )?(?:gegensprechen|sprechverbindung|verbindung) (?:mit|zu|zur|zum) (?:der |dem |den )?(.+)|"
                     r"(?:jarvis )?(?:verbinde mich mit|ruf|rufe|sprich mit) (?:der |dem |den |die |das )?(.+?)(?: an)?", n)
    if m:
        return "gegensprechen", {"ziel": (m.group(1) or m.group(2)).strip()}
    if re.fullmatch(r"(?:gegensprechen|verbindung|gespraech) (?:beenden|aus|ende)|auflegen|ende gegensprechen", n):
        return "gegensprechen_aus", {}
    return None
