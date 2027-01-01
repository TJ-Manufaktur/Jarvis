@echo off
chcp 65001 >nul
REM Baut Jarvis lokal (Ordner dist\Jarvis) - normalerweise macht das GitHub automatisch
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if not exist venv\Scripts\python.exe %PY% -m venv venv
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\python.exe -m pip install -r requirements.txt -r optional.txt pyinstaller
venv\Scripts\python.exe -c "import openwakeword.utils as u; u.download_models(['hey_jarvis'])"
venv\Scripts\python.exe -c "import stimmprofile as s; s.modell_sicherstellen([], 'modelle')"
venv\Scripts\python.exe -c "import wortsuche as w; w.modell_sicherstellen([], 'modelle')"
venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --name Jarvis --icon icon.ico ^
  --add-data "wallpaper;wallpaper" --add-data "icon.ico;." --add-data "modelle;modelle" --add-data "testdaten;testdaten" --add-data "sprachserver;sprachserver" ^
  --collect-data customtkinter --collect-all openwakeword --collect-all onnxruntime ^
  --collect-all pvporcupine --collect-all edge_tts --collect-all speech_recognition ^
  --hidden-import pyttsx3.drivers --hidden-import pyttsx3.drivers.sapi5 ^
  --hidden-import pystray._win32 --hidden-import psutil --hidden-import updater --hidden-import selbstausbau --hidden-import persoenlichkeit --hidden-import spotify --hidden-import spotify_test --collect-all pycaw --hidden-import comtypes.stream ^
  --hidden-import alltag --hidden-import alltag_test --hidden-import medien --hidden-import medien_test --hidden-import schnell --hidden-import audiogeraete --hidden-import spracherkennung --hidden-import ablage --hidden-import sichern --hidden-import waechter --hidden-import datenschutz --hidden-import teilen --hidden-import extras_test --hidden-import tarfile --hidden-import bz2 --collect-all qrcode --hidden-import boxen --hidden-import boxen_test --hidden-import kochen --hidden-import pakete --hidden-import fehlerbericht --hidden-import imaplib --hidden-import email.header --hidden-import email.utils --hidden-import miniaudio --hidden-import _miniaudio --hidden-import _cffi_backend --hidden-import wave --hidden-import zoneinfo --hidden-import stimmprofile --collect-all sherpa_onnx --hidden-import chatgpt_abo --hidden-import chatgpt_test --hidden-import bedienen --collect-all uiautomation --hidden-import skills --hidden-import lively --hidden-import kalender --hidden-import wortsuche --hidden-import wortsuche_test --collect-all sentencepiece --hidden-import twitch --hidden-import twitch_test --hidden-import aiohttp.web --hidden-import kalender_test --collect-all icalendar --collect-all recurring_ical_events --collect-all x_wr_timezone --collect-data tzdata --hidden-import dateutil.rrule --hidden-import csv --hidden-import sqlite3 --hidden-import xml.etree.ElementTree --hidden-import calendar --hidden-import statistics --hidden-import uuid --hidden-import zipfile --hidden-import stimme --hidden-import stimme_test --hidden-import lokale_ki --hidden-import lokale_ki_test --hidden-import bildaufnahme --hidden-import mauskalibrierung --hidden-import klang --hidden-import qwen_stimme --hidden-import qwen_stimme_test --hidden-import modellwahl --hidden-import modellwahl_test --hidden-import kern --hidden-import kern_test --hidden-import freigabe --hidden-import freigabe_test --hidden-import gedaechtnis_import --hidden-import gedaechtnis_import_test --hidden-import oberflaeche --hidden-import gespraeche --hidden-import gespraeche_test ^
  assistent.py
echo.
echo Selbsttest:
start /wait "" dist\Jarvis\Jarvis.exe --selftest
type "%TEMP%\jarvis_selftest.txt"
echo.
echo Fertig: dist\Jarvis\Jarvis.exe
pause
