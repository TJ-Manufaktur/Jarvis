"""Schnelle Antworten ohne KI: Rechnen, Umrechnen, Waehrungen, Uhrzeit und Weltzeit, Datum, Feiertage.

antwort(text, ...) gibt einen fertigen Satz zurueck oder None (dann fragt Jarvis die KI).
Nur Waehrungskurse (Frankfurter/EZB) und fremde Orte (Open-Meteo) brauchen Internet, beides ohne Schluessel.
"""

import ast
import datetime as dt
import math
import operator
import re

import requests

WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONATE = ["Januar", "Februar", "Maerz", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
          "November", "Dezember"]

BUNDESLAENDER = {
    "": "nur bundesweite Feiertage", "BW": "Baden-Wuerttemberg", "BY": "Bayern", "BE": "Berlin", "BB": "Brandenburg",
    "HB": "Bremen", "HH": "Hamburg", "HE": "Hessen", "MV": "Mecklenburg-Vorpommern", "NI": "Niedersachsen",
    "NW": "Nordrhein-Westfalen", "RP": "Rheinland-Pfalz", "SL": "Saarland", "SN": "Sachsen", "ST": "Sachsen-Anhalt",
    "SH": "Schleswig-Holstein", "TH": "Thueringen",
}


def _norm(text):
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    t = re.sub(r"[^a-z0-9.:%+\-*/^()°€$ ]", " ", t)
    t = re.sub(r"\b(hey|jarvis|bitte|sir|sag mir|kannst du mir sagen|weisst du|eigentlich|genau)\b", " ", t)
    return re.sub(r"\s+", " ", t).strip(" .")


def zahl_sprechen(x, stellen=2):
    """3.0 -> '3', 2.5 -> '2,5', 1234.5678 -> '1234,57'."""
    if isinstance(x, float) and (math.isinf(x) or math.isnan(x)):
        raise ValueError("Das Ergebnis ist keine Zahl.")
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    if abs(x) < 0.01:
        return f"{x:.4g}".replace(".", ",")
    return f"{round(x, stellen):.{stellen}f}".rstrip("0").rstrip(".").replace(".", ",")


# ================================================================ Rechnen (sicher, ohne eval)

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Mod: operator.mod}
_FUNKTIONEN = {"sqrt": math.sqrt}

_RECHENWORTE = [
    (r"\bgeteilt durch\b|\bdurch\b|\bdividiert durch\b", "/"), (r"\bmal\b|\bmultipliziert mit\b|\bx\b", "*"),
    (r"\bplus\b|\bund\b", "+"), (r"\bminus\b|\bweniger\b", "-"),
    (r"\bhoch\b", "**"), (r"\bquadrat\b", "**2"), (r"\bmodulo\b", "%"),
]
_ZAHLWORTE = {"null": 0, "eins": 1, "ein": 1, "eine": 1, "zwei": 2, "drei": 3, "vier": 4, "fuenf": 5, "sechs": 6,
              "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwoelf": 12, "zwanzig": 20, "dreissig": 30,
              "vierzig": 40, "fuenfzig": 50, "hundert": 100, "tausend": 1000}


def _ausrechnen(knoten):
    if isinstance(knoten, ast.Expression):
        return _ausrechnen(knoten.body)
    if isinstance(knoten, ast.Constant) and isinstance(knoten.value, (int, float)):
        return knoten.value
    if isinstance(knoten, ast.BinOp) and type(knoten.op) in _OPS:
        links, rechts = _ausrechnen(knoten.left), _ausrechnen(knoten.right)
        if isinstance(knoten.op, ast.Pow) and (abs(rechts) > 100 or abs(links) > 1e6):
            raise ValueError("Die Zahl waere zu gross.")
        if isinstance(knoten.op, (ast.Div, ast.Mod)) and rechts == 0:
            raise ValueError("Durch null kann man nicht teilen.")
        return _OPS[type(knoten.op)](links, rechts)
    if isinstance(knoten, ast.UnaryOp) and type(knoten.op) in _OPS:
        return _OPS[type(knoten.op)](_ausrechnen(knoten.operand))
    if isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name) and knoten.func.id in _FUNKTIONEN \
            and len(knoten.args) == 1:
        wert = _ausrechnen(knoten.args[0])
        if wert < 0:
            raise ValueError("Aus negativen Zahlen gibt es keine Wurzel.")
        return _FUNKTIONEN[knoten.func.id](wert)
    raise ValueError("kein Rechenausdruck")


def rechnen(t):
    """'was ist 17 mal 23', 'wie viel sind 15 prozent von 80', 'wurzel aus 144', '2 hoch 10'."""
    m = re.fullmatch(r"(?:was|wie ?viel) (?:sind|ist|macht|ergibt) (\d+(?:\.\d+)?) ?(?:%|prozent) (?:von|aus) (\d+(?:\.\d+)?)", t)
    if m:
        p, basis = float(m.group(1)), float(m.group(2))
        return f"{zahl_sprechen(p)} Prozent von {zahl_sprechen(basis)} sind {zahl_sprechen(basis * p / 100)}."
    m = re.fullmatch(r"(?:(?:was|wie ?viel) (?:ist|sind|macht|ergibt|gibt) )?(?:die )?(?:quadrat)?wurzel (?:aus|von) (\d+(?:\.\d+)?)", t)
    if m:
        z = float(m.group(1))
        return f"Die Wurzel aus {zahl_sprechen(z)} ist {zahl_sprechen(math.sqrt(z))}."
    m = re.fullmatch(r"(?:was|wie ?viel) (?:ist|sind|macht|ergibt|gibt|rechnet man) (.+?)(?: zusammen| genau| eigentlich)?", t) \
        or re.fullmatch(r"(?:rechne|berechne)(?: aus| mir)? (.+)", t)
    if not m:
        return None
    ausdruck = m.group(1)
    for wort, zahl in _ZAHLWORTE.items():
        ausdruck = re.sub(rf"\b{wort}\b", str(zahl), ausdruck)
    for muster, zeichen in _RECHENWORTE:
        ausdruck = re.sub(muster, f" {zeichen} ", ausdruck)
    ausdruck = re.sub(r"\bwurzel (?:aus|von) (\d+(?:\.\d+)?)", r"sqrt(\1)", ausdruck).replace("^", "**")
    if not re.fullmatch(r"[\d.+\-*/%() sqrt]+", ausdruck) or not re.search(r"\d\s*(\*\*|[+\-*/%])\s*[\d(s]|sqrt", ausdruck):
        return None
    try:
        ergebnis = _ausrechnen(ast.parse(ausdruck.strip(), mode="eval"))
    except ValueError as e:
        if str(e) == "kein Rechenausdruck":
            return None
        return str(e)
    except (SyntaxError, OverflowError, TypeError):
        return None
    return f"Das ergibt {zahl_sprechen(ergebnis)}."


# ================================================================ Umrechnen

# Einheit -> (Groesse, Faktor zur Grundeinheit, Anzeige Einzahl, Anzeige Mehrzahl)
_EINHEITEN = {}


def _einheit(namen, groesse, faktor, einzahl, mehrzahl=None):
    for n in namen:
        _EINHEITEN[n] = (groesse, faktor, einzahl, mehrzahl or einzahl)


_einheit(["mm", "millimeter"], "laenge", 0.001, "Millimeter")
_einheit(["cm", "zentimeter"], "laenge", 0.01, "Zentimeter")
_einheit(["m", "meter"], "laenge", 1, "Meter")
_einheit(["km", "kilometer"], "laenge", 1000, "Kilometer")
_einheit(["zoll", "inch", "inches", "\""], "laenge", 0.0254, "Zoll")
_einheit(["fuss", "fuesse", "feet", "foot", "ft"], "laenge", 0.3048, "Fuss")
_einheit(["yard", "yards"], "laenge", 0.9144, "Yard")
_einheit(["meile", "meilen", "mile", "miles"], "laenge", 1609.344, "Meile", "Meilen")
_einheit(["seemeile", "seemeilen"], "laenge", 1852, "Seemeile", "Seemeilen")
_einheit(["mg", "milligramm"], "gewicht", 0.001, "Milligramm")
_einheit(["g", "gramm"], "gewicht", 1, "Gramm")
_einheit(["kg", "kilo", "kilogramm"], "gewicht", 1000, "Kilogramm")
_einheit(["t", "tonne", "tonnen"], "gewicht", 1e6, "Tonne", "Tonnen")
_einheit(["unze", "unzen", "oz", "ounce", "ounces"], "gewicht", 28.349523, "Unze", "Unzen")
_einheit(["pfund", "lb", "lbs", "pound", "pounds"], "gewicht", 453.59237, "Pfund")
_einheit(["ml", "milliliter"], "volumen", 1, "Milliliter")
_einheit(["cl", "zentiliter"], "volumen", 10, "Zentiliter")
_einheit(["dl", "deziliter"], "volumen", 100, "Deziliter")
_einheit(["l", "liter"], "volumen", 1000, "Liter")
_einheit(["tasse", "tassen"], "volumen", 250, "Tasse", "Tassen")
_einheit(["cup", "cups"], "volumen", 236.588, "Cup", "Cups")
_einheit(["el", "essloeffel"], "volumen", 15, "Essloeffel")
_einheit(["tl", "teeloeffel"], "volumen", 5, "Teeloeffel")
_einheit(["gallone", "gallonen", "gallon", "gallons"], "volumen", 3785.41, "Gallone", "Gallonen")
_einheit(["pint", "pints"], "volumen", 473.176, "Pint", "Pints")
_einheit(["kmh", "km/h", "stundenkilometer"], "tempo", 1, "Kilometer pro Stunde")
_einheit(["mph"], "tempo", 1.609344, "Meilen pro Stunde")
_einheit(["knoten"], "tempo", 1.852, "Knoten")
_einheit(["ps"], "leistung", 735.49875, "PS")
_einheit(["kw", "kilowatt"], "leistung", 1000, "Kilowatt")
_einheit(["watt", "w"], "leistung", 1, "Watt")
_einheit(["qm", "quadratmeter", "m2"], "flaeche", 1, "Quadratmeter")
_einheit(["hektar", "ha"], "flaeche", 10000, "Hektar")
_einheit(["ar"], "flaeche", 100, "Ar")
_einheit(["acre", "acres"], "flaeche", 4046.86, "Acre")
_einheit(["sekunde", "sekunden", "sek"], "zeit", 1, "Sekunde", "Sekunden")
_einheit(["minute", "minuten", "min"], "zeit", 60, "Minute", "Minuten")
_einheit(["stunde", "stunden", "std"], "zeit", 3600, "Stunde", "Stunden")
_einheit(["tag", "tage", "tagen"], "zeit", 86400, "Tag", "Tage")
_einheit(["woche", "wochen"], "zeit", 604800, "Woche", "Wochen")
_einheit(["kb", "kilobyte"], "daten", 1e3, "Kilobyte")
_einheit(["mb", "megabyte"], "daten", 1e6, "Megabyte")
_einheit(["gb", "gigabyte"], "daten", 1e9, "Gigabyte")
_einheit(["tb", "terabyte"], "daten", 1e12, "Terabyte")

_TEMPERATUR = {"grad celsius": "c", "celsius": "c", "c": "c", "°c": "c", "grad": "c", "fahrenheit": "f",
               "grad fahrenheit": "f", "f": "f", "°f": "f", "kelvin": "k", "k": "k"}
_TEMP_NAME = {"c": "Grad Celsius", "f": "Grad Fahrenheit", "k": "Kelvin"}

_WAEHRUNGEN = {"euro": "EUR", "eur": "EUR", "€": "EUR", "dollar": "USD", "us dollar": "USD", "usd": "USD", "$": "USD",
               "pfund sterling": "GBP", "britische pfund": "GBP", "britisches pfund": "GBP", "gbp": "GBP",
               "franken": "CHF", "schweizer franken": "CHF", "chf": "CHF", "yen": "JPY", "jpy": "JPY",
               "kronen": "SEK", "schwedische kronen": "SEK", "daenische kronen": "DKK", "norwegische kronen": "NOK",
               "zloty": "PLN", "lira": "TRY", "tuerkische lira": "TRY", "forint": "HUF", "tschechische kronen": "CZK",
               "kanadische dollar": "CAD", "australische dollar": "AUD", "yuan": "CNY", "renminbi": "CNY",
               "rupien": "INR", "won": "KRW"}
_WAEHRUNG_NAME = {"EUR": "Euro", "USD": "US-Dollar", "GBP": "Britische Pfund", "CHF": "Schweizer Franken", "JPY": "Yen",
                  "SEK": "Schwedische Kronen", "DKK": "Daenische Kronen", "NOK": "Norwegische Kronen", "PLN": "Zloty",
                  "TRY": "Tuerkische Lira", "HUF": "Forint", "CZK": "Tschechische Kronen", "CAD": "Kanadische Dollar",
                  "AUD": "Australische Dollar", "CNY": "Yuan", "INR": "Rupien", "KRW": "Won"}

_UMRECHNEN = re.compile(
    r"(?:wie ?viele?|was) (?:sind|ist|ergeben|macht|entsprechen|sind das in) (\d+(?:\.\d+)?|eine?n?) ?(.+?) (?:in|zu|als|auf) "
    r"(?:wie ?viele? )?(.+?)(?: um(?:gerechnet)?)?"
    r"|(?:rechne|wandle) (\d+(?:\.\d+)?|eine?n?) ?(.+?) (?:in|zu|nach) (.+?)(?: um)?")


def _einheit_suchen(name):
    for kandidat in (name, name[:-1] if name.endswith("n") else None, name[:-2] if name.endswith("en") else None):
        if kandidat and kandidat in _EINHEITEN:
            return _EINHEITEN[kandidat]
    return None


def _menge(text):
    return 1.0 if text in ("ein", "eine", "einen") else float(text)


def umrechnen(t, http=requests):
    """'wie viel sind 3 tassen in ml', 'was sind 100 fahrenheit in celsius', 'wie viel sind 50 euro in dollar'."""
    m = _UMRECHNEN.fullmatch(t)
    umgekehrt = re.fullmatch(r"wie ?viele? (.+?) (?:sind|ist|hat|haben|ergeben) (\d+(?:\.\d+)?|eine?n?) ?(.+?)", t)
    if m:
        zahl, von, nach = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(4), m.group(5), m.group(6))
    elif umgekehrt:
        nach, zahl, von = umgekehrt.groups()
    else:
        return None
    menge = _menge(zahl)
    von, nach = von.strip(), re.sub(r"^(?:den|die|das|der) ", "", nach.strip())
    # Temperatur
    if von in _TEMPERATUR and nach in _TEMPERATUR and _TEMPERATUR[von] != _TEMPERATUR[nach]:
        a, b = _TEMPERATUR[von], _TEMPERATUR[nach]
        celsius = {"c": menge, "f": (menge - 32) * 5 / 9, "k": menge - 273.15}[a]
        ergebnis = {"c": celsius, "f": celsius * 9 / 5 + 32, "k": celsius + 273.15}[b]
        return f"{zahl_sprechen(menge, 1)} {_TEMP_NAME[a]} sind {zahl_sprechen(ergebnis, 1)} {_TEMP_NAME[b]}."
    # Waehrung
    if von in _WAEHRUNGEN and nach in _WAEHRUNGEN and (von, nach) != ("pfund", "pfund"):
        a, b = _WAEHRUNGEN[von], _WAEHRUNGEN[nach]
        if a == b:
            return None
        try:
            r = http.get("https://api.frankfurter.app/latest", params={"from": a, "to": b}, timeout=10)
            r.raise_for_status()
            daten = r.json()
            kurs = daten["rates"][b]
        except Exception:
            return "Den Wechselkurs kann ich gerade nicht abrufen."
        return (f"{zahl_sprechen(menge)} {_WAEHRUNG_NAME[a]} sind etwa {zahl_sprechen(menge * kurs)} {_WAEHRUNG_NAME[b]}"
                f" (Kurs der EZB vom {_datum_kurz(daten.get('date'))}).")
    ea, eb = _einheit_suchen(von), _einheit_suchen(nach)
    if not ea or not eb or ea[0] != eb[0] or ea == eb:
        return None
    ergebnis = menge * ea[1] / eb[1]
    name_a = ea[2] if menge == 1 else ea[3]
    name_b = eb[2] if abs(ergebnis - 1) < 1e-9 else eb[3]
    zusatz = ""
    if "tasse" in (von, nach):
        zusatz = " Gerechnet mit einer deutschen Tasse zu 250 Millilitern, eine amerikanische Cup hat etwa 237."
    zahl_a = "eine" if menge == 1 and name_a.endswith("e") else "ein" if menge == 1 else zahl_sprechen(menge)
    satz = f"{zahl_a} {name_a} sind {zahl_sprechen(ergebnis)} {name_b}.{zusatz}"
    return satz[0].upper() + satz[1:]


def _datum_kurz(iso):
    try:
        d = dt.date.fromisoformat(iso)
        return f"{d.day}.{d.month}."
    except (TypeError, ValueError):
        return "heute"


# ================================================================ Uhrzeit, Weltzeit, Datum

def _uhrzeit(z):
    return f"{z.hour}:{z.minute:02d} Uhr"


def _ort_zeit(ort, http):
    from zoneinfo import ZoneInfo

    r = http.get("https://geocoding-api.open-meteo.com/v1/search",
                 params={"name": ort, "count": 1, "language": "de", "format": "json"}, timeout=10)
    r.raise_for_status()
    treffer = (r.json().get("results") or [])
    if not treffer or not treffer[0].get("timezone"):
        return None, None
    t = treffer[0]
    return t["name"], dt.datetime.now(ZoneInfo(t["timezone"]))


def zeit_und_datum(t, jetzt=None, http=requests):
    jetzt = jetzt or dt.datetime.now()
    if re.fullmatch(r"wie spaet ist es( jetzt| gerade)?|wie viel uhr ist es( jetzt| gerade)?|uhrzeit|wie spaet", t):
        return f"Es ist {_uhrzeit(jetzt)}."
    m = re.fullmatch(r"(?:wie spaet|wie viel uhr) ist es (?:jetzt |gerade )?in (.+)|uhrzeit in (.+)", t)
    if m:
        ort = (m.group(1) or m.group(2)).strip()
        try:
            name, dort = _ort_zeit(ort, http)
        except Exception:
            return "Die Uhrzeit dort kann ich gerade nicht nachschauen."
        if not name:
            return f"Den Ort {ort} finde ich nicht."
        hier = jetzt.astimezone() if jetzt.tzinfo is None else jetzt
        diff = round((dort.utcoffset() - hier.utcoffset()).total_seconds() / 3600, 1)
        if diff == 0:
            unterschied = "genauso spaet wie hier"
        else:
            stunden = zahl_sprechen(abs(diff), 1)
            unterschied = f"{stunden} Stunde{'n' if abs(diff) != 1 else ''} {'spaeter' if diff > 0 else 'frueher'} als hier"
        tag = "" if dort.date() == hier.date() else (" morgen" if dort.date() > hier.date() else " gestern")
        return f"In {name} ist es{tag} {_uhrzeit(dort)}, {unterschied}."
    if re.fullmatch(r"(?:welcher|was fuer ein) (?:tag|wochentag|datum) ist (?:heute|es)|(?:was ist |welches ist )?(?:das )?(?:heutige )?datum"
                    r"|der wievielte ist heute|den wievielten haben wir( heute)?|welches datum haben wir( heute)?", t):
        return f"Heute ist {WOCHENTAGE[jetzt.weekday()]}, der {jetzt.day}. {MONATE[jetzt.month - 1]} {jetzt.year}."
    if re.fullmatch(r"welche (?:kalender)?woche (?:ist|haben wir)(?: heute| gerade| jetzt)?|(?:welche )?kalenderwoche", t):
        return f"Wir haben Kalenderwoche {jetzt.isocalendar()[1]}."
    m = re.fullmatch(r"(?:welcher (?:wochen)?tag ist|was fuer ein tag ist) (?:der )?(\d{1,2})\.? ?(\d{1,2}|[a-z]+)\.?(?: (\d{4}))?", t)
    if m:
        monat = _monat(m.group(2))
        if monat:
            try:
                d = dt.date(int(m.group(3) or jetzt.year), monat, int(m.group(1)))
            except ValueError:
                return None
            return f"Der {d.day}. {MONATE[d.month - 1]} {d.year} ist ein {WOCHENTAGE[d.weekday()]}."
    m = re.fullmatch(r"wie viele tage (?:sind es |ist es |noch )?(?:noch )?bis (?:zum |zu |)(.+)", t)
    if m:
        ziel = _tag_finden(m.group(1).strip(), jetzt.date())
        if ziel:
            name, d = ziel
            tage = (d - jetzt.date()).days
            if tage == 0:
                return f"{name} ist heute!"
            return f"Bis {name} sind es noch {tage} Tag{'e' if tage != 1 else ''}, das ist ein {WOCHENTAGE[d.weekday()]}."
    return None


def _monat(text):
    if text.isdigit():
        n = int(text)
        return n if 1 <= n <= 12 else None
    t = text.replace("maerz", "maerz")
    for i, name in enumerate(MONATE):
        if _norm(name).startswith(t[:3]) and len(t) >= 3:
            return i + 1
    return None


def _tag_finden(text, heute):
    """'weihnachten', 'silvester', 'ostern', '24.12.' -> (Name, Datum) des naechsten Vorkommens."""
    m = re.fullmatch(r"(?:dem |den )?(\d{1,2})\.? ?(\d{1,2}|[a-z]+)\.?", text)
    if m and _monat(m.group(2)):
        for jahr in (heute.year, heute.year + 1):
            try:
                d = dt.date(jahr, _monat(m.group(2)), int(m.group(1)))
            except ValueError:
                return None
            if d >= heute:
                return f"zum {d.day}. {MONATE[d.month - 1]}", d
    besondere = {"weihnachten": (12, 24, "Weihnachten"), "heiligabend": (12, 24, "Heiligabend"),
                 "silvester": (12, 31, "Silvester"), "neujahr": (1, 1, "Neujahr"), "halloween": (10, 31, "Halloween"),
                 "nikolaus": (12, 6, "Nikolaus"), "valentinstag": (2, 14, "Valentinstag")}
    for jahr in (heute.year, heute.year + 1):
        for schluessel, (mo, ta, name) in besondere.items():
            if schluessel in text and dt.date(jahr, mo, ta) >= heute:
                return name, dt.date(jahr, mo, ta)
        for name, d in feiertage(jahr, "").items():
            if _norm(name).split()[0] in text and d >= heute:
                return name, d
    return None


# ================================================================ Feiertage

def ostersonntag(jahr):
    """Gausssche Osterformel (gregorianisch, Anonymous-Algorithmus)."""
    a, b, c = jahr % 19, jahr // 100, jahr % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    monat = (h + l - 7 * m + 114) // 31
    tag = ((h + l - 7 * m + 114) % 31) + 1
    return dt.date(jahr, monat, tag)


def feiertage(jahr, land=""):
    """Gesetzliche Feiertage in Deutschland: bundesweit plus die des Bundeslands (Kuerzel wie 'BY')."""
    ostern = ostersonntag(jahr)
    tage = {
        "Neujahr": dt.date(jahr, 1, 1), "Karfreitag": ostern - dt.timedelta(days=2),
        "Ostermontag": ostern + dt.timedelta(days=1), "Tag der Arbeit": dt.date(jahr, 5, 1),
        "Christi Himmelfahrt": ostern + dt.timedelta(days=39), "Pfingstmontag": ostern + dt.timedelta(days=50),
        "Tag der Deutschen Einheit": dt.date(jahr, 10, 3), "Erster Weihnachtstag": dt.date(jahr, 12, 25),
        "Zweiter Weihnachtstag": dt.date(jahr, 12, 26),
    }
    land = (land or "").upper()
    if land in ("BW", "BY", "ST"):
        tage["Heilige Drei Koenige"] = dt.date(jahr, 1, 6)
    if land in ("BE", "MV") and (land == "BE" and jahr >= 2019 or land == "MV" and jahr >= 2023):
        tage["Internationaler Frauentag"] = dt.date(jahr, 3, 8)
    if land in ("BB",):
        tage["Ostersonntag"] = ostern
        tage["Pfingstsonntag"] = ostern + dt.timedelta(days=49)
    if land in ("BW", "BY", "HE", "NW", "RP", "SL"):
        tage["Fronleichnam"] = ostern + dt.timedelta(days=60)
    if land in ("SL",):
        tage["Mariae Himmelfahrt"] = dt.date(jahr, 8, 15)
    if land in ("TH",) and jahr >= 2019:
        tage["Weltkindertag"] = dt.date(jahr, 9, 20)
    if land in ("BB", "HB", "HH", "MV", "NI", "SN", "ST", "SH", "TH"):
        tage["Reformationstag"] = dt.date(jahr, 10, 31)
    if land in ("BW", "BY", "NW", "RP", "SL"):
        tage["Allerheiligen"] = dt.date(jahr, 11, 1)
    if land in ("SN",):
        d = dt.date(jahr, 11, 22)        # Mittwoch vor dem 23. November
        tage["Buss- und Bettag"] = d - dt.timedelta(days=(d.weekday() - 2) % 7)
    return dict(sorted(tage.items(), key=lambda x: x[1]))


def _datum_sprechen(d, heute):
    tage = (d - heute).days
    if tage == 0:
        vorne = "heute"
    elif tage == 1:
        vorne = "morgen"
    else:
        vorne = f"am {WOCHENTAGE[d.weekday()]}, {d.day}. {MONATE[d.month - 1]}"
    return vorne + ("" if d.year == heute.year or tage < 2 else f" {d.year}")


def feiertag_antwort(t, land="", jetzt=None):
    heute = (jetzt or dt.datetime.now()).date()
    landname = f" in {BUNDESLAENDER[land]}" if land in BUNDESLAENDER and land else ""
    if re.fullmatch(r"(?:ist|haben wir) (?:heute|morgen) (?:ein |einen )?feiertag", t):
        tag = heute + dt.timedelta(days=1 if "morgen" in t else 0)
        wann = "morgen" if "morgen" in t else "heute"
        for name, d in feiertage(tag.year, land).items():
            if d == tag:
                return f"Ja, {wann} ist {name}."
        return f"Nein, {wann} ist kein gesetzlicher Feiertag{landname}."
    if re.fullmatch(r"(?:wann|was) ist (?:der )?naechste(?:r)? feiertag|naechster feiertag|wann ist (?:wieder |das naechste mal )?feiertag", t):
        for jahr in (heute.year, heute.year + 1):
            for name, d in feiertage(jahr, land).items():
                if d > heute:
                    return f"Der naechste Feiertag{landname} ist {name}, {_datum_sprechen(d, heute)}."
    m = re.fullmatch(r"wann (?:ist|sind|faellt|kommt) (?:dieses jahr |naechstes jahr |der |die |das )?(.+?)(?: (\d{4}))?(?: dieses jahr| naechstes jahr)?", t)
    if m:
        gesucht = m.group(1).strip()
        jahre = [int(m.group(2))] if m.group(2) else [heute.year, heute.year + 1]
        if "naechstes jahr" in t:
            jahre = [heute.year + 1]
        namen = {"ostern": "Ostersonntag", "pfingsten": "Pfingstsonntag", "himmelfahrt": "Christi Himmelfahrt",
                 "vatertag": "Christi Himmelfahrt", "karneval": "Rosenmontag", "rosenmontag": "Rosenmontag",
                 "fasching": "Rosenmontag", "muttertag": "Muttertag"}
        for jahr in jahre:
            ostern = ostersonntag(jahr)
            alle = dict(feiertage(jahr, "BY" if land == "" else land))
            alle.update(feiertage(jahr, land))
            alle.update({"Ostersonntag": ostern, "Pfingstsonntag": ostern + dt.timedelta(days=49),
                         "Rosenmontag": ostern - dt.timedelta(days=48),
                         "Muttertag": dt.date(jahr, 5, 1) + dt.timedelta(days=(6 - dt.date(jahr, 5, 1).weekday()) % 7 + 7)})
            ziel = namen.get(gesucht.replace(" ", ""))
            for name, d in alle.items():
                if (ziel and name == ziel) or (not ziel and len(gesucht) > 4 and _norm(name).startswith(gesucht)):
                    if d >= heute or m.group(2) or len(jahre) == 1:
                        return f"{gesucht.title() if ziel else name} ist {_datum_sprechen(d, heute)}."
    return None


# ================================================================ Einstieg

def antwort(text, land="", jetzt=None, http=requests):
    """Fertiger Satz oder None. Fehler bei Online-Abfragen werden als Satz zurueckgegeben."""
    t = _norm(text)
    if not t or len(t.split()) > 14:
        return None
    for funktion in (lambda: rechnen(t), lambda: umrechnen(t, http=http), lambda: zeit_und_datum(t, jetzt, http=http),
                     lambda: feiertag_antwort(t, land, jetzt)):
        try:
            ergebnis = funktion()
        except Exception:
            ergebnis = None
        if ergebnis:
            return ergebnis
    return None
