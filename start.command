#!/bin/bash
# Startet Vivi und öffnet den Browser. Dieses Fenster offen lassen, solange du die App nutzt.
cd "$(dirname "$0")/backend" || exit 1
if [ ! -x .venv/bin/studirag ]; then
  echo "Vivi ist noch nicht eingerichtet. Bitte zuerst „Einrichten.command“ doppelklicken."
  read -rp "Zum Schließen Enter drücken …"; exit 1
fi
open -ga Ollama 2>/dev/null
exec .venv/bin/studirag
