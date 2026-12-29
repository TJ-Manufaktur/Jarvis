"""Bildschirmaufnahme (Windows).

Normal nimmt Jarvis den Bildschirm ueber GDI auf (PIL ImageGrab). Vollbild-Spiele und manche Vollbild-Programme
zeichnen aber direkt ueber DirectX an GDI vorbei - dort sieht GDI nur Schwarz. Ist ein Monitor auf der GDI-Aufnahme
schwarz, wird er zusaetzlich ueber die Desktop Duplication API (DXGI, wie OBS "Bildschirmaufnahme") aufgenommen.

Geschuetzte Inhalte (Streaming-Videos mit Kopierschutz, Fenster mit Aufnahmeschutz wie manche Banking-/Passwort-
Programme) schwaerzt Windows bei jeder Aufnahme absichtlich. Das wird nicht umgangen - Jarvis sagt dann nur, woran
es liegt (HINWEIS).

Nur ctypes und numpy, keine weiteren Pakete. Die DPI-Einstellung des Prozesses wird nicht veraendert
(nur waehrend der Aufnahme fuer diesen Thread).
"""
import ctypes
import sys
import uuid

HINWEIS = ""  # Hinweis zur letzten Aufnahme (fuer die KI), leer wenn alles normal war

_SCHWARZ_GRENZE = 12  # hellster Punkt (0-255) im verkleinerten Bild, bis zu dem ein Monitor als schwarz gilt
_WARTE_MS = 300
_DXGI_ERROR_WAIT_TIMEOUT = 0x887A0027
_DXGI_FORMAT_B8G8R8A8_UNORM = 87
_D3D11_USAGE_STAGING = 3
_D3D11_CPU_ACCESS_READ = 0x20000
_D3D11_MAP_READ = 1
_DREHUNG = {0: 0, 1: 0, 2: 90, 3: 180, 4: 270}


def ist_schwarz(bild, grenze=_SCHWARZ_GRENZE):
    """True, wenn das Bild (praktisch) nur schwarz ist."""
    if bild is None or bild.width == 0 or bild.height == 0:
        return True
    klein = bild.convert("L")
    klein.thumbnail((96, 96))
    return klein.getextrema()[1] <= grenze


# ---------------------------------------------------------------- Windows-Strukturen

class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16),
                ("Data4", ctypes.c_ubyte * 8)]


def _guid(text):
    u = uuid.UUID(text)
    g = _GUID(u.time_low, u.time_mid, u.time_hi_version)
    for i, b in enumerate(u.bytes[8:]):
        g.Data4[i] = b
    return g


_IID_IDXGIFactory1 = _guid("770aae78-f26f-4dba-a829-253c83d1b387")
_IID_IDXGIOutput1 = _guid("00cddea8-939b-4b83-a340-a685226666cc")
_IID_ID3D11Texture2D = _guid("6f15aaf2-d208-4e89-9ab4-489535d34f9c")


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _AUSGABE(ctypes.Structure):  # DXGI_OUTPUT_DESC
    _fields_ = [("DeviceName", ctypes.c_wchar * 32), ("DesktopCoordinates", _RECT), ("AttachedToDesktop", ctypes.c_int),
                ("Rotation", ctypes.c_uint), ("Monitor", ctypes.c_void_p)]


class _ZEIGER(ctypes.Structure):  # DXGI_OUTDUPL_POINTER_POSITION
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long), ("Visible", ctypes.c_int)]


class _BILD_INFO(ctypes.Structure):  # DXGI_OUTDUPL_FRAME_INFO
    _fields_ = [("LastPresentTime", ctypes.c_longlong), ("LastMouseUpdateTime", ctypes.c_longlong),
                ("AccumulatedFrames", ctypes.c_uint), ("RectsCoalesced", ctypes.c_int),
                ("ProtectedContentMaskedOut", ctypes.c_int), ("PointerPosition", _ZEIGER),
                ("TotalMetadataBufferSize", ctypes.c_uint), ("PointerShapeBufferSize", ctypes.c_uint)]


class _TEXTUR(ctypes.Structure):  # D3D11_TEXTURE2D_DESC
    _fields_ = [("Width", ctypes.c_uint), ("Height", ctypes.c_uint), ("MipLevels", ctypes.c_uint),
                ("ArraySize", ctypes.c_uint), ("Format", ctypes.c_uint), ("SampleCount", ctypes.c_uint),
                ("SampleQuality", ctypes.c_uint), ("Usage", ctypes.c_uint), ("BindFlags", ctypes.c_uint),
                ("CPUAccessFlags", ctypes.c_uint), ("MiscFlags", ctypes.c_uint)]


class _ABBILD(ctypes.Structure):  # D3D11_MAPPED_SUBRESOURCE
    _fields_ = [("pData", ctypes.c_void_p), ("RowPitch", ctypes.c_uint), ("DepthPitch", ctypes.c_uint)]


# ---------------------------------------------------------------- COM ueber die Funktionstabelle

def _ruf(obj, index, *args, typen=(), ergebnis="hr"):
    """Methode Nr. index eines COM-Objekts aufrufen. ergebnis: 'hr' (Fehler -> OSError), 'void' oder 'ulong'."""
    tabelle = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    rtyp = {"hr": ctypes.HRESULT, "void": None, "ulong": ctypes.c_ulong}[ergebnis]
    funktion = ctypes.WINFUNCTYPE(rtyp, ctypes.c_void_p, *typen)(tabelle[index])
    return funktion(obj, *args)


def _freigeben(obj):
    try:
        if obj is not None and obj.value:
            _ruf(obj, 2, ergebnis="ulong")
            obj.value = None
    except Exception:
        pass


def _hresult(fehler):
    return (getattr(fehler, "winerror", None) or 0) & 0xFFFFFFFF


class _DpiBewusst:
    """Fuer diesen Thread echte Pixel verwenden (wie PIL ImageGrab), danach zurueckstellen."""

    def __enter__(self):
        self.alt = None
        try:
            u = ctypes.windll.user32
            u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
            u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            self.alt = u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
        except Exception:
            pass
        return self

    def __exit__(self, *_):
        if self.alt:
            try:
                ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(self.alt))
            except Exception:
                pass


def monitore_physisch():
    """Monitor-Rechtecke in echten Pixeln: [(links, oben, rechts, unten)]"""
    from ctypes import wintypes

    rechtecke = []
    rueckruf_typ = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(_RECT),
                                      wintypes.LPARAM)

    def merken(_monitor, _dc, r, _wert):
        rechtecke.append((r.contents.left, r.contents.top, r.contents.right, r.contents.bottom))
        return 1

    with _DpiBewusst():
        ctypes.windll.user32.EnumDisplayMonitors(None, None, rueckruf_typ(merken), 0)
    return rechtecke


def _ausgabe_aufnehmen(ausgabe, geraet, kontext, merken):
    """Einen Monitor ueber Desktop Duplication aufnehmen -> (links, oben, Bild, geschuetzt) oder None."""
    import numpy as np
    from PIL import Image

    beschreibung = _AUSGABE()
    _ruf(ausgabe, 7, ctypes.byref(beschreibung), typen=(ctypes.c_void_p,))  # IDXGIOutput::GetDesc
    if not beschreibung.AttachedToDesktop:
        return None
    ausgabe1 = ctypes.c_void_p()
    _ruf(ausgabe, 0, ctypes.byref(_IID_IDXGIOutput1), ctypes.byref(ausgabe1),
         typen=(ctypes.c_void_p, ctypes.c_void_p))  # QueryInterface
    merken.append(ausgabe1)
    kopie = ctypes.c_void_p()
    _ruf(ausgabe1, 22, geraet, ctypes.byref(kopie), typen=(ctypes.c_void_p, ctypes.c_void_p))  # DuplicateOutput
    merken.append(kopie)

    info = _BILD_INFO()
    quelle = ctypes.c_void_p()
    for _ in range(4):
        try:
            _ruf(kopie, 8, _WARTE_MS, ctypes.byref(info), ctypes.byref(quelle),
                 typen=(ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p))  # AcquireNextFrame
            break
        except OSError as e:
            if _hresult(e) != _DXGI_ERROR_WAIT_TIMEOUT:
                raise
    else:
        return None

    textur = ctypes.c_void_p()
    zwischen = ctypes.c_void_p()
    try:
        _ruf(quelle, 0, ctypes.byref(_IID_ID3D11Texture2D), ctypes.byref(textur),
             typen=(ctypes.c_void_p, ctypes.c_void_p))
        td = _TEXTUR()
        _ruf(textur, 10, ctypes.byref(td), typen=(ctypes.c_void_p,), ergebnis="void")  # ID3D11Texture2D::GetDesc
        if td.Format != _DXGI_FORMAT_B8G8R8A8_UNORM:
            return None
        breite, hoehe = td.Width, td.Height
        td.MipLevels, td.ArraySize, td.SampleCount, td.SampleQuality = 1, 1, 1, 0
        td.Usage, td.BindFlags, td.CPUAccessFlags, td.MiscFlags = _D3D11_USAGE_STAGING, 0, _D3D11_CPU_ACCESS_READ, 0
        _ruf(geraet, 5, ctypes.byref(td), None, ctypes.byref(zwischen),
             typen=(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p))  # CreateTexture2D
        _ruf(kontext, 47, zwischen, textur, typen=(ctypes.c_void_p, ctypes.c_void_p), ergebnis="void")  # CopyResource
        abbild = _ABBILD()
        _ruf(kontext, 14, zwischen, 0, _D3D11_MAP_READ, 0, ctypes.byref(abbild),
             typen=(ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p))  # Map
        try:
            roh = ctypes.string_at(abbild.pData, abbild.RowPitch * hoehe)
            zeile = abbild.RowPitch
        finally:
            _ruf(kontext, 15, zwischen, 0, typen=(ctypes.c_void_p, ctypes.c_uint), ergebnis="void")  # Unmap
    finally:
        _freigeben(zwischen)
        _freigeben(textur)
        _freigeben(quelle)
        try:
            _ruf(kopie, 14)  # ReleaseFrame
        except OSError:
            pass

    pixel = np.frombuffer(roh, dtype=np.uint8).reshape(hoehe, zeile)[:, :breite * 4].reshape(hoehe, breite, 4)
    pixel = pixel[:, :, 2::-1]  # BGRA -> RGB
    drehung = _DREHUNG.get(beschreibung.Rotation, 0)
    if drehung == 90:
        pixel = np.rot90(pixel, axes=(1, 0))
    elif drehung == 180:
        pixel = np.rot90(pixel, k=2)
    elif drehung == 270:
        pixel = np.rot90(pixel, axes=(0, 1))
    bild = Image.fromarray(np.ascontiguousarray(pixel), "RGB")
    r = beschreibung.DesktopCoordinates
    return r.left, r.top, bild, bool(info.ProtectedContentMaskedOut)


def dxgi_aufnahme():
    """Alle Monitore ueber Desktop Duplication: [(links, oben, Bild, geschuetzt)] (leer, wenn es nicht geht)."""
    if sys.platform != "win32":
        return []
    ergebnis = []
    merken = []
    fabrik = ctypes.c_void_p()
    with _DpiBewusst():
        try:
            dxgi = ctypes.windll.dxgi
            d3d = ctypes.windll.d3d11
            dxgi.CreateDXGIFactory1.restype = ctypes.HRESULT
            d3d.D3D11CreateDevice.restype = ctypes.HRESULT
            dxgi.CreateDXGIFactory1(ctypes.byref(_IID_IDXGIFactory1), ctypes.byref(fabrik))
            nr = 0
            while True:
                adapter = ctypes.c_void_p()
                try:
                    _ruf(fabrik, 12, nr, ctypes.byref(adapter), typen=(ctypes.c_uint, ctypes.c_void_p))  # EnumAdapters1
                except OSError:
                    break
                merken.append(adapter)
                nr += 1
                geraet = ctypes.c_void_p()
                kontext = ctypes.c_void_p()
                try:
                    d3d.D3D11CreateDevice(adapter, 0, None, 0, None, 0, 7, ctypes.byref(geraet), None,
                                          ctypes.byref(kontext))
                except OSError:
                    continue
                merken += [geraet, kontext]
                nr_aus = 0
                while True:
                    ausgabe = ctypes.c_void_p()
                    try:
                        _ruf(adapter, 7, nr_aus, ctypes.byref(ausgabe), typen=(ctypes.c_uint, ctypes.c_void_p))
                    except OSError:
                        break
                    merken.append(ausgabe)
                    nr_aus += 1
                    try:
                        teil = _ausgabe_aufnehmen(ausgabe, geraet, kontext, merken)
                        if teil:
                            ergebnis.append(teil)
                    except OSError:
                        pass  # z. B. Zugriff verloren (Bildschirmwechsel) oder nicht erlaubt
        except Exception:
            pass
        finally:
            for obj in reversed(merken):
                _freigeben(obj)
            _freigeben(fabrik)
    return ergebnis


def aufnehmen():
    """Ganzer Bildschirm (alle Monitore) als PIL-Bild. Setzt HINWEIS, wenn ein Monitor schwarz bleibt."""
    global HINWEIS
    from PIL import ImageGrab

    HINWEIS = ""
    bild = ImageGrab.grab(all_screens=True)
    if sys.platform != "win32":
        return bild
    try:
        rechtecke = monitore_physisch()
    except Exception:
        return bild
    if not rechtecke:
        return bild
    x0 = min(r[0] for r in rechtecke)
    y0 = min(r[1] for r in rechtecke)
    schwarz = [r for r in rechtecke if ist_schwarz(bild.crop((r[0] - x0, r[1] - y0, r[2] - x0, r[3] - y0)))]
    if not schwarz:
        return bild
    return zusammensetzen(bild, rechtecke, schwarz, dxgi_aufnahme())


def zusammensetzen(bild, rechtecke, schwarz, teile):
    """Schwarze Monitore der GDI-Aufnahme durch die DXGI-Aufnahme ersetzen und HINWEIS setzen."""
    global HINWEIS
    x0 = min(r[0] for r in rechtecke)
    y0 = min(r[1] for r in rechtecke)
    hinweise = []
    mehrere = len(rechtecke) > 1
    for r in schwarz:
        nr = rechtecke.index(r) + 1
        name = f"Monitor {nr}" if mehrere else "Der Bildschirm"
        teil = next((t for t in teile if (t[0], t[1]) == (r[0], r[1])), None)
        if teil and not ist_schwarz(teil[2]):
            ziel = (r[2] - r[0], r[3] - r[1])
            einsatz = teil[2] if teil[2].size == ziel else teil[2].resize(ziel)
            bild.paste(einsatz, (r[0] - x0, r[1] - y0))
            if teil[3]:
                hinweise.append(f"{name}: Ein Teil ist geschuetzt (Kopierschutz) und wird von Windows geschwaerzt.")
            continue
        if teil and teil[3]:
            hinweise.append(f"{name} zeigt geschuetzten Inhalt (z. B. ein Streaming-Video mit Kopierschutz). "
                            "Windows schwaerzt ihn bei jeder Aufnahme absichtlich.")
        else:
            hinweise.append(f"{name} ist auf der Aufnahme schwarz. Wahrscheinlich blockiert das Programm im Vollbild "
                            "die Aufnahme (Aufnahmeschutz, Kopierschutz oder exklusiver Vollbildmodus) - oder es "
                            "zeigt gerade wirklich nur Schwarz. Tipp: im Programm 'Randloses Fenster' statt "
                            "'Vollbild' einstellen.")
    HINWEIS = " ".join(hinweise)
    return bild
