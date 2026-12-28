"""Kochmodus: Rezept Schritt fuer Schritt vorlesen, Zutaten nachfragen, Timer pro Schritt.

Die KI liefert das Rezept einmal ueber das Werkzeug 'kochmodus' (start). Danach laeuft alles ohne KI:
'weiter', 'zurueck', 'nochmal', 'welche Zutaten', 'wie viel Mehl', 'Timer', 'Kochmodus beenden'.
"""

import re
import time

LEERLAUF_S = 3 * 3600      # nach 3 Stunden ohne Befehl endet der Kochmodus von selbst


def _norm(text):
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    t = re.sub(r"\b(hey|jarvis|bitte|mal|sir|doch|jetzt|okay|ok|gut|super|und)\b", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _dauer_aus_text(text):
    """'10 Minuten', 'eine halbe Stunde', '1 Std. 20 Min' im Schritttext -> Minuten (fuer den Schritt-Timer)."""
    t = _norm(text)
    if re.search(r"halbe stunde", t):
        return 30
    m = re.search(r"(\d+)(?: bis (\d+))? ?(minuten|min|stunden?|std)\b", t)
    if not m:
        return None
    wert = int(m.group(2) or m.group(1))
    return wert * 60 if m.group(3).startswith(("stunde", "std")) else wert


class Kochsitzung:
    def __init__(self, titel, zutaten, schritte, portionen=None):
        self.titel = (titel or "Rezept").strip()[:80]
        self.portionen = portionen
        self.zutaten = []
        for z in zutaten or []:
            if isinstance(z, dict):
                text = f"{(z.get('menge') or '').strip()} {(z.get('name') or '').strip()}".strip()
            else:
                text = str(z).strip()
            if text:
                self.zutaten.append(text[:120])
        self.schritte = []
        for s in schritte or []:
            if isinstance(s, dict):
                text, minuten = str(s.get("text") or "").strip(), s.get("minuten")
            else:
                text, minuten = str(s).strip(), None
            if not text:
                continue
            try:
                minuten = float(minuten) if minuten not in (None, "") else _dauer_aus_text(text)
            except (TypeError, ValueError):
                minuten = _dauer_aus_text(text)
            self.schritte.append({"text": text[:500], "minuten": minuten if minuten and minuten > 0 else None})
        if not self.schritte:
            raise ValueError("Das Rezept hat keine Schritte.")
        self.index = -1
        self.zuletzt = time.time()

    # --- Ansagen
    def _schritt_satz(self):
        s = self.schritte[self.index]
        satz = f"Schritt {self.index + 1} von {len(self.schritte)}: {s['text'].rstrip('.')}."
        if s["minuten"]:
            m = s["minuten"]
            dauer = f"{int(m)} Minuten" if m == int(m) else f"{m:g} Minuten".replace(".", ",")
            satz += f" Sag 'Timer', dann stelle ich {dauer}."
        if self.index == len(self.schritte) - 1:
            satz += " Das ist der letzte Schritt. Guten Appetit!"
        return satz

    def start_satz(self):
        teile = [f"Okay, wir kochen {self.titel}" + (f" fuer {self.portionen} Portionen" if self.portionen else "") + "."]
        if self.zutaten:
            teile.append(f"Du brauchst {len(self.zutaten)} Zutat{'en' if len(self.zutaten) != 1 else ''}: " + ", ".join(self.zutaten[:12]) +
                         ("" if len(self.zutaten) <= 12 else " und weitere") + ".")
        teile.append(f"Es sind {len(self.schritte)} Schritte. Sag 'weiter', wenn du bereit bist.")
        return " ".join(teile)

    def weiter(self):
        if self.index >= len(self.schritte) - 1:
            return "Das war schon der letzte Schritt. Sag 'Kochmodus beenden', wenn du fertig bist."
        self.index += 1
        return self._schritt_satz()

    def zurueck(self):
        if self.index <= 0:
            self.index = 0
            return "Wir sind beim ersten Schritt. " + self._schritt_satz()
        self.index -= 1
        return self._schritt_satz()

    def nochmal(self):
        return self._schritt_satz() if self.index >= 0 else self.start_satz()

    def gehe_zu(self, nummer):
        if not 1 <= nummer <= len(self.schritte):
            return f"Das Rezept hat nur {len(self.schritte)} Schritte."
        self.index = nummer - 1
        return self._schritt_satz()

    def zutaten_satz(self):
        if not self.zutaten:
            return "Zu diesem Rezept habe ich keine Zutatenliste."
        return "Du brauchst: " + ", ".join(self.zutaten) + "."

    def wie_viel(self, wort):
        w = _norm(wort)
        stamm = w[:-1] if len(w) > 4 and w.endswith(("n", "s", "e")) else w
        treffer = [z for z in self.zutaten if stamm and stamm in _norm(z)]
        if treffer:
            return " und ".join(treffer) + "."
        return f"{wort.strip().capitalize()} steht nicht in der Zutatenliste."

    def schritt_timer(self):
        """(minuten, name) fuer den Timer des aktuellen Schritts oder None."""
        if self.index < 0:
            return None
        s = self.schritte[self.index]
        return (s["minuten"], f"Schritt {self.index + 1}") if s["minuten"] else None

    def abgelaufen(self):
        return time.time() - self.zuletzt > LEERLAUF_S


def lokaler_befehl(text):
    """Nur waehrend des Kochmodus gefragt. (aktion, wert) oder None."""
    t = _norm(text)
    if not t or len(t.split()) > 10:
        return None
    if re.fullmatch(r"(?:kochmodus|kochen|rezept) (?:beenden|aus|stopp|ende|schliessen)|(?:beende|stopp) (?:den )?kochmodus|fertig gekocht|"
                    r"wir sind fertig|ich bin fertig mit kochen", t):
        return "beenden", None
    if re.fullmatch(r"weiter|naechste?r? schritt|und dann|was (?:kommt|ist) als naechstes|was jetzt|weiter gehts|weiter geht s|"
                    r"erledigt|geschafft|fertig|naechster|der naechste schritt", t):
        return "weiter", None
    if re.fullmatch(r"zurueck|vorherige?r? schritt|einen schritt zurueck|was war davor|letzter schritt", t):
        return "zurueck", None
    if re.fullmatch(r"nochmal|noch ?mal|wiederhole?(?: das| den schritt)?|was war das|wie bitte|sag das nochmal|"
                    r"welcher schritt(?: ist das)?|wo sind wir", t):
        return "nochmal", None
    m = re.fullmatch(r"(?:geh(?:e)? zu |zu )?schritt (\d+)", t)
    if m:
        return "gehe_zu", int(m.group(1))
    if re.fullmatch(r"(?:welche|was fuer) zutaten(?: brauche ich| brauch ich| sind das)?|was brauche ich(?: alles)?|zutaten(?:liste)?", t):
        return "zutaten", None
    m = re.fullmatch(r"wie ?viel(?:e)? (.+?)(?: brauche ich| brauch ich| kommt rein| kommen rein| muss rein| nehme ich)?", t)
    if m:
        return "wie_viel", m.group(1)
    if re.fullmatch(r"timer|(?:stell|starte?)(?: den| einen)? timer|ja(?: timer| stell den timer)?|timer stellen|timer starten", t):
        return "timer", None
    return None
