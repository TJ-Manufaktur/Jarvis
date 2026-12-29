"""Maus kalibrieren: misst, wie genau die eingestellte KI Stellen auf einem Bild angibt, und korrigiert das.

Die Umrechnung Screenshot -> Bildschirm (bedienen.bild_zu_bildschirm) ist exakt. Verklickt sich Jarvis, liegt es fast
immer an den Koordinaten, die die KI nennt: manche Modelle rechnen intern in 0-1000 statt in Pixeln, andere liegen
systematisch etwas daneben. Die Kalibrierung zeigt der KI ein Testbild mit Markierungen an bekannten Stellen (kein
echter Bildschirminhalt) und berechnet je Achse eine Korrektur x_echt = a * x_ki + b. Gespeichert pro Anbieter/Modell
und Bildgroesse in der Einstellung `maus_kalibrierung` (nur lokal).
"""
import base64
import io
import json
import random
import re
import time

BUCHSTABEN = "ABCDEFGHI"
RUNDEN = 2


def schluessel(cfg):
    """Fuer welches Modell eine Kalibrierung gilt."""
    anbieter = cfg.get("anbieter", "openrouter")
    modell = cfg.get("model", "")
    if anbieter == "ollama" and cfg.get("mac_aktiv") and cfg.get("mac_modell"):
        modell = f"{modell}|mac:{cfg.get('mac_modell')}"
    return f"{anbieter}:{modell}"


def testbild(breite, hoehe, zufall=None):
    """Testbild wie ein Desktop mit 9 roten, beschrifteten Kreisen. -> (PIL-Bild, {Buchstabe: (x, y)})"""
    from PIL import Image, ImageDraw, ImageFont

    zufall = zufall or random.Random()
    bild = Image.new("RGB", (breite, hoehe), (32, 52, 78))
    zeichnen = ImageDraw.Draw(bild)
    for _ in range(5):  # ein paar "Fenster" als Ablenkung
        x = zufall.randint(0, breite - 120)
        y = zufall.randint(0, hoehe - 90)
        b = zufall.randint(100, max(110, breite // 3))
        h = zufall.randint(70, max(80, hoehe // 3))
        zeichnen.rectangle((x, y, x + b, y + h), fill=(235, 235, 235), outline=(120, 120, 120))
        zeichnen.rectangle((x, y, x + b, y + 18), fill=(70, 110, 170))
    zeichnen.rectangle((0, hoehe - 28, breite, hoehe), fill=(20, 20, 24))  # Taskleiste
    groesse = max(16, hoehe // 24)
    try:
        schrift = ImageFont.truetype("arialbd.ttf", groesse)
    except Exception:
        try:
            schrift = ImageFont.load_default(size=groesse)
        except TypeError:
            schrift = ImageFont.load_default()
    r = max(7, min(breite, hoehe) // 55)
    punkte = {}
    rand_x, rand_y = max(30, breite // 14), max(30, hoehe // 12)
    for i, buchstabe in enumerate(BUCHSTABEN):  # 3x3 Raster mit Zufall, damit alle Bereiche vorkommen
        zelle_b = (breite - 2 * rand_x) / 3
        zelle_h = (hoehe - 2 * rand_y - 28) / 3
        x = int(rand_x + (i % 3 + zufall.uniform(0.15, 0.85)) * zelle_b)
        y = int(rand_y + (i // 3 + zufall.uniform(0.15, 0.85)) * zelle_h)
        punkte[buchstabe] = (x, y)
        zeichnen.ellipse((x - r, y - r, x + r, y + r), fill=(230, 30, 30), outline=(255, 255, 255), width=2)
        zeichnen.line((x - r - 4, y, x + r + 4, y), fill=(255, 255, 255))
        zeichnen.line((x, y - r - 4, x, y + r + 4), fill=(255, 255, 255))
        tx, ty = x + r + 5, y - r - groesse // 2
        kasten = zeichnen.textbbox((tx, ty), buchstabe, font=schrift)
        zeichnen.rectangle((kasten[0] - 3, kasten[1] - 2, kasten[2] + 3, kasten[3] + 2), fill=(0, 0, 0))
        zeichnen.text((tx, ty), buchstabe, fill=(255, 230, 0), font=schrift)
    return bild, punkte


def frage_text(breite, hoehe):
    return (f"Kalibrierung des Werkzeugs maus. Das Bild ist {breite}x{hoehe} Pixel gross. Darauf sind 9 rote Kreise mit "
            f"weissem Fadenkreuz, rechts oben daneben steht jeweils ein gelber Buchstabe A bis I auf schwarzem Grund. Gib fuer jeden Kreis die Mitte an - "
            "genau so, wie du x und y beim Werkzeug maus angeben wuerdest, um ihn anzuklicken. Antworte nur mit JSON, "
            'zum Beispiel {"A": [120, 80], "B": [400, 95]}.')


def antwort_lesen(text):
    """{Buchstabe: (x, y)} aus der KI-Antwort (JSON, auch in ```-Bloecken oder als Liste von Objekten)."""
    text = text or ""
    treffer = re.search(r"\{.*\}", text, re.S)
    ergebnis = {}
    if treffer:
        try:
            daten = json.loads(treffer.group(0))
            for k, v in daten.items():
                if isinstance(v, dict):
                    v = [v.get("x"), v.get("y")]
                if isinstance(v, (list, tuple)) and len(v) >= 2:
                    ergebnis[str(k).strip().upper()[:1]] = (float(v[0]), float(v[1]))
        except (ValueError, TypeError, AttributeError):
            ergebnis = {}
    if not ergebnis:  # Notloesung: "A: 120, 80" Zeilen
        for b, x, y in re.findall(r"\b([A-I])\b\D{0,12}?(-?\d+(?:\.\d+)?)\D{1,6}?(-?\d+(?:\.\d+)?)", text):
            ergebnis.setdefault(b, (float(x), float(y)))
    return {k: v for k, v in ergebnis.items() if k in BUCHSTABEN}


def _gerade(werte_ki, werte_echt):
    """Lineare Ausgleichsgerade echt = a * ki + b (ohne numpy, wenige Punkte)."""
    n = len(werte_ki)
    mk, me = sum(werte_ki) / n, sum(werte_echt) / n
    var = sum((k - mk) ** 2 for k in werte_ki)
    if var <= 1e-9:
        return 1.0, me - mk
    a = sum((k - mk) * (e - me) for k, e in zip(werte_ki, werte_echt)) / var
    return a, me - a * mk


def berechnen(paare, breite, hoehe):
    """paare: [((x_ki, y_ki), (x_echt, y_echt))] -> Korrektur-Dict oder Fehlertext (str)."""
    if len(paare) < 5:
        return "Die KI hat zu wenige Markierungen erkannt. Dieses Modell eignet sich wohl nicht fuer Mausklicks."

    def anpassen(liste):
        ax, bx = _gerade([p[0][0] for p in liste], [p[1][0] for p in liste])
        ay, by = _gerade([p[0][1] for p in liste], [p[1][1] for p in liste])
        return ax, bx, ay, by

    def abstand(p, k=None):
        (xk, yk), (xe, ye) = p
        if k:
            xk, yk = k[0] * xk + k[1], k[2] * yk + k[3]
        return ((xk - xe) ** 2 + (yk - ye) ** 2) ** 0.5

    # Grobe Ausreisser (Buchstaben verwechselt, Kreis uebersehen): erst robust schaetzen (Median der Steigungen
    # aller Punktpaare), dann nur die passenden Punkte genau ausgleichen.
    def robust(ki, echt):
        steigungen = sorted((echt[j] - echt[i]) / (ki[j] - ki[i]) for i in range(len(ki)) for j in range(i + 1, len(ki))
                            if abs(ki[j] - ki[i]) > 1e-6)
        a = steigungen[len(steigungen) // 2] if steigungen else 1.0
        achsen = sorted(e - a * k for k, e in zip(ki, echt))
        return a, achsen[len(achsen) // 2]

    rx = robust([p[0][0] for p in paare], [p[1][0] for p in paare])
    ry = robust([p[0][1] for p in paare], [p[1][1] for p in paare])
    grob = (rx[0], rx[1], ry[0], ry[1])
    reste = sorted(abstand(p, grob) for p in paare)
    grenze = max(20, 3 * reste[len(reste) // 2])
    gut = [p for p in paare if abstand(p, grob) <= grenze]
    if len(gut) < 5:
        gut = list(paare)
    k = anpassen(gut)
    ax, bx, ay, by = k
    if not (0.2 <= ax <= 6 and 0.2 <= ay <= 6):
        return "Die Angaben der KI passen nicht zum Bild. Dieses Modell eignet sich wohl nicht fuer Mausklicks."
    vorher = sum(abstand(p) for p in paare) / len(paare)
    nachher = sum(abstand(p, k) for p in gut) / len(gut)
    return {"ax": round(ax, 5), "bx": round(bx, 2), "ay": round(ay, 5), "by": round(by, 2),
            "bild_b": breite, "bild_h": hoehe, "fehler_vorher": round(vorher, 1), "fehler_nachher": round(nachher, 1),
            "punkte": len(gut), "datum": time.strftime("%Y-%m-%d")}


def kalibrieren(fragen, breite, hoehe, runden=RUNDEN, zufall=None):
    """fragen(text, bild_b64) -> Antworttext der KI. Gibt Korrektur-Dict oder Fehlertext (str) zurueck."""
    zufall = zufall or random.Random()
    paare = []
    for _ in range(runden):
        bild, echt = testbild(breite, hoehe, zufall)
        puffer = io.BytesIO()
        bild.save(puffer, format="JPEG", quality=85)  # wie echte Screenshots
        antwort = fragen(frage_text(breite, hoehe), base64.b64encode(puffer.getvalue()).decode("ascii"))
        for buchstabe, ki in antwort_lesen(antwort).items():
            paare.append((ki, echt[buchstabe]))
    return berechnen(paare, breite, hoehe)


def korrektur_fuer(cfg, bild_b, bild_h):
    """Gespeicherte Korrektur fuer das aktuelle Modell und diese Screenshot-Groesse oder None."""
    k = (cfg.get("maus_kalibrierung") or {}).get(schluessel(cfg))
    if not k or k.get("bild_b") != bild_b or k.get("bild_h") != bild_h:
        return None
    return k


def anwenden(k, x, y):
    if not k or x is None or y is None:
        return x, y
    return k["ax"] * float(x) + k["bx"], k["ay"] * float(y) + k["by"]


def ergebnis_text(k, faktor=1.0):
    """faktor: Bildschirm-Pixel pro Screenshot-Pixel."""
    if isinstance(k, str):
        return k
    vorher, nachher = k["fehler_vorher"] * faktor, k["fehler_nachher"] * faktor
    hinweis = ""
    if nachher > 25:
        hinweis = (" Das ist immer noch ungenau - fuer kleine Knoepfe lieber die Bedienelemente nutzen lassen "
                   "oder ein anderes Modell waehlen.")
    if abs(k["ax"] - 1) > 0.3 or abs(k["ay"] - 1) > 0.3:
        hinweis = " Das Modell rechnet in einem eigenen Massstab, das gleiche ich jetzt aus." + hinweis
    return (f"Maus kalibriert. Vorher lag die KI im Schnitt etwa {vorher:.0f} Pixel daneben, mit Korrektur etwa "
            f"{nachher:.0f} Pixel.{hinweis}")
