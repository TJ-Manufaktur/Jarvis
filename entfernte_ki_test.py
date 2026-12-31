"""Test fuer entfernte_ki.py ohne Netzwerk (Tunnel und Ollama nachgebaut)."""
import tempfile
import time
from pathlib import Path

import requests

import entfernte_ki as e

GB = 1024 ** 3


class FalschesOllama:
    def __init__(self, _namen=None, **modelle):
        self.modelle, self.an = {k.replace("__", ":").replace("_", "."): v for k, v in modelle.items()}, True
        self.modelle.update(_namen or {})

    def get(self, url, **kw):
        if not self.an:
            raise requests.exceptions.ConnectionError("aus")
        liste = [{"name": n, "size": int(g * GB)} for n, g in self.modelle.items()]
        return type("R", (), {"status_code": 200, "raise_for_status": lambda s: None, "json": lambda s: {"models": liste}})()


class FalscherTunnel:
    offen, meldung, gebaut = True, "", 0
    url = "http://mac"

    def __init__(self, adresse, ordner):
        type(self).gebaut += 1
        self.da = True

    def merken(self):
        pass

    def warten(self):
        return type(self).offen

    def lebt(self):
        return self.da and type(self).offen

    def beenden(self):
        self.da = False


def _bis(bedingung, sekunden=5):
    ende = time.monotonic() + sekunden
    while time.monotonic() < ende:
        if bedingung():
            return True
        time.sleep(0.02)
    return False


def pruefen():
    # Modellauswahl
    k9, k4, g12, k35 = (e.U + "qwen3.5-abliterated:9b", e.U + "qwen3.5-abliterated:4b", e.U + "gemma-4-abliterated:12b",
                        e.U + "qwen3.6-abliterated:35b")
    da = {k9: 6.6, k4: 3.3, g12: 7.6, k35: 24.0}
    assert e.bestes(da, 11) == k9 and e.bestes(da, 6) == k4 and e.bestes(da, 32) == k35
    assert e.bestes(da, None, k35) == k35 and e.bestes(da, 11, g12) == g12
    assert e.bestes(da, 11, k35) == k9          # Wunsch passt nicht auf die Karte
    assert e.bestes(da, 0) == k4 and e.bestes(da, 0, k9) == k9 and e.bestes({}, 11) is None
    assert [e.empfehlung(v) for v in (11, 6, 4, 0)] == [k9, k4, e.U + "qwen3.5-abliterated:2b", e.U + "qwen3.5-abliterated:2b"]
    # nur unzensiert: zensierte werden nie von selbst gewaehlt - nur als eigener Wunsch
    gemischt = {"qwen3.5:9b": 6.6, "gemma4:12b": 7.6, k4: 3.3}
    assert e.bestes(gemischt, 11) == k4 and e.bestes({"qwen3.5:9b": 6.6}, 11) is None
    assert e.bestes(gemischt, 11, "qwen3.5:9b") == "qwen3.5:9b"
    ollama = FalschesOllama({k9: 6.6}, nomic_embed_text=0.3, gross__cloud=0, qwen3_5__4b=3.3)
    assert set(e.modelle("x", ollama)) == {k9, "qwen3.5:4b"}
    assert e.reserve_modell({"model": k35}, http=ollama, vram=11) == k9

    # Adresse: nichts darf als ssh-Option durchgehen
    assert e.adresse_pruefen(" tom@192.168.178.20 ") == "tom@192.168.178.20"
    for schlecht in ("", "192.168.1.2", "-oProxyCommand=x@y", "tom@-x", "tom@a b", "tom@a;rm", "a@b@c", None):
        try:
            e.adresse_pruefen(schlecht)
            raise AssertionError(schlecht)
        except e.EntferntFehler:
            pass
    zeile = e.freigabe_zeile("ssh-ed25519 AAAA jarvis")
    assert zeile.startswith("restrict,") and 'permitopen="localhost:11434"' in zeile and "command=" in zeile
    assert "Koppeln" in e.ssh_fehler_text("Permission denied (publickey)") and "aus" in e.ssh_fehler_text("Connection refused")

    # Verbindung: an, Ausfall, Rueckkehr, abschalten
    with tempfile.TemporaryDirectory() as ordner:
        cfg = {"anbieter": "ollama", "mac_aktiv": True, "mac_adresse": "tom@mac", "mac_modell": "qwen3.5:35b"}
        mac, meldungen = FalschesOllama(qwen3_5__35b=24, qwen3_5__9b=6.6), []
        FalscherTunnel.offen, FalscherTunnel.gebaut = True, 0
        v = e.Verbindung(ordner, lambda: dict(cfg), meldungen.append, FalscherTunnel, mac, abstand=0.05)
        try:
            assert v.ziel(cfg) is None and "gekoppelt" in v.grund       # noch kein Schluessel
            (Path(ordner) / e.SCHLUESSEL).write_text("x")
            assert _bis(lambda: v.ziel(cfg) == ("http://mac", "qwen3.5:35b"))
            assert FalscherTunnel.gebaut == 1
            mac.an = False
            assert _bis(lambda: v.ziel(cfg) is None) and "Ollama" in v.grund
            mac.an = True
            assert _bis(lambda: v.ziel(cfg) is not None)
            v.ausgefallen(pause=0.3)
            assert v.ziel(cfg) is None and _bis(lambda: v.ziel(cfg) is not None)
            FalscherTunnel.offen, FalscherTunnel.meldung = False, "ssh: connect to host mac port 22: Connection timed out"
            assert v.ziel(cfg) is None and _bis(lambda: "Ruhezustand" in v.grund)
            FalscherTunnel.offen = True
            assert _bis(lambda: v.ziel(cfg) is not None)
            assert sum("auf dem Mac (" in m for m in meldungen) == 4, meldungen     # nur Wechsel melden, kein Dauerfeuer
            cfg["mac_aktiv"] = False
            assert v.ziel(cfg) is None and _bis(lambda: v.tunnel is None)
        finally:
            v.beenden()
    return True
