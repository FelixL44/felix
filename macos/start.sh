#!/bin/bash
# Startet Vivi aus dem App-Bundle (aufgerufen von MacOS/Vivi). Python, Bibliotheken und Versionen liegen unter
# ~/Library/Application Support/Vivi, im Bundle wird nie etwas geschrieben (sonst bräche die Signatur).
RES="$(cd "$(dirname "$0")" && pwd)"
SUPPORT="${VIVI_HOME:-$HOME/Library/Application Support/Vivi}"  # anderer Ordner nur für Tests
mkdir -p "$SUPPORT" "$HOME/Library/Logs"
exec >>"$HOME/Library/Logs/Vivi.log" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') Start"
# Fremde Python-Umgebungen (conda, venv) dürfen nicht hineinreden
unset VIRTUAL_ENV CONDA_PREFIX PYTHONPATH PYTHONHOME
# Aus dem Finder gestartet kennt eine App nur /usr/bin:/bin; die Claude-CLI (FEL-170) liegt meist hier
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
export VIVI_HOME="$SUPPORT" VIVI_UV="$RES/uv" UV_PYTHON_INSTALL_DIR="$SUPPORT/python" UV_CACHE_DIR="$HOME/Library/Caches/Vivi/uv" \
  UV_PYTHON_PREFERENCE=only-managed UV_NO_CONFIG=1 UV_NO_PROGRESS=1
PY="$("$VIVI_UV" python find 3.12 2>/dev/null)"
if [ -z "$PY" ]; then  # allererster Start: Python laden (~20 MB), danach zeigt der Starter eine Fortschrittsseite
  osascript -e 'display notification "Ich richte mich beim ersten Start ein. Gleich öffnet sich eine Seite mit dem Fortschritt." with title "Vivi."'
  if ! "$VIVI_UV" python install --no-bin 3.12; then  # nichts nach ~/.local/bin
    osascript -e 'display dialog "Vivi konnte sich nicht einrichten. Ist das Internet verbunden? Dann öffne Vivi bitte noch einmal." buttons {"OK"} default button 1 with title "Vivi." with icon caution'
    exit 1
  fi
  PY="$("$VIVI_UV" python find 3.12)"
fi
open -ga Ollama 2>/dev/null
exec "$PY" -I "$RES/launcher.py" --window
