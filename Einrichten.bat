@echo off
rem Einmalige Einrichtung von Felix unter Windows, technischer Teil. Ollama und die Sprachmodelle richtet Felix danach in der App ein.
rem shortcut: auf echtem Windows noch nicht getestet, nur die Mac-Einrichtung (Einrichten.command)
cd /d "%~dp0"
echo === Hallo, ich bin Felix! ===
echo Ich richte mich jetzt ein. Das dauert ein paar Minuten, danach oeffne ich mich von selbst.

if not exist "frontend\dist\index.html" (
  echo In diesem Ordner fehlt die Oberflaeche. Bitte eine fertige Version von Felix besorgen.
  pause
  exit /b 1
)

set "UV=%USERPROFILE%\.local\bin\uv.exe"
if not exist "%UV%" (
  echo Installiere uv, laedt Python und die Programmbibliotheken ...
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
)
if not exist "%UV%" (
  echo Das hat nicht geklappt. Ist das Internet verbunden?
  pause
  exit /b 1
)

cd backend
rem Python 3.12 liest unter Windows den Projektpfad (.pth) in der falschen Kodierung; mit Umlaut oder Akzent im Pfad
rem fehlt dann das Paket. PYTHONPATH umgeht das (auch fuer den Docling-Kindprozess).
set "PYTHONPATH=%CD%"
echo Installiere Programmbibliotheken, das dauert einige Minuten ...
"%UV%" sync --frozen --no-dev || (echo Die Installation ist fehlgeschlagen. & pause & exit /b 1)
"%UV%" run --no-sync studirag --setup || (pause & exit /b 1)

echo.
echo Fertig! Ich oeffne mich jetzt im Browser, den Rest machen wir zusammen.
echo Spaeter startest du mich mit Doppelklick auf start.bat in diesem Ordner.
start "" "%~dp0start.bat"
pause
