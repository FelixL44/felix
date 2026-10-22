#!/bin/bash
# Einmalige Einrichtung von Félix, technischer Teil (Python und Lesemodelle). Ollama und die Sprachmodelle richtet
# Félix danach selbst in der App mit ihr ein.
cd "$(dirname "$0")" || exit 1
pause() { read -rp "Zum Schließen Enter drücken …"; }
echo "=== Hallo, ich bin Félix! ==="
echo "Ich richte mich jetzt ein. Das dauert ein paar Minuten, danach öffne ich mich von selbst."
echo

# macOS markiert heruntergeladene Dateien; ohne die Markierung startet die App später ohne Rückfragen
xattr -dr com.apple.quarantine . 2>/dev/null

if [ ! -f frontend/dist/index.html ]; then
  echo "In diesem Ordner fehlt die Oberfläche (frontend/dist). Bitte eine fertige Version von Félix besorgen."
  pause; exit 1
fi

UV="$HOME/.local/bin/uv"
if [ ! -x "$UV" ]; then
  echo "Installiere uv (lädt Python und die Programmbibliotheken) …"
  curl -LsSf https://astral.sh/uv/install.sh | sh || { echo "Das hat nicht geklappt. Ist das Internet verbunden?"; pause; exit 1; }
fi

cd backend || exit 1
echo "Installiere Programmbibliotheken (einige Minuten) …"
"$UV" sync --frozen --no-dev || { echo "Die Installation ist fehlgeschlagen."; pause; exit 1; }
"$UV" run --no-sync studirag --setup || { pause; exit 1; }

echo
echo "Fertig! Ich öffne mich jetzt, den Rest machen wir zusammen."
echo "Später startest du mich mit einem Doppelklick auf „Félix.“ in diesem Ordner."
echo "Tipp: Zieh „Félix.“ in dein Dock, dann bin ich immer griffbereit."
open "../Félix..app"
pause
