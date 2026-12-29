"""Klang der Stimme vor der Ausgabe: Equalizer (einfach: 3 Regler, detailliert: 10 Baender), Raum (Hall),
KI-Schimmer (kurze metallische Doppelung) und Kompressor - plus Voreinstellungen, z. B. "Film-KI" im Stil von Jarvis.

Alles ist EINE Impulsantwort (EQ-Filter + Schimmer + Hall), die per FFT gefaltet wird. Der Nachhall eines Teils
wird in den naechsten uebernommen (Ueberlappen und Addieren), damit es zwischen den Saetzen nicht abreisst.
Nur numpy. Eingabe/Ausgabe: 16-bit-PCM, 44,1 kHz Stereo (wie audiogeraete.SprachStrom).
Veraendert nur die Klangfarbe - keine Stimme einer echten Person wird nachgebildet.
"""
import numpy as np

RATE = 44100
BAENDER = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
BAND_NAMEN = ["31", "62", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"]
GRENZE_DB = 12

# Einfache Regler -> Anteil an jedem Band (Bass, Mitten, Hoehen)
_EINFACH = {
    "bass": [1.0, 1.0, 0.9, 0.6, 0.2, 0, 0, 0, 0, 0],
    "mitten": [0, 0, 0, 0.3, 0.8, 1.0, 0.8, 0.3, 0, 0],
    "hoehen": [0, 0, 0, 0, 0, 0, 0.2, 0.6, 1.0, 1.0],
}

# Voreinstellungen: 10 Baender (dB), Hall 0-100, Schimmer 0-100, Kompressor 0-100
VOREINSTELLUNGEN = {
    "Aus": {"baender": [0] * 10, "hall": 0, "schimmer": 0, "kompressor": 0},
    "Film-KI (Jarvis-Stil)": {"baender": [-12, -9, -3, -1, -2, 0, 2, 4, 4, 5], "hall": 22, "schimmer": 38,
                              "kompressor": 55},
    "Film-KI im Helm": {"baender": [-12, -12, -7, 0, 3, 4, 3, 1, -3, -7], "hall": 12, "schimmer": 55,
                        "kompressor": 65},
    "Film-KI dezent": {"baender": [-8, -5, -2, 0, -1, 0, 1, 2, 2, 3], "hall": 12, "schimmer": 18, "kompressor": 35},
    "Warm": {"baender": [2, 4, 4, 2, 0, -1, -1, -1, -2, -3], "hall": 8, "schimmer": 0, "kompressor": 20},
    "Klar": {"baender": [-6, -4, -2, -1, -2, 0, 2, 3, 2, 1], "hall": 0, "schimmer": 0, "kompressor": 30},
    "Funk": {"baender": [-12, -12, -12, -6, 2, 6, 6, 2, -10, -12], "hall": 0, "schimmer": 12, "kompressor": 80},
}
STANDARD = "Aus"


def einfach_zu_baendern(bass=0, mitten=0, hoehen=0):
    werte = {"bass": bass, "mitten": mitten, "hoehen": hoehen}
    return [round(sum(werte[k] * _EINFACH[k][i] for k in werte), 1) for i in range(len(BAENDER))]


def baender_zu_einfach(baender):
    """Ungefaehre Rueckrechnung (fuer die einfache Ansicht einer Voreinstellung)."""
    b = list(baender) + [0] * (10 - len(baender))
    return [round(sum(b[:4]) / 4), round(sum(b[4:7]) / 3), round(sum(b[7:]) / 3)]


def _zahl(wert, standard=0.0, unten=-GRENZE_DB, oben=GRENZE_DB):
    try:
        return max(unten, min(oben, float(wert)))
    except (TypeError, ValueError):
        return standard


def einstellungen(cfg):
    """Wirksame Klang-Einstellung aus der Konfiguration: {'baender', 'hall', 'schimmer', 'kompressor'} oder None (aus)."""
    if not cfg.get("klang_an"):
        return None
    if cfg.get("klang_modus") == "einfach":
        e = cfg.get("klang_einfach") or [0, 0, 0]
        e = list(e) + [0, 0, 0]
        baender = einfach_zu_baendern(_zahl(e[0]), _zahl(e[1]), _zahl(e[2]))
    else:
        baender = [_zahl(x) for x in (list(cfg.get("klang_baender") or []) + [0] * 10)[:10]]
    k = {"baender": baender, "hall": _zahl(cfg.get("klang_hall"), 0, 0, 100),
         "schimmer": _zahl(cfg.get("klang_schimmer"), 0, 0, 100),
         "kompressor": _zahl(cfg.get("klang_kompressor"), 0, 0, 100)}
    if not any(k["baender"]) and not k["hall"] and not k["schimmer"] and not k["kompressor"]:
        return None
    return k


def _eq_filter(baender, laenge=4095):
    """Linearphasiges FIR aus den Bandverstaerkungen (log-Frequenz interpoliert), ungerade Laenge."""
    n_fft = 8192
    f = np.fft.rfftfreq(n_fft, 1 / RATE)
    lf = np.log10(np.maximum(f, 10))
    db = np.interp(lf, np.log10(BAENDER), baender, left=baender[0], right=baender[-1])
    # unter 31 Hz weiter abfallen lassen, wenn das tiefste Band abgesenkt ist (Rumpeln weg)
    db = np.where(f < 25, db + min(0, baender[0]) * 0.5, db)
    betrag = 10 ** (db / 20)
    h = np.fft.irfft(betrag, n_fft)
    h = np.roll(h, laenge // 2)[:laenge] * np.hanning(laenge)
    return h


def _schimmer(staerke, kanal):
    """Kurze metallische Doppelung (Kammfilter), links/rechts leicht verschieden -> etwas Breite."""
    h = np.zeros(int(0.012 * RATE))
    h[0] = 1.0
    if staerke > 0:
        a = staerke / 100
        for ms, g in ((4.6, 0.42), (8.9, 0.24)) if kanal == 0 else ((5.3, 0.42), (9.7, 0.24)):
            h[int(ms * RATE / 1000)] += a * g
    return h


def _hall(staerke, kanal):
    """Kleiner, heller Raum: fruehe Reflexionen + abklingendes, geglaettetes Rauschen."""
    if staerke <= 0:
        return None
    a = staerke / 100
    dauer = 0.12 + 0.6 * a                               # Nachhallzeit ca. 0,1 - 0,7 s
    n = int(dauer * RATE)
    zufall = np.random.default_rng(17 + kanal)
    rauschen = zufall.standard_normal(n)
    rauschen = np.convolve(rauschen, np.ones(6) / 6, mode="same")  # weniger Zischen
    t = np.arange(n) / RATE
    h = rauschen * np.exp(-6.9 * t / dauer) * 0.012
    for ms, g in ((7, 0.32), (13, 0.24), (19, 0.17), (29, 0.12), (41, 0.08)):
        i = int((ms + kanal * 1.7) * RATE / 1000)
        if i < n:
            h[i] += g
    h[: int(0.004 * RATE)] = 0                            # Direktschall kommt vom Filter selbst
    return h * a * 0.9


class Klangkette:
    """Verarbeitet nacheinander PCM-Teile (int16 Stereo) und gibt jeweils gleich lange Teile zurueck."""

    def __init__(self, k):
        self.k = k
        self.antworten = []
        eq = _eq_filter(k["baender"])
        for kanal in (0, 1):
            basis = _schimmer(k["schimmer"], kanal)
            raum = _hall(k["hall"], kanal)
            if raum is not None:                         # Raum hoert die schon gefilterte Stimme
                voll = np.zeros(max(len(basis), len(raum)))
                voll[: len(basis)] += basis
                voll[: len(raum)] += raum
                basis = voll
            self.antworten.append(_falten(eq, basis))
        self.verzug = len(eq) // 2                       # linearphasiges Filter verschiebt um die halbe Laenge
        self.ausgleich = 1.0
        self.nachpegel = 1.0
        self._zuruecksetzen()
        self.nachpegel = self._pegel_messen()           # danach etwa so laut wie die Stimme ohne Klang

    def _zuruecksetzen(self):
        self.rest = [np.zeros(0), np.zeros(0)]
        self.start = True
        self.pegel = 1.0                                 # Kompressor-Zustand ueber die Teile hinweg

    def _pegel_messen(self):
        """Sprachaehnliches Rauschen (Silbenrhythmus, maennliches Spektrum) durch die Kette schicken und den
        Lautstaerkeverlust ausgleichen - Filter und Kompressor zusammen."""
        zufall = np.random.default_rng(5)
        n = int(1.6 * RATE)
        rauschen = zufall.standard_normal(n)
        spektrum = np.fft.rfft(rauschen)
        f = np.fft.rfftfreq(n, 1 / RATE)
        form = 1 / np.sqrt(1 + (f / 500) ** 2) * (f > 80)          # Schwerpunkt unter 1 kHz wie Sprache
        sprache = np.fft.irfft(spektrum * form, n)
        silben = 0.25 + 0.75 * np.abs(np.sin(np.pi * 4 * np.arange(n) / RATE))
        sprache = sprache * silben
        sprache *= 4500 / np.sqrt(np.mean(sprache ** 2))
        stereo = np.repeat(sprache[:, None], 2, axis=1).clip(-32767, 32767).astype("<i2").tobytes()
        aus = np.frombuffer(self.verarbeiten(stereo), "<i2").astype(np.float64)
        self._zuruecksetzen()
        rms = float(np.sqrt(np.mean(aus[len(aus) // 4:] ** 2))) or 1.0
        return max(0.5, min(6.0, 4500 / rms))

    def _verstaerkung(self, mono):
        """Kompressor: Verstaerkung je Abtastwert (schnell runter, langsam wieder hoch, mit Aufholen)."""
        staerke = self.k["kompressor"] / 100
        if staerke <= 0 or len(mono) == 0:
            return None
        block = RATE // 100                              # 10 ms
        n = int(np.ceil(len(mono) / block))
        gepolstert = np.zeros(n * block)
        gepolstert[: len(mono)] = mono
        rms = np.sqrt(np.mean(gepolstert.reshape(n, block) ** 2, axis=1)) + 1e-6
        schwelle = 3000.0 * (1 - 0.5 * staerke)
        verhaeltnis = 1 + 5 * staerke
        ziel = np.where(rms > schwelle, (schwelle * (rms / schwelle) ** (1 / verhaeltnis)) / rms, 1.0)
        gain = np.empty(n)
        g = self.pegel
        for i in range(n):
            g = ziel[i] if ziel[i] < g else g + (ziel[i] - g) * 0.08
            gain[i] = g
        self.pegel = g
        return np.repeat(gain, block)[: len(mono)] * (1 + 0.8 * staerke)

    def verarbeiten(self, pcm):
        roh = np.frombuffer(pcm, dtype="<i2")
        if len(roh) < 2:
            return pcm
        x = roh[: len(roh) // 2 * 2].reshape(-1, 2).astype(np.float64)
        n = len(x)
        aus = np.zeros((n, 2))
        for kanal in (0, 1):
            y = _falten(x[:, kanal], self.antworten[kanal]) * self.ausgleich
            if self.start:                               # Filterverzug nur einmal am Anfang ausgleichen
                y = y[self.verzug:]
            alt = self.rest[kanal]
            if len(alt) > len(y):
                y = np.concatenate([y, np.zeros(len(alt) - len(y))])
            y[: len(alt)] += alt
            aus[:, kanal] = y[:n] if len(y) >= n else np.pad(y, (0, n - len(y)))
            self.rest[kanal] = y[n:]
        self.start = False
        gain = self._verstaerkung(aus.mean(axis=1))
        if gain is not None:
            aus *= gain[:, None]
        return _begrenzen(aus * self.nachpegel)

    def ausklang(self, max_ms=900):
        """Restlicher Nachhall am Ende (PCM) - nach dem letzten Teil abspielen."""
        n = min(max(len(self.rest[0]), len(self.rest[1])), int(max_ms * RATE / 1000))
        if n <= 0:
            return b""
        aus = np.zeros((n, 2))
        for kanal in (0, 1):
            r = self.rest[kanal][:n]
            aus[: len(r), kanal] = r
        aus *= np.linspace(1, 0, n)[:, None] ** 2 * self.nachpegel
        self.rest = [np.zeros(0), np.zeros(0)]
        return _begrenzen(aus)


def _falten(a, b):
    groesse = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    return np.fft.irfft(np.fft.rfft(a, groesse) * np.fft.rfft(b, groesse), groesse)[: len(a) + len(b) - 1]


def _begrenzen(aus):
    """Sanft begrenzen statt hart zu uebersteuern."""
    grenze = 30000.0
    spitze = np.abs(aus) > grenze * 0.8
    if spitze.any():
        knie = grenze * 0.8
        ueber = np.abs(aus[spitze]) - knie
        aus[spitze] = np.sign(aus[spitze]) * (knie + (grenze - knie) * np.tanh(ueber / (grenze - knie)))
    return np.clip(aus, -32767, 32767).astype("<i2").tobytes()


def kette(cfg):
    """Klangkette fuer die aktuelle Einstellung oder None (Klang aus)."""
    k = einstellungen(cfg)
    return Klangkette(k) if k else None
