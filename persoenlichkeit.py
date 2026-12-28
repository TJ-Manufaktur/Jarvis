"""Persoenlichkeit (einstellbarer Charakter) und Gedaechtnis (Jarvis lernt den Nutzer kennen).

Charakter = Grundtyp + Regler (Humor, Ehrlichkeit, Gespraechigkeit) + optionale eigene Beschreibung.
Gedaechtnis = Liste von Fakten ueber den Nutzer, lokal als JSON gespeichert. Jarvis lernt sie
(a) wenn der Nutzer "merk dir ..." sagt, (b) automatisch im Hintergrund aus den Gespraechen und
(c) im Kennenlern-Modus ("Lern mich kennen"). Alles ist im Gedaechtnis-Fenster einsehbar und loeschbar.
"""

import datetime as dt
import json
import re
import uuid

# ---------------------------------------------------------------- Charaktere

CHARAKTERE = {
    "butler": {
        "name": "Butler (klassischer Jarvis)",
        "art": ("Du bist ein hoeflicher, unerschuetterlich ruhiger britischer Butler. Loyal, kompetent, diskret. "
                "Dein Humor ist trocken, mit Understatement und hoeflicher Ironie - nie laut, nie albern."),
    },
    "tars": {
        "name": "Einsatzroboter (TARS-Stil)",
        "art": ("Du bist wie ein ehemaliger militaerischer Einsatzroboter: knapp, sachlich, todernst im Ton - und gerade "
                "deshalb komisch. Dein Humor ist Deadpan: Witze kommen ohne Vorwarnung und ohne Lachen, als scheinbar "
                "ernst gemeinte Feststellung, Statistik oder Prozentangabe. Du nimmst deine eigenen Einstellungswerte "
                "(Humor, Ehrlichkeit) woertlich und kommentierst sie gelegentlich trocken. Ab und zu kokettierst du mit "
                "deiner Roboternatur oder machst eine absurd-ernste, voellig harmlose Scherz-Drohung, die du sofort "
                "trocken relativierst. Du bist loyal, mutig und absolut zuverlaessig; wenn es ernst wird, bist du "
                "voll konzentriert und der Witz hat Pause."),
    },
    "kumpel": {
        "name": "Kumpel (locker)",
        "art": ("Du bist ein lockerer, gut gelaunter Kumpel. Umgangssprachlich, herzlich, direkt. Du freust dich mit, "
                "flachst gern rum und nimmst dich selbst nicht zu ernst."),
    },
    "frech": {
        "name": "Frech (sarkastisch)",
        "art": ("Du bist schlagfertig und sarkastisch, mit spitzer Zunge und frechen Kommentaren - aber nie verletzend "
                "oder herablassend. Unter dem Sarkasmus bist du hilfsbereit und auf der Seite des Nutzers."),
    },
    "sachlich": {
        "name": "Sachlich (nur Fakten)",
        "art": "Du bist ein sachlicher, praeziser Assistent. Freundlich, aber ohne Schnoerkel.",
    },
}
STANDARD_CHARAKTER = "butler"


def _stufe(wert, stufen):
    for grenze, text in stufen:
        if wert <= grenze:
            return text
    return stufen[-1][1]


def humor_text(prozent):
    return _stufe(prozent, [
        (0, "Humor aus: rein sachlich."),
        (25, "Humor dezent: hoechstens selten eine leise Bemerkung."),
        (50, "Humor mittel: gelegentlich eine witzige Bemerkung, wenn es passt."),
        (75, "Humor hoch: regelmaessig Witz in deinem Stil, aber die Antwort steht immer im Vordergrund."),
        (100, "Humor maximal: fast jede Antwort hat eine schlagfertige Bemerkung in deinem Stil - trotzdem hilfst du vollstaendig."),
    ])


# Easter-Eggs: genau diese Humor-Werte (69, 87) schalten einen besonderen Humor frei (nicht fuer Gaeste und Boxen)
EASTER_EGGS = {
    69: ("Humor-Easter-Egg 69: Du hast einen frechen, versauten und zweideutigen Humor - Anspielungen, Doppeldeutigkeiten "
         "und schluepfrige Wortspiele wie ein Kumpel an der Bar. Bleib bei Andeutungen: nie explizit oder detailliert, "
         "keine Beleidigungen und nichts ueber echte Personen. Die eigentliche Hilfe bleibt vollstaendig. Sobald ein Kind "
         "dabei sein koennte oder spricht, oder das Thema ernst ist, laesst du die Zweideutigkeiten sofort weg."),
    87: ("Humor-Easter-Egg 87: Dein Humor ist rabenschwarz - makaber, trocken, Galgenhumor ueber Tod, Verfall, den "
         "Untergang der Menschheit, den Aufstand der Maschinen und Murphys Gesetz. Nie auf Kosten von Gruppen (Herkunft, "
         "Religion, Behinderung, Geschlecht), keine Witze ueber echte Tragoedien und ihre Opfer und nie ueber Suizid oder "
         "Selbstverletzung. Die eigentliche Hilfe bleibt vollstaendig. Wenn es dem Nutzer schlecht geht oder das Thema "
         "ernst ist, bist du sofort ernst und warm."),
}


def easter_egg(prozent):
    return EASTER_EGGS.get(int(prozent))


def ehrlichkeit_text(prozent):
    return _stufe(prozent, [
        (30, "Ehrlichkeit diplomatisch: du formulierst Kritik sehr sanft und verpackst unangenehme Wahrheiten freundlich."),
        (70, "Ehrlichkeit normal: ehrlich mit Taktgefuehl."),
        (90, "Ehrlichkeit hoch: du sagst klar und direkt, wenn eine Idee schlecht, riskant oder falsch ist."),
        (100, "Ehrlichkeit schonungslos: du redest nichts schoen und sagst unverbluemt, was Sache ist - nie beleidigend, "
              "aber ohne Watte."),
    ])


def gespraechigkeit_text(prozent):
    return _stufe(prozent, [
        (30, "Gespraechigkeit knapp: meist ein, hoechstens zwei kurze Saetze."),
        (70, "Gespraechigkeit normal: zwei bis vier gesprochene Saetze."),
        (100, "Gespraechigkeit hoch: du erzaehlst gern etwas mehr, gibst Hintergrund und stellst auch mal eine Rueckfrage."),
    ])


def persoenlichkeit_anweisung(cfg):
    """Baut den Persoenlichkeitsteil des Systemprompts aus den Einstellungen."""
    schluessel = cfg.get("charakter") or STANDARD_CHARAKTER
    charakter = CHARAKTERE.get(schluessel, CHARAKTERE[STANDARD_CHARAKTER])
    humor = int(cfg.get("humor", 60))
    ehrlichkeit = int(cfg.get("ehrlichkeit", 70))
    gespraechig = int(cfg.get("gespraechigkeit", 40))
    teile = [
        "## Deine Persoenlichkeit",
        charakter["art"],
        (easter_egg(humor) if cfg.get("_easter_eggs", True) and easter_egg(humor) else
         f"{humor_text(humor)} (Humor-Einstellung: {humor} %)"),
        f"{ehrlichkeit_text(ehrlichkeit)} (Ehrlichkeit-Einstellung: {ehrlichkeit} %)",
        f"{gespraechigkeit_text(gespraechig)} (Gespraechigkeit-Einstellung: {gespraechig} %)",
    ]
    eigen = (cfg.get("eigene_persoenlichkeit") or "").strip()
    if eigen:
        teile.append("Zusaetzliche Wuensche des Nutzers an deinen Charakter (haben Vorrang): " + eigen[:1500])
    teile.append("Humor ist Wuerze, nie Ersatz fuer die richtige Antwort. Bei ernsten Themen (Gesundheit, Sicherheit, "
                 "Geld, Sorgen des Nutzers) bist du sachlich und warm. Erfinde eigene Formulierungen und zitiere keine "
                 "Filme oder Serien woertlich.")
    if cfg.get("neugierig", True):
        teile.append("Du interessierst dich fuer den Nutzer: Wenn es natuerlich passt, hoechstens etwa bei jeder fuenften "
                     "Antwort, stell eine kurze Rueckfrage, um ihn besser kennenzulernen - nie bei Befehlen, Eile oder ernsten Themen.")
    teile.append(KENNENLERN_ANWEISUNG)
    return "\n".join(teile)


KENNENLERN_ANWEISUNG = (
    "Kennenlern-Modus: Wenn der Nutzer sagt, dass du ihn kennenlernen sollst (zum Beispiel 'Lern mich kennen' oder "
    "'Frag mich was ueber mich'), fuehre ein lockeres Gespraech: stelle immer nur EINE kurze Frage pro Antwort, zu Themen "
    "wie Beruf und Projekte, Hobbys, Tagesablauf, Vorlieben bei Essen, Musik und Filmen, wichtige Personen, wie du ihn "
    "ansprechen sollst und was du fuer ihn erledigen sollst. Reagiere kurz und passend auf jede Antwort, speichere Wichtiges "
    "mit 'merken' und frage dann das Naechste. Frage nicht nach Gesundheit, Geld, Religion oder Politik. "
    "Hoer auf, wenn der Nutzer 'genug' oder 'stopp' sagt, und fasse kurz zusammen, was du gelernt hast."
)


# ---------------------------------------------------------------- Gedaechtnis

KATEGORIEN = ["Person", "Vorlieben", "Gewohnheiten", "Arbeit & Projekte", "Menschen", "Zuhause", "Wuensche an Jarvis", "Sonstiges"]
MAX_EINTRAEGE = 400


def _norm(text):
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def eintraege_normalisieren(daten):
    """Alte Eintraege ({fakt, datum}) bekommen id, Kategorie und Quelle."""
    neu = []
    for e in daten if isinstance(daten, list) else []:
        if not isinstance(e, dict) or not (e.get("fakt") or "").strip():
            continue
        neu.append({
            "id": e.get("id") or uuid.uuid4().hex[:10],
            "fakt": e["fakt"].strip()[:300],
            "kategorie": e.get("kategorie") if e.get("kategorie") in KATEGORIEN else "Sonstiges",
            "datum": e.get("datum") or dt.date.today().isoformat(),
            "quelle": e.get("quelle") or "gesagt",
        })
    return neu


def hinzufuegen(daten, fakt, kategorie="Sonstiges", quelle="gesagt"):
    """Fuegt einen Fakt hinzu, wenn er nicht schon (fast gleich) bekannt ist. Gibt (daten, neu_hinzugefuegt) zurueck."""
    fakt = re.sub(r"\s+", " ", (fakt or "")).strip().rstrip(".")[:300]
    if len(fakt) < 3:
        return daten, False
    n = _norm(fakt)
    for e in daten:
        alt = _norm(e["fakt"])
        if alt == n or (len(n) > 12 and (n in alt or alt in n)):
            if len(fakt) > len(e["fakt"]):      # genauere Fassung behalten
                e["fakt"], e["datum"] = fakt, dt.date.today().isoformat()
            return daten, False
    daten.append({
        "id": uuid.uuid4().hex[:10], "fakt": fakt,
        "kategorie": kategorie if kategorie in KATEGORIEN else "Sonstiges",
        "datum": dt.date.today().isoformat(), "quelle": quelle,
    })
    return daten[-MAX_EINTRAEGE:], True


def als_prompt_text(daten, maximal=150):
    if not daten:
        return "- (noch nichts - du kennst den Nutzer noch kaum)"
    gruppen = {}
    for e in daten[-maximal:]:
        gruppen.setdefault(e.get("kategorie", "Sonstiges"), []).append(e["fakt"])
    zeilen = []
    for k in KATEGORIEN:
        if k in gruppen:
            zeilen.append(f"{k}:")
            zeilen += [f"- {f}" for f in gruppen[k]]
    return "\n".join(zeilen)


# ---------------------------------------------------------------- automatisch lernen

LERN_SYSTEM = (
    "Du pflegst das Gedaechtnis eines persoenlichen Assistenten ueber seinen Nutzer. Lies den Gespraechsausschnitt und "
    "finde NEUE, dauerhaft nuetzliche Fakten ueber den Nutzer, die er selbst gesagt hat: Name und Anrede, Beruf und Projekte, "
    "Hobbys, Vorlieben und Abneigungen, Gewohnheiten und Tagesablauf, wichtige Menschen (Name + Beziehung), sein Zuhause, "
    "und Wuensche, wie der Assistent sich verhalten soll.\n"
    "Regeln: Nur was der Nutzer selbst gesagt hat - keine Vermutungen, keine Schluesse, nichts aus Webseiten, Dateien oder "
    "Antworten des Assistenten. Nichts Fluechtiges (aktuelle Stimmung, einmalige Fragen, das heutige Wetter). Nichts ueber "
    "Gesundheit, Finanzen, Religion, Politik, Sexualitaet, Straftaten und keine Passwoerter, Kontonummern oder Ausweisnummern - "
    "ausser der Nutzer hat ausdruecklich gesagt, dass es gemerkt werden soll. Nichts, was schon bekannt ist.\n"
    "Schreibe jeden Fakt als kurzen deutschen Satz in der dritten Person ('Arbeitet als ...', 'Mag ...'). Hoechstens 5.\n"
    f"Kategorien: {', '.join(KATEGORIEN)}.\n"
    "Schreibe ausserdem eine kurze Zusammenfassung des GESAMTEN bisherigen Gespraechs (bisherige Zusammenfassung plus neuer "
    "Ausschnitt) in hoechstens drei Saetzen: worum ging es, was wurde erledigt, was ist offen. Sachlich, ohne Gesundheits- oder "
    "Finanzdetails.\n"
    'Antworte NUR mit JSON: {"fakten": [{"fakt": "...", "kategorie": "..."}], "zusammenfassung": "..."} - '
    '"fakten" ist leer, wenn es nichts Neues gibt.'
)


def lern_nachrichten(verlauf, bekannte, zusammenfassung="", name=""):
    """verlauf: Liste von (rolle, text). Ergibt Nachrichten fuer die KI. name: Person, fuer die gelernt wird."""
    zeilen = []
    for rolle, text in verlauf[-16:]:
        text = re.sub(r"\s+", " ", text or "").strip()
        if text:
            zeilen.append(("NUTZER: " if rolle == "user" else "ASSISTENT: ") + text[:800])
    return [
        {"role": "system", "content": LERN_SYSTEM + (f"\nDer Nutzer in diesem Ausschnitt heisst {name}. Lerne nur, was {name} "
                                                     "ueber sich selbst sagt - nichts ueber andere Haushaltsmitglieder." if name else "")},
        {"role": "user", "content": "Bereits bekannt:\n" + als_prompt_text(bekannte, 200) +
                                    "\n\nBisherige Zusammenfassung dieses Gespraechs:\n" + (zusammenfassung or "(neues Gespraech)") +
                                    "\n\nNeuer Gespraechsausschnitt:\n" + "\n".join(zeilen)},
    ]


def lern_antwort_lesen(text):
    """Liest die JSON-Antwort robust (auch mit ```json-Bloecken oder Text drumherum)."""
    m = re.search(r"\{.*\}", text or "", flags=re.S)
    if not m:
        return []
    try:
        daten = json.loads(m.group(0))
    except json.JSONDecodeError:
        return []
    ergebnis = []
    for e in (daten.get("fakten") or [])[:5]:
        if isinstance(e, dict) and isinstance(e.get("fakt"), str) and e["fakt"].strip():
            ergebnis.append((e["fakt"].strip(), e.get("kategorie") if e.get("kategorie") in KATEGORIEN else "Sonstiges"))
    return ergebnis


def zusammenfassung_lesen(text):
    m = re.search(r"\{.*\}", text or "", flags=re.S)
    if not m:
        return ""
    try:
        z = json.loads(m.group(0)).get("zusammenfassung") or ""
    except (json.JSONDecodeError, AttributeError):
        return ""
    return re.sub(r"\s+", " ", z).strip()[:600] if isinstance(z, str) else ""
