"""Werkzeug-Vorauswahl fuer lokale Modelle (Ollama).

Alle Werkzeuge zusammen brauchen mehrere tausend Tokens pro Anfrage. Lokale Modelle bekommen deshalb nur die
Grundwerkzeuge und die Bereiche, die zum Gespraech passen. Fehlt etwas, laedt das Modell den Bereich mit
'werkzeuge_nachladen' selbst nach. Alles wird aus dem Verlauf abgeleitet, es gibt keinen eigenen Zustand.
"""
import json
import re

NACHLADEN = "werkzeuge_nachladen"
LETZTE_FRAGEN = 3   # so viele Nutzer-Nachrichten zaehlen fuer die Auswahl (Folgefragen wie "und morgen?")

GRUND = {"websuche", "webseite_abrufen", "wetter", "merken", "erinnerung_stellen", "ha_status", "ha_aktion"}

# Bereich: (Werkzeuge, Stichwoerter als Regex auf kleingeschriebenem Text ohne Umlaute)
BEREICHE = {
    "programme": (
        {"programm_starten", "programme_suchen", "oeffnen", "fenster_auflisten", "fenster_steuern", "pc_steuern",
         "systemstatus", "zwischenablage"},
        r"programm|\bapps?\b|start|oeffne|aufmachen|mach\b.*\bauf\b|schliess|beende|fenster|monitor|minimier|maximier|"
        r"laut|leise|stumm|\bton\b|hell|dunkl|sperr|ruhezustand|herunterfahr|runterfahr|\bpc\b|rechner|computer|\bcpu\b|"
        r"speicher|akku|temperatur|zwischenablage|kopiert|desktop|\bspiel(e|st)?\b|steam|browser|chrome|discord|\bobs\b"),
    "bedienen": (
        {"bildschirm_ansehen", "bedienelemente", "maus", "tastatur", "befehl_ausfuehren", "fenster_auflisten",
         "fenster_steuern", "programm_starten"},
        r"klick|\bmaus|tastatur|tipp|taste|drueck|scroll|bildschirm|screenshot|\bsiehst\b|schau|powershell|befehl|"
        r"prozess|ausfuell|knopf|button|markier|einfueg|\bfeld\b"),
    "dateien": (
        {"datei_lesen", "ordner_auflisten", "datei_schreiben", "dateien_verwalten", "oeffnen", "zwischenablage"},
        r"datei|ordner|dokument|\bpdf\b|download|verschieb|umbenenn|kopier|papierkorb|speicher|\btext\b|laufwerk|"
        r"desktop|[a-z]:\\"),
    "musik": (
        {"spotify_abspielen", "spotify_steuern", "radio_und_klaenge", "pc_steuern"},
        r"musik|spotify|\bspiel|song|\blied|album|playlist|kuenstler|\bband\b|radio|sender|podcast|pause|weiter|"
        r"naechste|vorherige|laut|leise|geraeusch|rauschen|regen|einschlaf|laeuft|\bhoer"),
    "kalender": (
        {"kalender_termine", "kalender_eintragen", "kalender_aendern", "kalender_loeschen", "erinnerungen_verwalten",
         "briefing"},
        r"kalender|termin|\btrag|eintrag|steht .*\ban\b|verabred|geburtstag|\bwoche|montag|dienstag|mittwoch|"
        r"donnerstag|freitag|samstag|sonntag|briefing|guten morgen|verschieb|vorhab"),
    "erinnerungen": (
        {"erinnerung_stellen", "erinnerungen_verwalten"},
        r"timer|wecker|weck|erinner|minuten|\bstunden?\b|alarm"),
    "haushalt": (
        {"liste", "liste_teilen", "kochmodus", "pakete", "ablageort", "durchsage", "erinnerungen_verwalten"},
        r"liste|einkauf|einkaeuf|kauf|to-?do|aufgabe|notiz|notier|\bkoch|rezept|zutat|backen|paket|sendung|lieferung|"
        r"\bdhl\b|hermes|\bdpd\b|amazon|\bliegt|hingelegt|\bwo (ist|sind|hab)|durchsage|\bsag .*bescheid|handy|qr"),
    "nachrichten": (
        {"nachrichten", "briefing"},
        r"nachricht|schlagzeile|tagesschau|\bnews\b|neuigkeit|was gibt.?s neues|briefing|guten morgen"),
    "jarvis": (
        {"humor_einstellen", "persoenlichkeit_einstellen", "vergessen", "nicht_stoeren", "routinen", "dolmetscher",
         "jarvis_aktualisieren", "jarvis_erweitern", "skills_verwalten", "jarvis_neustarten", "kern_umbauen"},
        r"humor|ernst|charakter|persoenlichkeit|ehrlich|gespraechig|prozent|\bsei\b|vergiss|vergess|stoer|ruhe\b|routine|"
        r"dolmetsch|uebersetz|update|aktualisier|version|\blern|bring dir|beibring|faehigkeit|skill|erweiter|neu ?start|"
        r"starte? dich|quellcode|\bkern\b|bau dich|umbau|programmcode|deinen code"),
}


def _norm(text):
    text = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return text


def _text(nachricht):
    inhalt = nachricht.get("content") or ""
    if isinstance(inhalt, list):
        inhalt = " ".join(t.get("text", "") for t in inhalt if t.get("type") == "text")
    return inhalt.split("\n\n[Angehaengte Datei]\n")[0]   # Dateiinhalte sagen nichts ueber den Wunsch


def bereiche_fuer(text):
    text = _norm(text)
    return {name for name, (_, muster) in BEREICHE.items() if re.search(muster, text)}


def _nachladen_werkzeug():
    return {"type": "function", "function": {
        "name": NACHLADEN,
        "description": "Du siehst nur einen Teil deiner Werkzeuge. Fehlt dir eins fuer den Wunsch des Nutzers, lade hier den "
                       "passenden Bereich nach, statt zu sagen, dass du es nicht kannst. programme = Programme, Fenster, "
                       "Lautstaerke, Systemstatus; bedienen = Bildschirm, Maus, Tastatur, PowerShell; dateien; musik = Spotify, "
                       "Radio; kalender; erinnerungen = Timer, Wecker; haushalt = Listen, Kochen, Pakete, Ablageorte, "
                       "Durchsagen; nachrichten; jarvis = Humor, Charakter, Routinen, Dolmetscher, Nicht stoeren, Skills, Update.",
        "parameters": {"type": "object", "properties": {"bereich": {"type": "string", "enum": list(BEREICHE)}},
                       "required": ["bereich"]}}}


def auswahl(alle, nachrichten):
    """Teilmenge von alle (Reihenfolge bleibt), passend zum Verlauf, plus 'werkzeuge_nachladen'."""
    bereiche, namen = set(), set(GRUND)
    fragen = [n for n in nachrichten if n.get("role") == "user"][-LETZTE_FRAGEN:]
    for frage in fragen:
        bereiche |= bereiche_fuer(_text(frage))
    for n in nachrichten:
        for aufruf in n.get("tool_calls") or []:
            funktion = aufruf.get("function") or {}
            namen.add(funktion.get("name"))              # schon benutzte Werkzeuge bleiben verfuegbar
            if funktion.get("name") == NACHLADEN:
                try:
                    bereiche.add(json.loads(funktion.get("arguments") or "{}").get("bereich"))
                except (ValueError, AttributeError):
                    pass
    for b in bereiche & set(BEREICHE):
        namen |= BEREICHE[b][0]
    bekannt = GRUND.union(*(w for w, _ in BEREICHE.values()))
    # Unbekannte Werkzeuge (Skills, spaeter ergaenzte) immer mitschicken
    teil = [t for t in alle if t["function"]["name"] in namen or t["function"]["name"] not in bekannt]
    return teil + [_nachladen_werkzeug()] if len(teil) < len(alle) else list(alle)


def nachladen(bereich):
    if bereich not in BEREICHE:
        return "Diesen Bereich gibt es nicht. Moeglich: " + ", ".join(BEREICHE)
    return f"Bereich {bereich} ist geladen. Nutze jetzt das passende Werkzeug."
