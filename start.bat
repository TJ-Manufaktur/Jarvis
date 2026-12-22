@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Jarvis Start ===
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version
if errorlevel 1 (
  echo.
  echo FEHLER: Python wurde nicht gefunden.
  echo Bitte Python 3.12 von python.org installieren und dabei "Add python.exe to PATH" anhaken.
  pause
  exit /b 1
)
if not exist venv\Scripts\python.exe (
  echo Erster Start: richte Python-Umgebung ein ...
  %PY% -m venv venv
)
if not exist venv\Scripts\python.exe (
  echo FEHLER: Python-Umgebung konnte nicht erstellt werden.
  pause
  exit /b 1
)
venv\Scripts\python.exe -m pip install -q --upgrade pip
venv\Scripts\python.exe -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo FEHLER bei der Installation der Grundpakete. Siehe Meldungen oben.
  pause
  exit /b 1
)
for /f %%p in (optional.txt) do (
  venv\Scripts\python.exe -m pip install -q "%%p" || echo HINWEIS: %%p konnte nicht installiert werden - Jarvis laeuft trotzdem, nur ohne diese Funktion.
)
if "%1"=="debug" (
  venv\Scripts\python.exe assistent.py
  pause
) else (
  start "" venv\Scripts\pythonw.exe assistent.py
)
