"""Eigenes Aktivierungswort ohne Training ("Hey Max", "Computer", ...).

Nutzt die Schluesselwortsuche von sherpa-onnx mit einem kleinen englischen Modell (Zipformer, GigaSpeech, 3,3 Mio.
Parameter, Apache-2.0). Das Wort wird nur eingetippt; das Modell ist ein winziger Spracherkenner, der ausschliesslich
die vorgegebenen Woerter findet. Alles laeuft lokal, es geht kein Ton ins Internet.

Englisch klingende Woerter funktionieren am besten. Deutsche Laute (Umlaute, "sch", "ch") werden angenaehert.
"""

import hashlib
import io
import re
import tarfile
import tempfile
import urllib.request
from pathlib import Path

MODELL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/"
              "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01.tar.bz2")
MODELL_SHA256 = "f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a"
ORDNER_NAME = "kws"
DATEIEN = {
    "encoder": "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
    "decoder": "decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
    "joiner": "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
    "tokens": "tokens.txt",
    "bpe": "bpe.model",
}
RATE = 16000

# Empfindlichkeit 0..100 -> Schwelle des Modells (kleiner = reagiert leichter)
SCHWELLE_MAX, SCHWELLE_MIN = 0.55, 0.05
STRENGER_BEIM_SPRECHEN = 0.15
ABSTUFUNG = [round(SCHWELLE_MIN + i * 0.025, 3) for i in range(21)]   # 0.05 .. 0.55 fuer die Feinabstimmung


class WortFehler(Exception):
    """Meldung, die man dem Nutzer direkt zeigen kann."""


def schwelle(empfindlichkeit, sprechend=False):
    e = max(0, min(100, float(empfindlichkeit)))
    s = SCHWELLE_MAX - (SCHWELLE_MAX - SCHWELLE_MIN) * e / 100
    return min(0.8, s + STRENGER_BEIM_SPRECHEN) if sprechend else s


def empfindlichkeit_fuer(schwelle_wert):
    return (SCHWELLE_MAX - schwelle_wert) / (SCHWELLE_MAX - SCHWELLE_MIN) * 100


def wort_normalisieren(text):
    """'Hey Mäx!' -> 'HEY MAEX'. Nur Buchstaben, hoechstens 4 Woerter."""
    t = (text or "").strip().upper()
    for a, b in (("Ä", "AE"), ("Ö", "OE"), ("Ü", "UE"), ("ß", "SS"), ("É", "E"), ("È", "E")):
        t = t.replace(a, b)
    woerter = re.sub(r"[^A-Z ]+", " ", t).split()
    if not woerter:
        raise WortFehler("Bitte ein Aktivierungswort eingeben (nur Buchstaben).")
    if len(woerter) > 4:
        raise WortFehler("Das Aktivierungswort darf hoechstens 4 Woerter haben.")
    gesamt = "".join(woerter)
    if len(gesamt) < 4:
        raise WortFehler("Das Wort ist zu kurz, da springt Jarvis zu oft an. Besser zwei Silben, z. B. 'Hey Max'.")
    return " ".join(woerter)


def hinweis(wort):
    """Kurzer Rat zum gewaehlten Wort (oder '')."""
    w = wort_normalisieren(wort)
    if len(w.replace(" ", "")) < 6 and " " not in w:
        return "Kurze Einzelwoerter loesen leichter aus Versehen aus. Zwei Woerter wie 'Hey Max' sind sicherer."
    if re.search(r"AE|OE|UE|SCH|CH", w):
        return "Deutsche Laute wie Umlaute oder 'sch' erkennt das (englische) Modell nur ungefaehr - bitte testen."
    return ""


# ---------------------------------------------------------------- Modell

def modell_sicherstellen(suchorte, ziel_ordner, status=lambda t: None):
    """Sucht das Modell (in der .exe mitgeliefert), sonst einmalig herunterladen (ca. 18 MB, davon 5,5 MB behalten)."""
    def vollstaendig(ordner):
        return all((Path(ordner) / f).exists() for f in DATEIEN.values())

    for ort in suchorte:
        if vollstaendig(Path(ort) / ORDNER_NAME):
            return Path(ort) / ORDNER_NAME
    ziel = Path(ziel_ordner) / ORDNER_NAME
    if vollstaendig(ziel):
        return ziel
    status("Lade das Modell fuer eigene Aktivierungswoerter (einmalig, ca. 18 MB) ...")
    with urllib.request.urlopen(urllib.request.Request(MODELL_URL, headers={"User-Agent": "Jarvis"}), timeout=120) as r:
        daten = r.read()
    if hashlib.sha256(daten).hexdigest() != MODELL_SHA256:
        raise WortFehler("Das heruntergeladene Wort-Modell ist beschaedigt (Pruefsumme falsch).")
    ziel.mkdir(parents=True, exist_ok=True)
    gesucht = set(DATEIEN.values())
    with tarfile.open(fileobj=io.BytesIO(daten), mode="r:bz2") as tar:
        for eintrag in tar.getmembers():
            name = Path(eintrag.name).name
            if eintrag.isfile() and name in gesucht:
                inhalt = tar.extractfile(eintrag).read()
                tmp = ziel / (name + ".tmp")
                tmp.write_bytes(inhalt)
                tmp.replace(ziel / name)
    if not vollstaendig(ziel):
        raise WortFehler("Im Wort-Modell fehlen Dateien.")
    return ziel


class Wortsucher:
    """Findet ein eingetipptes Wort im Mikrofon-Strom (16 kHz, int16, beliebige Blockgroesse)."""

    def __init__(self, modell_ordner, wort, empfindlichkeit=50):
        import sentencepiece
        import sherpa_onnx

        self.ordner = Path(modell_ordner)
        self.wort = wort_normalisieren(wort)
        bpe = sentencepiece.SentencePieceProcessor(model_file=str(self.ordner / DATEIEN["bpe"]))
        self.tokens = " ".join(bpe.encode(self.wort, out_type=str))
        self.marke = self.wort.replace(" ", "_")
        # Die Bibliothek braucht beim Start eine Wortdatei; die echten Woerter kommen pro Strom dazu.
        self._datei = Path(tempfile.gettempdir()) / f"jarvis_wort_{abs(hash(self.tokens))}.txt"
        self._datei.write_text(f"{self.tokens} @{self.marke}\n", encoding="utf-8")
        p = lambda k: str(self.ordner / DATEIEN[k])
        try:
            self.kws = sherpa_onnx.KeywordSpotter(tokens=p("tokens"), encoder=p("encoder"), decoder=p("decoder"),
                                                  joiner=p("joiner"), keywords_file=str(self._datei), num_threads=1,
                                                  max_active_paths=4, num_trailing_blanks=1, provider="cpu")
        except Exception as e:
            raise WortFehler(f"Das Wort '{wort}' laesst sich nicht verwenden ({e}).")
        self.empfindlichkeit = empfindlichkeit
        self._sprechend = None
        self.strom = None
        self.zuruecksetzen()

    def _schluessel(self, schwelle_wert, boost=1.5):
        return f"{self.tokens} :{boost} #{schwelle_wert:.3f} @{self.marke}"

    def strom_mit(self, schwelle_wert):
        return self.kws.create_stream(self._schluessel(schwelle_wert))

    def zuruecksetzen(self, sprechend=False):
        self._sprechend = sprechend
        self.strom = self.strom_mit(schwelle(self.empfindlichkeit, sprechend))

    def _fuettern(self, strom, samples):
        strom.accept_waveform(RATE, samples)
        treffer = 0
        while self.kws.is_ready(strom):
            self.kws.decode_stream(strom)
            if self.kws.get_result(strom):
                treffer += 1
                self.kws.reset_stream(strom)
        return treffer

    def pruefen(self, daten, sprechend=False):
        """daten: int16-Bytes. True, wenn das Wort gerade gesagt wurde."""
        import numpy as np

        if sprechend != self._sprechend:
            self.zuruecksetzen(sprechend)
        samples = np.frombuffer(daten, dtype=np.int16).astype(np.float32) / 32768.0
        return self._fuettern(self.strom, samples) > 0

    def zaehlen(self, audio, schwelle_wert):
        """Wie oft das Wort in einer Aufnahme vorkommt (fuer die Feinabstimmung)."""
        import numpy as np

        strom = self.strom_mit(schwelle_wert)
        samples = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768.0
        treffer = 0
        for i in range(0, len(samples), 1600):
            treffer += self._fuettern(strom, samples[i:i + 1600])
        treffer += self._fuettern(strom, np.zeros(RATE // 2, dtype=np.float32))
        return treffer

    def abstimmen(self, audio, erwartet, stoerung=None):
        """Feinabstimmung: audio enthaelt das Wort 'erwartet'-mal (int16-Bytes, 16 kHz).
        stoerung: optional eine Aufnahme ohne das Wort (normales Reden), dort soll es nicht ausloesen.
        Gibt (empfohlene Empfindlichkeit 0..100 oder None, Text fuer den Nutzer) zurueck."""
        strengste = None
        for s in reversed(ABSTUFUNG):                 # von streng nach locker
            if self.zaehlen(audio, s) >= erwartet:
                strengste = s
                break
        if strengste is None:
            beste = max(self.zaehlen(audio, SCHWELLE_MIN), 0)
            return None, (f"Das Wort wurde nur {beste} von {erwartet} Mal erkannt. Bitte deutlicher sprechen, naeher ans "
                          "Mikrofon gehen oder ein englischer klingendes Wort waehlen (z. B. 'Hey Max', 'Computer').")
        # etwas Spielraum zur lockeren Seite, damit es auch leiser/weiter weg klappt
        empfohlen = max(10, min(95, round(empfindlichkeit_fuer(strengste) + 15)))
        text = f"Erkannt in {erwartet} von {erwartet} Versuchen. Empfindlichkeit auf {empfohlen} gesetzt."
        if stoerung is not None:
            fehl = self.zaehlen(stoerung, schwelle(empfohlen))
            while fehl and empfohlen > 10 and schwelle(empfohlen - 5) <= strengste:
                empfohlen -= 5
                fehl = self.zaehlen(stoerung, schwelle(empfohlen))
            if fehl:
                text += (f" Achtung: Beim normalen Reden ist er {fehl}x faelschlich angesprungen. Ein laengeres Wort "
                         "waere sicherer.")
        return empfohlen, text
