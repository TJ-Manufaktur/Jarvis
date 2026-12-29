"""Lokale Jarvis-Stimme (Beta): Qwen3-TTS auf der eigenen NVIDIA-Grafikkarte.

Jarvis selbst bleibt klein: PyTorch und qwen-tts kommen in eine eigene Umgebung unter
%LOCALAPPDATA%\\Jarvis\\qwen_tts (uv + Python 3.12, eingerichtet per sichtbarem PowerShell-Fenster). Dort laeuft
sprachserver/qwen_server.py nur auf 127.0.0.1:8008. Jarvis schickt jeden Satz per POST /speak und bekommt WAV.

Stimme: selbst entworfene Vorlage (Qwen VoiceDesign aus einer Beschreibung), nie die Aufnahme einer echten Person.
Ist der Server nicht bereit (startet noch, Fehler), spricht Jarvis diese Antwort mit Florian.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

STIMME = "qwen:jarvis"
PORT = 8008
ADRESSE = f"http://127.0.0.1:{PORT}"
ERSATZ = "de-DE-FlorianMultilingualNeural"
UV_URL = ("https://files.pythonhosted.org/packages/bf/58/06a44d31faa6c149eb8ff52b5f8788a1a7ab49a99600d648c49c96d0f53d/"
          "uv-0.14.0-py3-none-win_amd64.whl")
UV_SHA256 = "bf2aa77b0798ddc74520593c4a89f37deca603761eec08a792587a934f42ecb3"
KEIN_FENSTER = 0x08000000
NEUES_FENSTER = 0x00000010

_PROZESS = {"p": None, "modell": None}
MODELLE = {   # Einstellung qwen_modell -> Modell (gleiche Vorlage, gleiche Schnittstelle)
    "1.7B": ("Qwen/Qwen3-TTS-12Hz-1.7B-Base", "Beste Qualitaet (1.7B, ca. 4,5 GB)"),
    "0.6B": ("Qwen/Qwen3-TTS-12Hz-0.6B-Base", "Schneller (0.6B, ca. 2,5 GB, etwas schlichter)"),
}
STANDARD_MODELL = "1.7B"


def modell_name(wahl):
    return MODELLE.get(wahl, MODELLE[STANDARD_MODELL])[0]


def ist_qwen(stimme):
    return str(stimme or "").startswith("qwen:")


def ordner():
    o = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Jarvis" / "qwen_tts"
    o.mkdir(parents=True, exist_ok=True)
    return o


def python_pfad():
    return ordner() / "venv" / "Scripts" / "python.exe"


def eingerichtet():
    return python_pfad().exists() and (ordner() / "eingerichtet.txt").exists()


def hat_vorlage():
    return (ordner() / "vorlage.wav").exists()


def server_quelle():
    basis = (getattr(sys, "_MEIPASS", None) or os.environ.get("JARVIS_ORIGINAL")      # auch im umgebauten Kern
             or os.path.dirname(os.path.abspath(__file__)))
    return Path(basis) / "sprachserver" / "qwen_server.py"


EINRICHTEN_PS1 = r"""
$ErrorActionPreference = 'Stop'
$o = $env:JARVIS_QWEN_ORDNER
Set-Location $o
function Schritt($t) { Write-Host ""; Write-Host "== $t" -ForegroundColor Cyan }
function Pruefen($was) { if ($LASTEXITCODE -ne 0) { throw "$was fehlgeschlagen (Code $LASTEXITCODE)" } }
try {
  Write-Host "Jarvis-Stimme lokal einrichten (Beta). Download ca. 8 bis 12 GB, das dauert eine Weile." -ForegroundColor Yellow
  Schritt "uv (Python-Paketverwaltung) laden"
  Invoke-WebRequest -Uri $env:JARVIS_UV_URL -OutFile "$o\uv.zip" -UseBasicParsing
  $h = (Get-FileHash "$o\uv.zip" -Algorithm SHA256).Hash.ToLower()
  if ($h -ne $env:JARVIS_UV_SHA) { throw "Pruefsumme von uv stimmt nicht - Abbruch." }
  Expand-Archive "$o\uv.zip" -DestinationPath "$o\uv_entpackt" -Force
  Copy-Item (Get-ChildItem "$o\uv_entpackt" -Recurse -Filter uv.exe | Select-Object -First 1).FullName "$o\uv.exe" -Force
  Remove-Item "$o\uv_entpackt" -Recurse -Force; Remove-Item "$o\uv.zip" -Force
  $env:UV_PYTHON_INSTALL_DIR = "$o\python"; $env:UV_CACHE_DIR = "$o\cache"
  Schritt "Python 3.12 und eigene Umgebung"
  & "$o\uv.exe" venv --clear --python 3.12 "$o\venv"; Pruefen "Umgebung anlegen"   # neu, damit PyTorch passend getauscht wird
  $py = "$o\venv\Scripts\python.exe"
  Schritt "PyTorch passend zur Grafikkarte (gross): $env:JARVIS_TORCH_INDEX"
  & "$o\uv.exe" pip install --python $py torch torchaudio --index-url $env:JARVIS_TORCH_INDEX; Pruefen "PyTorch"
  Schritt "Qwen3-TTS"
  $tv = & $py -c "import torch, torchaudio; print('torch==' + torch.__version__); print('torchaudio==' + torchaudio.__version__)"
  Set-Content "$o\festhalten.txt" $tv          # PyTorch mit Grafikkarten-Unterstuetzung nicht ersetzen lassen
  & "$o\uv.exe" pip install --python $py "qwen-tts==0.1.1" soundfile --constraint "$o\festhalten.txt" `
      --extra-index-url $env:JARVIS_TORCH_INDEX --index-strategy unsafe-best-match; Pruefen "qwen-tts"
  & $py -c "import torch; ok = torch.cuda.is_available(); print('Grafikkarte:', torch.cuda.get_device_name(0) + ' (' + str(torch.version.cuda) + ')' if ok else 'KEINE - es wird sehr langsam'); ok and torch.ones(1, device='cuda').add_(1)"; Pruefen "Grafikkarten-Test"
  $env:HF_HOME = "$o\hf"
  Schritt "Sprachmodell laden (ca. 4,5 GB)"
  & $py -c "from huggingface_hub import snapshot_download as s; s('Qwen/Qwen3-TTS-12Hz-1.7B-Base')"; Pruefen "Modell"
  if (-not (Test-Path "$o\vorlage.wav")) {
    Schritt "Modell zum Entwerfen der Stimme laden (ca. 4,5 GB, nur einmal noetig)"
    & $py -c "from huggingface_hub import snapshot_download as s; s('Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign')"; Pruefen "Entwurfs-Modell"
  }
  Set-Content "$o\eingerichtet.txt" (Get-Date -Format s)
  Write-Host ""; Write-Host "Fertig. In Jarvis unter Stimme 'Jarvis (lokal, Beta)' waehlen." -ForegroundColor Green
} catch {
  Write-Host ""; Write-Host "FEHLER: $_" -ForegroundColor Red
  Write-Host "Das Protokoll steht oben. Einfach in Jarvis noch einmal 'Einrichten' druecken."
}
Read-Host "Enter druecken zum Schliessen"
"""


PYTORCH = "https://download.pytorch.org/whl/"


def grafikkarte():
    """NVIDIA-Karte ueber nvidia-smi: {'name', 'cc' (z. B. 8.6), 'cuda' (hoechste CUDA-Version des Treibers)} oder None."""
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,compute_cap", "--format=csv,noheader"], capture_output=True,
                           text=True, timeout=15, creationflags=KEIN_FENSTER if sys.platform == "win32" else 0)
        kopf = subprocess.run(["nvidia-smi"], capture_output=True, text=True, timeout=15,
                              creationflags=KEIN_FENSTER if sys.platform == "win32" else 0)
    except (OSError, subprocess.SubprocessError):
        return None
    return grafikkarte_lesen(r.stdout, kopf.stdout)


def grafikkarte_lesen(abfrage, kopf):
    import re

    zeile = (abfrage or "").strip().splitlines()[0] if (abfrage or "").strip() else ""
    if "," not in zeile:
        return None
    name, cc = (x.strip() for x in zeile.rsplit(",", 1))
    try:
        cc = float(cc)
    except ValueError:
        cc = None
    m = re.search(r"CUDA Version:\s*([\d.]+)", kopf or "")
    cuda = float(m.group(1)) if m else None
    return {"name": name, "cc": cc, "cuda": cuda}


def pytorch_wahl(karte):
    """Passende PyTorch-Variante -> (Index-Adresse, Beschreibung, Warnung oder "").
    Maxwell/Pascal/Volta (5.0-7.0): nur noch CUDA 12.6. Turing und neuer (ab 7.5): CUDA 13.x, sonst 12.8.
    Der Treiber muss die CUDA-Version koennen (nvidia-smi 'CUDA Version')."""
    if not karte or karte.get("cc") is None:
        return PYTORCH + "cpu", "ohne Grafikkarte (Prozessor)", ("Keine NVIDIA-Grafikkarte erkannt - die Stimme wird sehr "
                                                                 "langsam. Treiber installiert?")
    cc, cuda, name = karte["cc"], karte.get("cuda") or 0, karte.get("name", "NVIDIA")
    if cc < 5.0:
        return PYTORCH + "cpu", f"{name}: zu alt fuer PyTorch (Prozessor)", "Diese Grafikkarte ist zu alt - sehr langsam."
    if cc < 7.5:                                          # Maxwell, Pascal (GTX 10xx), Volta
        warnung = "" if cuda >= 12.6 else "Grafikkartentreiber ist zu alt (braucht CUDA 12.6) - bitte aktualisieren."
        return PYTORCH + "cu126", f"{name} (Architektur {cc}): PyTorch mit CUDA 12.6", warnung
    if cuda >= 13.2:
        return PYTORCH + "cu132", f"{name} (Architektur {cc}): PyTorch mit CUDA 13.2", ""
    if cuda >= 13.0:
        return PYTORCH + "cu130", f"{name} (Architektur {cc}): PyTorch mit CUDA 13.0", ""
    if cuda >= 12.8:
        return PYTORCH + "cu128", f"{name} (Architektur {cc}): PyTorch mit CUDA 12.8", ""
    if cc >= 12.0:                                        # RTX 50xx braucht mindestens CUDA 12.8
        return PYTORCH + "cu128", f"{name} (Architektur {cc}): PyTorch mit CUDA 12.8", \
            "Grafikkartentreiber ist zu alt fuer diese Karte - bitte aktualisieren."
    return PYTORCH + "cu126", f"{name} (Architektur {cc}): PyTorch mit CUDA 12.6", \
        "Neuerer Grafikkartentreiber waere schneller (CUDA 12.8 oder neuer)."


def einrichten(index=None):
    """Oeffnet ein sichtbares PowerShell-Fenster, das alles laedt. Kehrt sofort zurueck."""
    if sys.platform != "win32":
        raise RuntimeError("Die lokale Jarvis-Stimme gibt es nur unter Windows mit NVIDIA-Grafikkarte.")
    o = ordner()
    (o / "eingerichtet.txt").unlink(missing_ok=True)
    skript = o / "einrichten.ps1"
    skript.write_text(EINRICHTEN_PS1, encoding="utf-8-sig")
    index = index or pytorch_wahl(grafikkarte())[0]
    umgebung = dict(os.environ, JARVIS_QWEN_ORDNER=str(o), JARVIS_UV_URL=UV_URL, JARVIS_UV_SHA=UV_SHA256,
                    JARVIS_TORCH_INDEX=index)
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(skript)],
                     env=umgebung, creationflags=NEUES_FENSTER)


def vorlage_uebernehmen(wav_pfad, text):
    """Vorlage von woanders (z. B. jarvis_ref.wav vom Mac) - nur selbst entworfene Stimmen."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Bitte den Satz eintragen, der in der Vorlage gesprochen wird.")
    shutil.copyfile(wav_pfad, ordner() / "vorlage.wav")
    (ordner() / "vorlage.txt").write_text(text, encoding="utf-8")
    stoppen()


def vorlage_loeschen():
    for name in ("vorlage.wav", "vorlage.txt"):
        (ordner() / name).unlink(missing_ok=True)
    stoppen()


def status(zeitlimit=0.6):
    """Zustand des Servers (dict) oder None, wenn er nicht laeuft."""
    try:
        with urllib.request.urlopen(ADRESSE + "/status", timeout=zeitlimit) as r:
            return json.loads(r.read() or b"{}")
    except (urllib.error.URLError, OSError, ValueError):
        return None


def bereit():
    s = status()
    return bool(s and s.get("bereit"))


def laeuft_prozess():
    p = _PROZESS["p"]
    return p is not None and p.poll() is None


def starten(wahl=None):
    """Startet den Sprachserver unsichtbar (wenn eingerichtet und nicht schon aktiv). True = laeuft/startet.
    Laeuft er mit einem anderen Modell, wird er neu gestartet."""
    modell = modell_name(wahl or STANDARD_MODELL)
    s = status()
    if s is not None or laeuft_prozess():
        aktuell = (s or {}).get("modell") or _PROZESS.get("modell")
        if not aktuell or aktuell == modell or not laeuft_prozess():
            return True                           # passt (oder fremder Server, den wir nicht anfassen)
        stoppen()
        time.sleep(1)
    if sys.platform != "win32" or not eingerichtet():
        return False
    o = ordner()
    ziel = o / "qwen_server.py"
    try:
        shutil.copyfile(server_quelle(), ziel)        # immer die Fassung, die zu dieser Jarvis-Version gehoert
    except OSError:
        if not ziel.exists():
            return False
    umgebung = dict(os.environ, HF_HOME=str(o / "hf"), PYTHONIOENCODING="utf-8")
    umgebung.pop("PYTHONPATH", None)
    umgebung.pop("PYTHONHOME", None)
    try:
        _PROZESS["p"] = subprocess.Popen(
            [str(python_pfad()), str(ziel), "--ordner", str(o), "--port", str(PORT), "--entwerfen",
             "--eltern", str(os.getpid()), "--modell", modell],
            cwd=str(o), env=umgebung, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=KEIN_FENSTER)
    except OSError:
        return False
    _PROZESS["modell"] = modell
    return True


def im_hintergrund_starten(wahl=None):
    threading.Thread(target=starten, args=(wahl,), daemon=True).start()


def stoppen():
    p = _PROZESS["p"]
    if p is not None and p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=5)
        except Exception:
            p.kill()
    _PROZESS["p"] = None


def teil(text, zeitlimit=120):
    """Ein Satzteil -> (wav-Pfad, []) wie stimme.edge_teil. Fehler -> Exception."""
    daten = json.dumps({"text": text}).encode("utf-8")
    anfrage = urllib.request.Request(ADRESSE + "/speak", data=daten, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(anfrage, timeout=zeitlimit) as r:
        wav = r.read()
    if len(wav) < 100:
        raise RuntimeError("Lokale Stimme lieferte keinen Ton.")
    pfad = os.path.join(tempfile.gettempdir(), f"jarvis_qwen_{time.time_ns()}_{threading.get_ident()}.wav")
    with open(pfad, "wb") as f:
        f.write(wav)
    return pfad, []


def zustand_text():
    """Kurzbeschreibung fuer die Einstellungen."""
    if sys.platform != "win32":
        return "Nur unter Windows mit NVIDIA-Grafikkarte."
    if not eingerichtet():
        return "Noch nicht eingerichtet."
    return status_text(status())


def status_text(s):
    if s is None:
        return "Eingerichtet, Sprachserver laeuft nicht (startet, sobald die Stimme gewaehlt ist)."
    if s.get("bereit"):
        dauer = ""
        if s.get("saetze"):
            dauer = f", letzter Satz: {s.get('sekunden')} s gerechnet fuer {s.get('audio_sekunden') or '?'} s Sprache"
            if s.get("audio_sekunden") and s.get("sekunden", 0) > s["audio_sekunden"]:
                dauer += " (langsamer als Echtzeit - dadurch Pausen; 'Schneller' probieren)"
        modell = " mit 0.6B" if "0.6B" in str(s.get("modell")) else (" mit 1.7B" if s.get("modell") else "")
        return f"Bereit auf {s.get('geraet') or '?'}{modell}{dauer}."
    if s.get("phase") == "fehler":
        return f"Fehler: {s.get('fehler', '')}"
    return f"Sprachserver {s.get('phase', 'startet')} ... (der erste Start dauert etwas)"
