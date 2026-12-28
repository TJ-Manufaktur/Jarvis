"""Mikrofon und Ausgabegeraet waehlen.

Geraete werden ueber ihren Namen gespeichert (Nummern aendern sich, wenn man ein Headset ansteckt) und beim Oeffnen
neu gesucht. Ist das Geraet nicht da, nimmt Jarvis den Windows-Standard - nie gar keins.
Fuer die Ausgabe auf einem bestimmten Geraet wird die Sprachausgabe (MP3) mit miniaudio entpackt und ueber
PyAudio abgespielt. Ohne miniaudio oder mit "Windows-Standard" bleibt alles wie bisher.
"""

import math
import struct
import threading
import time

STANDARD = "Windows-Standard"


def _host_api(pa):
    """MME (Windows): kennt alle Geraete und rechnet die Abtastrate selbst um (16 kHz fuer die Spracherkennung)."""
    import pyaudio

    try:
        return pa.get_host_api_info_by_type(pyaudio.paMME)["index"]
    except Exception:
        return pa.get_default_host_api_info()["index"]


def geraete(pa=None, eingang=True):
    """Liste der Geraetenamen (ohne Doppelte, ohne den Windows-'Soundmapper')."""
    import pyaudio

    eigenes = pa is None
    pa = pa or pyaudio.PyAudio()
    try:
        api = _host_api(pa)
        namen = []
        for i in range(pa.get_device_count()):
            info = pa.get_device_info_by_index(i)
            kanaele = info.get("maxInputChannels" if eingang else "maxOutputChannels", 0)
            name = (info.get("name") or "").strip()
            if info.get("hostApi") != api or kanaele <= 0 or not name or "soundmapper" in name.lower() \
                    or "primaerer" in name.lower() or "primary sound" in name.lower() or "primärer" in name.lower():
                continue
            if name not in namen:
                namen.append(name)
        return namen
    finally:
        if eigenes:
            pa.terminate()


def index_finden(pa, name, eingang=True):
    """Index des Geraets mit diesem Namen oder None = Windows-Standard.
    Reihenfolge: genau gleicher Name bei MME, genau gleicher Name woanders, gleicher Anfang (MME kuerzt auf 31 Zeichen)."""
    if not name or name == STANDARD:
        return None
    api = _host_api(pa)
    schluessel = "maxInputChannels" if eingang else "maxOutputChannels"
    passend = []
    for i in range(pa.get_device_count()):
        info = pa.get_device_info_by_index(i)
        n = (info.get("name") or "").strip()
        if info.get(schluessel, 0) <= 0 or not n:
            continue
        fremd = info.get("hostApi") != api
        if n == name:
            passend.append((0 + fremd, i))
        elif n.startswith(name[:28]) or name.startswith(n[:28]):
            passend.append((2 + fremd, i))
    return min(passend)[1] if passend else None


def eingang_oeffnen(pa, name, **optionen):
    """pa.open(input=True, ...) mit dem gewaehlten Mikrofon; klappt das nicht, mit dem Windows-Standard."""
    index = index_finden(pa, name, eingang=True)
    if index is not None:
        try:
            return pa.open(input=True, input_device_index=index, **optionen)
        except Exception as e:
            print(f"Mikrofon '{name}' laesst sich nicht oeffnen ({e}), nehme den Windows-Standard.")
    return pa.open(input=True, **optionen)


# ================================================================ Ausgabe

def ausgabe_moeglich(name):
    """Eigenes Ausgabegeraet nur, wenn eins gewaehlt ist und miniaudio da ist (sonst bisheriger Weg)."""
    if not name or name == STANDARD:
        return False
    try:
        import miniaudio  # noqa: F401
        import pyaudio  # noqa: F401
    except ImportError:
        return False
    return True


def ausgabe_oeffnen(pa, geraet, rate, kanaele):
    """Ausgabestrom auf dem gewaehlten Geraet (None/leer = Windows-Standard; klappt es nicht, auch Standard)."""
    import pyaudio

    index = index_finden(pa, geraet, eingang=False)
    optionen = dict(format=pyaudio.paInt16, channels=kanaele, rate=rate, output=True, frames_per_buffer=1024)
    if index is not None:
        try:
            return pa.open(output_device_index=index, **optionen)
        except Exception as e:
            print(f"Ausgabe '{geraet}' laesst sich nicht oeffnen ({e}), nehme den Windows-Standard.")
    return pa.open(**optionen)


def pcm_abspielen(daten, rate, kanaele, geraet, stopp=None, beim_start=None, faktor=None):
    """Spielt 16-bit-PCM auf dem gewaehlten Geraet. stopp: threading.Event zum Abbrechen.
    faktor: Funktion -> Lautstaerke 0..1 (fuer das Leiserdrehen, waehrend Jarvis zuhoert)."""
    import pyaudio

    pa = pyaudio.PyAudio()
    try:
        strom = ausgabe_oeffnen(pa, geraet, rate, kanaele)
        try:
            block = 2048 * kanaele
            if beim_start:
                try:
                    beim_start(int(len(daten) / 2 / kanaele / rate * 1000))
                except Exception:
                    pass
            for start in range(0, len(daten), block):
                if stopp is not None and stopp.is_set():
                    break
                stueck = daten[start:start + block]
                if faktor is not None:
                    stueck = leiser(stueck, faktor())
                strom.write(stueck)
        finally:
            strom.stop_stream()
            strom.close()
    finally:
        pa.terminate()


class SprachStrom:
    """Ein offener Ausgabestrom fuer mehrere Sprachteile hintereinander - ohne Luecke und ohne Knacken dazwischen."""

    def __init__(self, geraet, rate=44100, kanaele=2):
        import pyaudio

        self.pa = pyaudio.PyAudio()
        try:
            self.strom = ausgabe_oeffnen(self.pa, geraet, rate, kanaele)
        except Exception:
            self.pa.terminate()
            raise
        self.rate, self.kanaele = rate, kanaele

    def schreiben(self, daten, stopp=None):
        """Blockiert, bis die Daten im Puffer sind. False, wenn abgebrochen wurde."""
        block = 2048 * self.kanaele
        for start in range(0, len(daten), block):
            if stopp is not None and stopp.is_set():
                return False
            self.strom.write(daten[start:start + block])
        return True

    def schliessen(self, sofort=False):
        try:
            if sofort:
                self.strom.abort_stream()      # Stopp: nicht zu Ende spielen
            else:
                self.strom.stop_stream()       # wartet, bis der Rest gespielt ist
            self.strom.close()
        except Exception:
            pass
        finally:
            self.pa.terminate()


def leiser(stueck, faktor):
    if faktor >= 0.999:
        return stueck
    import numpy as np

    werte = np.frombuffer(stueck, dtype="<i2").astype(np.float32) * max(0.0, faktor)
    return werte.astype("<i2").tobytes()


def mp3_abspielen(pfad, geraet, stopp=None, beim_start=None):
    import miniaudio

    # 44,1 kHz Stereo kann jedes Ausgabegeraet, auch wenn die Stimme selbst 24 kHz mono ist
    ton = miniaudio.decode_file(str(pfad), output_format=miniaudio.SampleFormat.SIGNED16, nchannels=2, sample_rate=44100)
    pcm_abspielen(ton.samples.tobytes(), ton.sample_rate, ton.nchannels, geraet, stopp, beim_start)


def piepen(toene, geraet, stopp=None):
    """toene: [(frequenz, millisekunden), ...] - wie winsound.Beep, aber auf dem gewaehlten Geraet."""
    rate = 24000
    teile = []
    for frequenz, ms in toene:
        n = int(rate * ms / 1000)
        rampe = max(1, int(rate * 0.004))
        for i in range(n):
            huelle = min(1.0, i / rampe, (n - i) / rampe)
            teile.append(int(9000 * huelle * math.sin(2 * math.pi * frequenz * i / rate)))
    pcm_abspielen(struct.pack(f"<{len(teile)}h", *teile), rate, 1, geraet, stopp)


class KlangSchleife:
    """Spielt eine WAV-Datei in Schleife (Einschlafgeraeusche): am PC und/oder an Senken (Jarvis-Boxen)."""

    def __init__(self, pfad, geraet, lautstaerke=0.6, senken=None, lokal=True):
        import wave

        with wave.open(str(pfad)) as w:
            self.rate, self.kanaele = w.getframerate(), w.getnchannels()
            self.daten = w.readframes(w.getnframes())
        self.geraet = geraet
        self.lautstaerke = lautstaerke
        self.senken, self.lokal = list(senken or []), lokal
        self.geduckt = 1.0
        self.stopp = threading.Event()
        self.faden = threading.Thread(target=self._laufen, daemon=True)

    def starten(self):
        self.faden.start()
        time.sleep(0.2)
        return self.laeuft()

    def laeuft(self):
        return self.faden.is_alive() and not self.stopp.is_set()

    def _laufen(self):
        pa = strom = None
        try:
            if self.lokal:
                import pyaudio

                pa = pyaudio.PyAudio()
                strom = ausgabe_oeffnen(pa, self.geraet, self.rate, self.kanaele)
            block = int(self.rate * 0.1) * 2 * self.kanaele
            takt = time.time()
            while not self.stopp.is_set():
                for i in range(0, len(self.daten), block):
                    if self.stopp.is_set():
                        break
                    stueck = leiser(self.daten[i:i + block], self.lautstaerke * self.geduckt)
                    for senke in self.senken:
                        senke.schreiben(stueck, self.rate, self.kanaele)
                    if strom:
                        strom.write(stueck)
                    elif not self.senken:
                        takt += len(stueck) / 2 / self.kanaele / self.rate
                        time.sleep(max(0.0, takt - time.time()))
        except Exception as e:
            print(f"Klang: {e}")
        finally:
            self.stopp.set()
            for senke in self.senken:
                try:
                    senke.schliessen()
                except Exception:
                    pass
            if strom:
                try:
                    strom.stop_stream()
                    strom.close()
                except Exception:
                    pass
            if pa:
                pa.terminate()

    def anhalten(self):
        self.stopp.set()
