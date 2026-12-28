"""'Wo habe ich ... hingelegt?' - Ablageorte merken (pro Profil, nur lokal in ablage.json).

'Merk dir, der Ersatzschluessel liegt in der Schublade' / 'Ich habe den Pass in den Safe gelegt'
'Wo ist der Ersatzschluessel?' / 'Wo habe ich den Pass hingelegt?' / 'Vergiss, wo der Pass ist'
"""

import datetime as dt
import json
import re
import threading
from pathlib import Path

DATEI = "ablage.json"
_LOCK = threading.Lock()
_ARTIKEL = r"(?:der|die|das|den|dem|des|mein|meine|meinen|meinem|meiner|unser|unsere|unseren|unserem|ein|eine|einen)"


def _norm(text):
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", t)).strip()


def _schluessel(ding):
    worte = [w for w in _norm(ding).split() if not re.fullmatch(_ARTIKEL, w)]
    worte = [w[:-1] if len(w) > 4 and w.endswith(("s", "n", "e")) else w for w in worte]
    return " ".join(worte)


def _original(text, start, ende):
    return re.sub(r"\s+", " ", text[start:ende]).strip(" ,.!?")


def lokaler_befehl(text):
    """(aktion, daten) oder None. aktion: merken, suchen, vergessen, liste."""
    o = re.sub(r"\s+", " ", (text or "").strip().rstrip(".!?"))
    o = re.sub(r"^(?:hey |jarvis,? |bitte )+", "", o, flags=re.I)
    m = re.fullmatch(rf"(?:merk dir|merke dir|notier dir|notiere)(?: bitte)?,? (?:dass )?({_ARTIKEL} .+?|[a-zäöüß0-9 -]+?) "
                     r"(liegt|liegen|ist|sind|steht|stehen|haengt|hängt|haengen|hängen|steckt|stecken|befindet sich|befinden sich) "
                     r"(.+?)(?: liegt| liegen| ist| sind| steht| stehen)?", o, flags=re.I)
    if m:
        return "merken", {"ding": m.group(1).strip(), "ort": m.group(3).strip()}
    m = re.fullmatch(rf"ich (?:habe|hab) ({_ARTIKEL} .+?|[a-zäöüß0-9 -]+?) (in|im|in die|in den|in das|auf|auf den|auf die|auf das|"
                     r"unter|unter den|unter die|unters|hinter|hinter den|hinter die|neben|neben den|neben die|bei|zu|ins|ans|an) "
                     r"(.+?) (?:gelegt|getan|gestellt|gesteckt|gepackt|gehaengt|gehängt|versteckt|verstaut)", o, flags=re.I)
    if m:
        return "merken", {"ding": m.group(1).strip(), "ort": f"{m.group(2)} {m.group(3)}".strip()}
    m = re.fullmatch(rf"wo (?:ist|sind|liegt|liegen|steht|stehen|habe ich|hab ich|hatte ich|haben wir)(?: denn| nochmal| eigentlich)? "
                     rf"({_ARTIKEL} .+?|[a-zäöüß0-9 -]+?)(?: hingelegt| hingetan| hingestellt| gelassen| versteckt| verstaut| hin)?", o, flags=re.I)
    if m:
        ding = m.group(1).strip()
        if _norm(ding) in ("es", "das", "er", "sie", "du", "ich", "wir"):
            return None
        return "suchen", {"ding": ding}
    m = re.fullmatch(rf"vergiss,? wo ({_ARTIKEL} .+?|[a-zäöüß0-9 -]+?) (?:liegt|liegen|ist|sind|steht)", o, flags=re.I)
    if m:
        return "vergessen", {"ding": m.group(1).strip()}
    if re.fullmatch(r"was (?:hast du dir|habe ich dir) (?:alles )?(?:fuer|für) (?:ablageorte|orte) gemerkt|"
                    r"wo liegt (?:alles|was)|liste (?:der |meiner )?ablageorte", o, flags=re.I):
        return "liste", {}
    return None


class Ablage:
    def __init__(self, ordner):
        self.pfad = Path(ordner) / DATEI

    def _laden(self):
        try:
            return json.loads(self.pfad.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _speichern(self, daten):
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.pfad.with_suffix(".tmp")
        tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.pfad)

    def ausfuehren(self, aktion, daten, profil="haupt"):
        profil = profil or "haupt"
        with _LOCK:
            alle = self._laden()
            meine = alle.setdefault(profil, {})
            if aktion == "merken":
                ding, ort = daten["ding"][:80], daten["ort"][:120]
                meine[_schluessel(ding)] = {"ding": ding, "ort": ort, "seit": dt.date.today().isoformat()}
                self._speichern(alle)
                return f"Gemerkt: {ding} {self._verb(ding)} {ort}."
            if aktion == "suchen":
                eintrag = self._finden(meine, daten["ding"])
                if not eintrag:
                    return f"Wo {daten['ding']} {self._verb(daten['ding'])}, hast du mir nicht gesagt."
                seit = dt.date.fromisoformat(eintrag["seit"])
                wann = "" if (dt.date.today() - seit).days < 1 else f" (das hast du mir am {seit.day}.{seit.month}. gesagt)"
                return f"{eintrag['ding'][:1].upper() + eintrag['ding'][1:]} {self._verb(eintrag['ding'])} {eintrag['ort']}{wann}."
            if aktion == "vergessen":
                eintrag = self._finden(meine, daten["ding"])
                if not eintrag:
                    return "Dazu habe ich nichts gespeichert."
                meine.pop(_schluessel(eintrag["ding"]), None)
                self._speichern(alle)
                return f"Vergessen: {eintrag['ding']}."
            if aktion == "liste":
                if not meine:
                    return "Ich habe mir noch keine Ablageorte gemerkt."
                return " ".join(f"{e['ding']}: {e['ort']}." for e in meine.values())
        return None

    def _finden(self, meine, ding):
        s = _schluessel(ding)
        if s in meine:
            return meine[s]
        worte = set(s.split())
        for k, e in meine.items():
            if worte and (worte <= set(k.split()) or set(k.split()) <= worte):
                return e
        return None

    @staticmethod
    def _verb(ding):
        w = _norm(ding).split()
        plural = bool(w) and (w[0] in ("die", "meine", "unsere") and w[-1].endswith(("n", "s", "e")) and len(w) > 1
                              and w[-1] not in ("tasche", "brille", "jacke", "karte", "uhr", "kette", "fernbedienung"))
        return "liegen" if plural else "liegt"

    def anzahl(self):
        return sum(len(v) for v in self._laden().values())

    def profil_loeschen(self, profil):
        with _LOCK:
            alle = self._laden()
            alle.pop(profil or "haupt", None)
            self._speichern(alle)
