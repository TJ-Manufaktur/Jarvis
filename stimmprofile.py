"""Stimmprofile: Jarvis erkennt an der Stimme, wer spricht, und schaltet auf dessen Profil um
(eigenes Gedaechtnis, eigene Anrede, eigener Charakter).

Technik: CAM++-Sprechermodell (3D-Speaker, VoxCeleb) ueber sherpa-onnx. Aus jeder Aufnahme wird ein
Stimmabdruck berechnet (512 Zahlen). Gespeichert werden nur diese Zahlen - keine Aufnahmen - und nur lokal.
Das ist eine Komfortfunktion, KEIN Sicherheitsschloss: eine Aufnahme oder Imitation kann sie taeuschen.
"""

import datetime as dt
import hashlib
import json
import os
import re
import threading
import urllib.request
import uuid
from pathlib import Path

import numpy as np

MODELL_NAME = "3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx"
MODELL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/" + MODELL_NAME)
MODELL_SHA256 = "98daf9bcf1c8abf3db374fec4c27a5eda7c58705bb3f180d057b085a72a88bb5"
RATE = 16000

# Schwellen (Kosinus-Aehnlichkeit), gemessen an Testaufnahmen: gleiche Person ab 1,5 s meist 0,4-0,8,
# fremde Personen bis ca. 0,35.
SCHWELLE_SICHER = 0.45      # ab hier gilt eine Stimme als erkannt ...
ABSTAND_SICHER = 0.10       # ... wenn sie so deutlich vor der zweitbesten liegt
SCHWELLE_GAST = 0.30        # liegen alle darunter (und genug Sprache), ist es eine unbekannte Stimme
MIN_SPRACHE_S = 1.2         # kuerzere Befehle ("Pause") aendern das Profil nicht
GAST_MIN_S = 2.0
MAX_ABDRUECKE = 12

ANLERN_SAETZE = [
    "Guten Morgen. Wie wird das Wetter heute, und brauche ich einen Regenschirm?",
    "Spiel bitte etwas ruhige Musik und mach das Licht im Wohnzimmer etwas dunkler.",
    "Erinnere mich morgen um acht Uhr daran, die Pakete zur Post zu bringen.",
    "Welche Termine habe ich naechste Woche, und wann ist der naechste freie Abend?",
    "Ich trinke meinen Kaffee am liebsten mit Milch und ohne Zucker.",
]

PERSOENLICHE_EINSTELLUNGEN = ("anrede", "charakter", "humor", "ehrlichkeit", "gespraechigkeit", "eigene_persoenlichkeit",
                              "neugierig", "wetter_ort", "ha_person", "routinen", "handy_benachrichtigung")
GAST = "gast"
HAUPT = "haupt"


# ---------------------------------------------------------------- Modell

def modell_sicherstellen(suchorte, ziel_ordner, status=lambda t: None):
    """Sucht das Modell (z. B. in der .exe mitgeliefert), sonst einmalig herunterladen (ca. 30 MB)."""
    for ort in suchorte:
        p = Path(ort) / MODELL_NAME
        if p.exists() and p.stat().st_size > 1_000_000:
            return p
    ziel = Path(ziel_ordner) / MODELL_NAME
    if ziel.exists() and ziel.stat().st_size > 1_000_000:
        return ziel
    status("Lade das Stimmerkennungs-Modell (einmalig, ca. 30 MB) ...")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_suffix(".tmp")
    h = hashlib.sha256()
    with urllib.request.urlopen(urllib.request.Request(MODELL_URL, headers={"User-Agent": "Jarvis"}), timeout=60) as r, \
            open(tmp, "wb") as f:
        while True:
            stueck = r.read(1 << 16)
            if not stueck:
                break
            h.update(stueck)
            f.write(stueck)
    if h.hexdigest() != MODELL_SHA256:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("Das heruntergeladene Stimm-Modell ist beschaedigt (Pruefsumme falsch).")
    tmp.replace(ziel)
    return ziel


# ---------------------------------------------------------------- Audio und Abdruck

def sprache_ausschneiden(audio):
    """Nimmt 16-bit-Mono-Bytes (16 kHz) oder ein float-Array und schneidet Stille heraus.
    Gibt (float32-Array nur mit Sprache, Sprechdauer in Sekunden) zurueck."""
    if isinstance(audio, (bytes, bytearray)):
        a = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768.0
    else:
        a = np.asarray(audio, dtype=np.float32)
    rahmen = int(0.03 * RATE)
    n = len(a) // rahmen
    if n < 3:
        return a[:0], 0.0
    bloecke = a[:n * rahmen].reshape(n, rahmen)
    pegel = np.sqrt((bloecke ** 2).mean(axis=1)) + 1e-9
    ruhe = np.percentile(pegel, 20)
    schwelle = max(ruhe * 2.5, 0.004)
    stimme = pegel > schwelle
    # etwas Polster um Sprachstellen, damit Silbenenden nicht abgeschnitten werden
    gepolstert = stimme.copy()
    for verschiebung in (1, 2, -1, -2):
        gepolstert |= np.roll(stimme, verschiebung)
    teile = bloecke[gepolstert]
    return teile.reshape(-1), float(stimme.sum() * 0.03)


class Stimmerkenner:
    def __init__(self, modell_pfad, threads=2):
        import sherpa_onnx

        self._ex = sherpa_onnx.SpeakerEmbeddingExtractor(
            sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(modell_pfad), num_threads=threads))
        self._lock = threading.Lock()

    def abdruck(self, audio):
        """Gibt (Abdruck oder None, Sprechdauer) zurueck. None bei zu wenig Sprache."""
        sprache, dauer = sprache_ausschneiden(audio)
        if dauer < 0.6 or len(sprache) < int(0.8 * RATE):
            return None, dauer
        with self._lock:
            s = self._ex.create_stream()
            s.accept_waveform(RATE, sprache)
            s.input_finished()
            e = np.array(self._ex.compute(s), dtype=np.float32)
        norm = np.linalg.norm(e)
        return (e / norm if norm > 0 else None), dauer


# ---------------------------------------------------------------- Profile

def _leer(name="Hauptnutzer"):
    return {"aktiv": HAUPT, "profile": [{"id": HAUPT, "name": name, "haupt": True, "abdruecke": [],
                                         "einverstanden": None, "einstellungen": {}}]}


class Profile:
    """Speichert Profile in profile.json (nur lokal). Thread-sicher."""

    def __init__(self, pfad, hauptname="Hauptnutzer"):
        self.pfad = Path(pfad)
        self._lock = threading.RLock()
        try:
            self.daten = json.loads(self.pfad.read_text(encoding="utf-8"))
            assert any(p.get("id") == HAUPT for p in self.daten.get("profile", []))
        except Exception:
            self.daten = _leer(hauptname)
        self.aktiv = self.daten.get("aktiv", HAUPT)
        if self.aktiv != GAST and not self.finden(self.aktiv):
            self.aktiv = HAUPT

    def speichern(self):
        with self._lock:
            self.daten["aktiv"] = self.aktiv if self.aktiv != GAST else HAUPT
            self.pfad.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.pfad.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.daten, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.pfad)

    # --- Zugriff
    def liste(self):
        return list(self.daten["profile"])

    def finden(self, pid):
        return next((p for p in self.daten["profile"] if p["id"] == pid), None)

    def nach_name(self, name):
        n = _norm(name)
        for p in self.daten["profile"]:
            if _norm(p["name"]) == n or (n and _norm(p["name"]).split(" ")[0] == n.split(" ")[0]):
                return p
        return None

    def name(self, pid=None):
        pid = pid or self.aktiv
        if pid == GAST:
            return "Gast"
        p = self.finden(pid)
        return p["name"] if p else "?"

    @property
    def mehrere(self):
        return len(self.daten["profile"]) > 1

    @property
    def erkennung_moeglich(self):
        return any(p.get("abdruecke") for p in self.daten["profile"])

    # --- Verwaltung
    def anlegen(self, name, einverstanden=True):
        with self._lock:
            p = {"id": uuid.uuid4().hex[:8], "name": name.strip()[:40] or "Neues Profil", "haupt": False,
                 "abdruecke": [], "einverstanden": dt.date.today().isoformat() if einverstanden else None,
                 "einstellungen": {}}
            self.daten["profile"].append(p)
            self.speichern()
            return p

    def umbenennen(self, pid, name):
        with self._lock:
            p = self.finden(pid)
            if p and name.strip():
                p["name"] = name.strip()[:40]
                self.speichern()

    def loeschen(self, pid):
        with self._lock:
            if pid == HAUPT:
                raise ValueError("Das Hauptprofil kann nicht geloescht werden.")
            self.daten["profile"] = [p for p in self.daten["profile"] if p["id"] != pid]
            if self.aktiv == pid:
                self.aktiv = HAUPT
            self.speichern()

    def stimme_loeschen(self, pid):
        with self._lock:
            p = self.finden(pid)
            if p:
                p["abdruecke"] = []
                self.speichern()

    def abdruecke_setzen(self, pid, abdruecke):
        with self._lock:
            p = self.finden(pid)
            p["abdruecke"] = [[round(float(x), 5) for x in a] for a in abdruecke][-MAX_ABDRUECKE:]
            p["einverstanden"] = p.get("einverstanden") or dt.date.today().isoformat()
            self.speichern()

    def einstellungen(self, pid=None):
        p = self.finden(pid or self.aktiv)
        return dict(p.get("einstellungen", {})) if p else {}

    def einstellungen_setzen(self, pid, werte):
        with self._lock:
            p = self.finden(pid)
            if p:
                p.setdefault("einstellungen", {}).update({k: v for k, v in werte.items() if k in PERSOENLICHE_EINSTELLUNGEN})
                self.speichern()

    # --- Erkennen
    def _mittel(self, p):
        a = np.array(p.get("abdruecke") or [], dtype=np.float32)
        if not len(a):
            return None
        m = a.mean(axis=0)
        return m / (np.linalg.norm(m) or 1.0)

    def bewerten(self, abdruck):
        """Aehnlichkeit des Abdrucks zu jedem angelernten Profil."""
        werte = {}
        for p in self.daten["profile"]:
            m = self._mittel(p)
            if m is not None and len(m) == len(abdruck):
                werte[p["id"]] = float(np.dot(abdruck, m))
        return werte


def entscheiden(werte, dauer):
    """Aus den Aehnlichkeiten die Entscheidung treffen.
    Gibt (profil_id | GAST | None, sicher) zurueck. None = unklar, aktuelles Profil behalten."""
    if not werte or dauer < MIN_SPRACHE_S:
        return None, False
    sortiert = sorted(werte.items(), key=lambda kv: kv[1], reverse=True)
    bester, wert = sortiert[0]
    zweiter = sortiert[1][1] if len(sortiert) > 1 else -1.0
    if wert >= SCHWELLE_SICHER and wert - zweiter >= ABSTAND_SICHER:
        return bester, True
    if wert < SCHWELLE_GAST and dauer >= GAST_MIN_S:
        return GAST, True
    return None, False


def anlern_qualitaet(abdruecke):
    """Wie einheitlich die Anlern-Proben sind (mittlere Aehnlichkeit untereinander, 0..1)."""
    a = np.array(abdruecke, dtype=np.float32)
    if len(a) < 2:
        return 0.0
    s = a @ a.T
    n = len(a)
    return float((s.sum() - n) / (n * (n - 1)))


def _norm(text):
    t = (text or "").lower()
    for x, y in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(x, y)
    return re.sub(r"[^a-z0-9 ]+", "", t).strip()


def profil_befehl(text):
    """'Ich bin's, Lisa' / 'Hier ist Lisa' / 'Hier spricht Lisa' -> 'Lisa'; 'Wer bin ich?' -> '?'"""
    t = (text or "").lower().strip()
    t = re.sub(r"^(hey |hallo |ok |okay )?(jarvis[, ]+)?", "", t)
    t = re.sub(r"[.!?,]+$", "", t).strip()
    if re.fullmatch(r"wer bin ich|wen hast du erkannt|mit wem sprichst du( gerade)?|wer spricht( gerade)?", t):
        return "?"
    m = re.fullmatch(r"(?:ich bin(?:'s| es|s)?|hier (?:ist|spricht)|du sprichst mit|hier ist die|hier ist der)[, ]+([a-zäöüß][\w äöüß-]{0,30})", t)
    if m:
        name = m.group(1).strip()
        if name.split(" ")[0] in ("muede", "müde", "zuhause", "da", "wieder", "zurueck", "zurück", "fertig", "bereit", "hungrig", "nicht"):
            return None
        return name
    return None
