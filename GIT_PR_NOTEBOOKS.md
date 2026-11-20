# Notebooks und YouTube: Commit und PR

Die Änderungen liegen bereits auf dem lokalen Branch `feat/notebooks-youtube`, ausgehend von `main` bei `5e556e1`.
Der Agent hat weder committet noch gepusht oder einen PR erstellt. Diese Befehle führst du selbst aus.

```bash
cd /Users/FelixLick/01_Coding_Projects/01_private/02_business/vivi_psy_vienna
git status --short --branch
git diff --check

git add -- \
  AGENTS.md CLAUDE.md README.md TESTEN.md NOTEBOOK_PLAN.md THIRD_PARTY_NOTICES.md \
  PR_DESCRIPTION_NOTEBOOKS.md GIT_PR_NOTEBOOKS.md \
  backend/pyproject.toml backend/uv.lock \
  backend/studirag/chat.py backend/studirag/db.py backend/studirag/main.py \
  backend/studirag/notebooks.py backend/studirag/youtube.py \
  backend/studirag/storage.py backend/studirag/telemetry.py \
  backend/tests/test_notebooks.py backend/tests/test_youtube.py \
  frontend/src/App.tsx frontend/src/Chat.tsx frontend/src/Notebooks.tsx frontend/src/api.ts

git diff --cached --stat
git diff --cached
git commit -m "feat(notebooks): add workspaces and YouTube transcripts"
git push -u origin feat/notebooks-youtube
gh pr create --repo FelixL44/felix \
  --base main \
  --head feat/notebooks-youtube \
  --title "feat(notebooks): add workspaces and YouTube transcripts" \
  --body-file PR_DESCRIPTION_NOTEBOOKS.md
```

Der PR zielt ausdrücklich auf **main**. Prüfen und mergen kannst du ihn anschließend selbst auf GitHub.
Danach lokal aktualisieren:

```bash
git switch main
git pull --ff-only origin main
git status --short --branch
```

## Lokal starten / anderer Checkout

In diesem Arbeitsverzeichnis wurden die neue Python-Abhängigkeit installiert und die Oberfläche gebaut.
Bei einem anderen Checkout oder nach dem Update einer bestehenden Installation ist beides erneut nötig:

```bash
cd /Users/FelixLick/01_Coding_Projects/01_private/02_business/vivi_psy_vienna/backend
uv sync --frozen
cd ../frontend
npm ci
npm run build
cd ../backend
STUDIRAG_DATA=/tmp/felix-notebook-test STUDIRAG_PORT=8766 uv run studirag
```

Die letzte Zeile startet eine Testablage. Verwende dort nur Testdaten aus `testdata/`.
Die neue Funktion steht links unter **Notebooks**. Schrittweise Prüfungen und Grenzen stehen in `TESTEN.md` und `NOTEBOOK_PLAN.md`.
