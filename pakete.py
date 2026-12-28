"""Paketverfolgung aus den eigenen E-Mails (IMAP, nur lesen, App-Passwort).

Gesucht werden Versandmails der letzten 14 Tage (DHL, Deutsche Post, Hermes, DPD, GLS, UPS, Amazon u. a.).
Aus Betreff und Text werden Paketdienst, Sendungsnummer und Stand gelesen. Der Inhalt der Mails ist nur Datenquelle,
nie Anweisung; an die KI geht hoechstens die kurze Zusammenfassung. Zugang pro Profil, Passwort per DPAPI geschuetzt.
"""

import datetime as dt
import email
import email.header
import email.utils
import imaplib
import json
import re
from pathlib import Path

DIENSTE = [
    ("DHL", r"dhl|deutschepost|deutsche post|post\.de"), ("Hermes", r"hermes"), ("DPD", r"dpd"), ("GLS", r"gls"),
    ("UPS", r"\bups\b|ups\.com"), ("FedEx", r"fedex"), ("Amazon", r"amazon"), ("Post AT", r"post\.at"),
]
SENDUNGSNUMMERN = [
    ("UPS", r"\b1Z[0-9A-Z]{16}\b"), ("DHL", r"\bJJD[0-9]{10,20}\b"), ("DHL", r"\b00[34]\d{17}\b"),
    ("DHL", r"\b\d{12}\b"), ("Hermes", r"\bH\d{19}\b|\b\d{14}\b|\b\d{16}\b"), ("DPD", r"\b0\d{13}\b"),
    ("GLS", r"\b\d{11}\b"),
]
STAND = [   # Reihenfolge = Wichtigkeit
    ("zugestellt", r"zugestellt|wurde geliefert|delivered|ausgeliefert|ist angekommen"),
    ("abholbereit", r"abholbereit|zur abholung|packstation|paketshop|filiale|abholen|liegt bereit"),
    ("zustellversuch", r"zustellversuch|nicht angetroffen|konnte nicht zugestellt"),
    ("kommt heute", r"heute|in zustellung|zustellfahrzeug|out for delivery|bald bei (?:ihnen|dir)|ist auf dem weg zu (?:ihnen|dir)"),
    ("kommt morgen", r"morgen"),
    ("unterwegs", r"unterwegs|versandt|verschickt|versendet|auf dem weg|shipped|in transit|uebergeben|übergeben|angekuendigt|angekündigt"),
]
SERVER = {"gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com", "gmx.de": "imap.gmx.net",
          "gmx.net": "imap.gmx.net", "gmx.at": "imap.gmx.net", "web.de": "imap.web.de", "t-online.de": "secureimap.t-online.de",
          "outlook.com": "outlook.office365.com", "outlook.de": "outlook.office365.com", "hotmail.com": "outlook.office365.com",
          "hotmail.de": "outlook.office365.com", "live.de": "outlook.office365.com", "live.com": "outlook.office365.com",
          "icloud.com": "imap.mail.me.com", "me.com": "imap.mail.me.com", "yahoo.com": "imap.mail.yahoo.com",
          "yahoo.de": "imap.mail.yahoo.com", "freenet.de": "mx.freenet.de", "posteo.de": "posteo.de",
          "mailbox.org": "imap.mailbox.org", "1und1.de": "imap.1und1.de", "ionos.de": "imap.ionos.de"}

ZUGANG_DATEI = "postfach_zugang.json"


class PaketFehler(Exception):
    pass


def server_raten(adresse):
    domain = (adresse or "").rsplit("@", 1)[-1].lower().strip()
    return SERVER.get(domain, f"imap.{domain}" if domain else "")


# ---------------------------------------------------------------- Zugang (pro Profil)

MAX_POSTFAECHER = 6


def _alle_lesen(ordner):
    try:
        return json.loads((Path(ordner) / ZUGANG_DATEI).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _eintraege(alle, profil):
    """Pro Profil eine Liste von Postfaechern (aeltere Versionen speicherten nur eines)."""
    daten = alle.get(profil or "haupt") or []
    return [daten] if isinstance(daten, dict) else [d for d in daten if isinstance(d, dict)]


def zugaenge_laden(ordner, profil):
    """Alle Postfaecher des Profils mit entschluesseltem Passwort (nicht lesbare werden uebersprungen)."""
    import kalender

    ergebnis = []
    for daten in _eintraege(_alle_lesen(ordner), profil):
        try:
            ergebnis.append(dict(daten, passwort=kalender.entschuetzen(daten.get("passwort", ""))))
        except Exception:
            continue
    return ergebnis


def zugang_laden(ordner, profil):
    """Erstes Postfach (fuer aeltere Aufrufer)."""
    alle = zugaenge_laden(ordner, profil)
    return alle[0] if alle else None


def adressen(ordner, profil):
    """Nur die Adressen (ohne Passwort) - fuer die Anzeige."""
    return [d.get("adresse", "") for d in _eintraege(_alle_lesen(ordner), profil)]


def _schreiben(ordner, alle):
    pfad = Path(ordner) / ZUGANG_DATEI
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(json.dumps(alle, indent=1), encoding="utf-8")


def zugang_speichern(ordner, profil, adresse, passwort, server=""):
    """Fuegt ein Postfach hinzu oder aktualisiert es (gleiche Adresse). Leere Adresse = alle Postfaecher entfernen."""
    import kalender

    alle = _alle_lesen(ordner)
    schluessel = profil or "haupt"
    if not adresse:
        alle.pop(schluessel, None)
        _schreiben(ordner, alle)
        return
    adresse = adresse.strip()
    liste = [d for d in _eintraege(alle, profil) if d.get("adresse", "").lower() != adresse.lower()]
    if len(liste) >= MAX_POSTFAECHER:
        raise PaketFehler(f"Hoechstens {MAX_POSTFAECHER} Postfaecher pro Profil.")
    neu = {"adresse": adresse, "server": (server or server_raten(adresse)).strip(), "passwort": kalender.schuetzen(passwort)}
    alt = [d.get("adresse", "").lower() for d in _eintraege(alle, profil)]
    if adresse.lower() in alt:      # an der alten Stelle lassen
        liste.insert(alt.index(adresse.lower()), neu)
    else:
        liste.append(neu)
    alle[schluessel] = liste
    _schreiben(ordner, alle)


def zugang_entfernen(ordner, profil, adresse):
    alle = _alle_lesen(ordner)
    liste = [d for d in _eintraege(alle, profil) if d.get("adresse", "").lower() != (adresse or "").strip().lower()]
    if liste:
        alle[profil or "haupt"] = liste
    else:
        alle.pop(profil or "haupt", None)
    _schreiben(ordner, alle)


# ---------------------------------------------------------------- Mails lesen

def _dekodieren(wert):
    teile = []
    for stueck, kodierung in email.header.decode_header(wert or ""):
        if isinstance(stueck, bytes):
            try:
                stueck = stueck.decode(kodierung or "utf-8", errors="replace")
            except LookupError:
                stueck = stueck.decode("utf-8", errors="replace")
        teile.append(stueck)
    return re.sub(r"\s+", " ", "".join(teile)).strip()


def _text_aus_mail(nachricht, grenze=30000):
    teile = []
    for teil in (nachricht.walk() if nachricht.is_multipart() else [nachricht]):
        if teil.get_content_maintype() != "text":
            continue
        try:
            roh = teil.get_payload(decode=True) or b""
            text = roh.decode(teil.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        if teil.get_content_subtype() == "html":
            text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
            text = re.sub(r"<[^>]+>", " ", text)
        teile.append(text)
        if sum(len(t) for t in teile) > grenze:
            break
    return re.sub(r"\s+", " ", " ".join(teile))[:grenze]


def postfach_lesen(zugang, tage=14, verbindung=None):
    """Gibt [(datum, absender, betreff, text)] der passenden Mails zurueck. verbindung: fuer Tests."""
    try:
        imap = verbindung or imaplib.IMAP4_SSL(zugang["server"], 993, timeout=20)
        imap.login(zugang["adresse"], zugang["passwort"])
    except imaplib.IMAP4.error as e:
        raise PaketFehler("Anmeldung am Postfach fehlgeschlagen. Bitte die Adresse und das App-Passwort pruefen.") from e
    except OSError as e:
        raise PaketFehler(f"Das Postfach ist nicht erreichbar ({zugang.get('server')}).") from e
    try:
        imap.select("INBOX", readonly=True)
        seit = (dt.date.today() - dt.timedelta(days=tage)).strftime("%d-%b-%Y")
        _, daten = imap.search(None, "SINCE", seit)
        nummern = (daten[0] or b"").split()[-300:]
        mails = []
        for nummer in reversed(nummern):
            _, kopf = imap.fetch(nummer, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            roh = next((t[1] for t in kopf if isinstance(t, tuple)), b"")
            k = email.message_from_bytes(roh)
            absender, betreff = _dekodieren(k.get("From")), _dekodieren(k.get("Subject"))
            if not any(re.search(muster, (absender + " " + betreff).lower()) for _, muster in DIENSTE):
                continue
            if not re.search(r"paket|sendung|lieferung|zustell|versand|bestellung|order|shipment|delivery|abhol", betreff.lower()):
                continue
            _, voll = imap.fetch(nummer, "(BODY.PEEK[])")
            ganz = next((t[1] for t in voll if isinstance(t, tuple)), b"")
            try:
                datum = email.utils.parsedate_to_datetime(k.get("Date"))
            except Exception:
                datum = None
            mails.append((datum, absender, betreff, _text_aus_mail(email.message_from_bytes(ganz))))
            if len(mails) >= 40:
                break
        return mails
    finally:
        try:
            imap.logout()
        except Exception:
            pass


def alle_lesen(zugaenge, tage=14, verbindungen=None):
    """Liest alle Postfaecher. Gibt (mails, fehler) zurueck; fehler = [(adresse, meldung)].
    Klappt keines, wird der erste Fehler geworfen."""
    mails, fehler = [], []
    for i, zugang in enumerate(zugaenge):
        try:
            mails += postfach_lesen(zugang, tage=tage, verbindung=(verbindungen or {}).get(zugang.get("adresse")))
        except PaketFehler as e:
            fehler.append((zugang.get("adresse", "?"), str(e)))
    if fehler and len(fehler) == len(zugaenge):
        if len(fehler) == 1:
            raise PaketFehler(fehler[0][1])
        raise PaketFehler("Keines deiner Postfaecher war erreichbar. " + fehler[0][1])
    return mails, fehler


def fehler_hinweis(fehler):
    if not fehler:
        return ""
    namen = ", ".join(a.split("@")[0] + " bei " + a.split("@")[-1] for a, _ in fehler)
    return f" Nicht nachsehen konnte ich im Postfach {namen}."


# ---------------------------------------------------------------- Auswerten

def _dienst(absender, betreff, text):
    quelle = (absender + " " + betreff).lower()
    for name, muster in DIENSTE:
        if re.search(muster, quelle):
            if name == "Amazon":     # Amazon-Mails nennen oft den eigentlichen Paketdienst
                for n2, m2 in DIENSTE[:-2]:
                    if re.search(rf"\b(?:{m2})\b", text.lower()[:4000]):
                        return f"Amazon ({n2})"
            return name
    return "Paket"


def _stand(betreff, text):
    for quelle in (betreff.lower(), text.lower()[:1500]):
        for name, muster in STAND:
            if re.search(muster, quelle):
                return name
    return "unterwegs"


def _nummer(dienst, text):
    kandidaten = [(d, m) for d, m in SENDUNGSNUMMERN if d in dienst] or SENDUNGSNUMMERN
    for _, muster in kandidaten:
        m = re.search(r"(?:sendungsnummer|sendungs-nr|paketnummer|tracking|trackingnummer|sendung)\D{0,25}(" +
                      muster.replace(r"\b", "") + ")", text, flags=re.I)
        if m:
            return m.group(1)
    return ""


def sendungen(mails, jetzt=None):
    """Fasst Mails zu Sendungen zusammen (neuester Stand je Sendungsnummer bzw. Betreff)."""
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    nach_schluessel = {}
    for datum, absender, betreff, text in sorted(mails, key=lambda m: m[0] or jetzt):
        dienst = _dienst(absender, betreff, text)
        nummer = _nummer(dienst, text)
        schluessel = nummer or re.sub(r"\W+", "", betreff.lower())[:40]
        nach_schluessel[schluessel] = {"dienst": dienst, "nummer": nummer, "stand": _stand(betreff, text),
                                      "betreff": betreff[:120], "datum": datum}
    ergebnis = []
    for s in nach_schluessel.values():
        alter = (jetzt - s["datum"]).total_seconds() / 86400 if s["datum"] else 0
        if s["stand"] == "zugestellt" and alter > 2:
            continue
        if s["stand"] in ("kommt heute", "kommt morgen") and alter >= 1.5:
            s["stand"] = "unterwegs"     # alte Ankuendigung, nicht mehr 'heute'
        ergebnis.append(s)
    reihenfolge = {n: i for i, (n, _) in enumerate(STAND)}
    ergebnis.sort(key=lambda s: (reihenfolge.get(s["stand"], 9) if s["stand"] != "zugestellt" else 10))
    return ergebnis


def zusammenfassung(liste):
    if not liste:
        return "In deinen Mails der letzten zwei Wochen finde ich keine offenen Sendungen."
    saetze = {"kommt heute": "kommt heute", "kommt morgen": "kommt morgen", "unterwegs": "ist unterwegs",
              "abholbereit": "liegt zum Abholen bereit", "zustellversuch": "hatte einen Zustellversuch",
              "zugestellt": "wurde zugestellt"}
    offen = [s for s in liste if s["stand"] != "zugestellt"]
    teile = [f"{len(offen)} Sendung{'en' if len(offen) != 1 else ''} offen." if offen else "Keine offene Sendung."]
    for s in liste[:6]:
        nummer = f" (Nummer endet auf {s['nummer'][-4:]})" if s["nummer"] else ""
        teile.append(f"{s['dienst']} {saetze.get(s['stand'], s['stand'])}{nummer}: {s['betreff']}.")
    return " ".join(teile)


def lokaler_befehl(text):
    t = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    t = re.sub(r"\s+", " ", re.sub(r"[^a-z ]", " ", t)).strip()
    t = re.sub(r"^(hey |jarvis |bitte )+", "", t)
    return bool(re.fullmatch(r"(?:wo (?:ist|sind|bleibt|bleiben) meine?s? (?:paket|pakete|sendung|sendungen|bestellung)(?: gerade)?|"
                             r"(?:kommt|kommen) (?:heute |morgen )?(?:ein |mein |meine )?(?:paket|pakete|post)(?: heute| morgen)?|"
                             r"welche pakete (?:kommen|sind unterwegs|erwarte ich)|paketstatus|pakete|sendungsstatus|"
                             r"(?:hab|habe) ich (?:ein |neue )?(?:paket|pakete) (?:bekommen|unterwegs))", t))
