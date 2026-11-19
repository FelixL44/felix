# Commit und Pull Request für Aufgaben 5 + 6

Diese Befehle sind für dich zum Ausführen vorbereitet. Der Agent hat weder committet noch gepusht oder einen PR erstellt.
Ausgangspunkt ist dein vorhandener Branch `feat/local-only-models`. Der neue PR baut darauf auf und zeigt nur Aufgaben 5 + 6.

```bash
cd /Users/FelixLick/01_Coding_Projects/01_private/02_business/vivi_psy_vienna
git switch -c feat/persistent-jobs-study-summaries

git add -- \
  IMPLEMENTATION_PLAN.md README.md TESTEN.md REVIEW_PROMPT.md \
  PR_DESCRIPTION_5_6.md GIT_PR_5_6.md \
  backend/studirag/cards.py backend/studirag/db.py \
  backend/studirag/glossary.py backend/studirag/jobs.py \
  backend/studirag/storage.py backend/studirag/summaries.py \
  backend/studirag/telemetry.py backend/tests/test_notes.py \
  backend/tests/test_cards.py backend/tests/test_jobs.py \
  backend/tests/test_local_only.py backend/tests/test_summaries.py \
  frontend/src/Cards.tsx frontend/src/Files.tsx \
  frontend/src/FolderTree.tsx frontend/src/Glossary.tsx \
  frontend/src/Jobs.tsx frontend/src/Summaries.tsx frontend/src/api.ts

git add -p backend/studirag/main.py
```

Bei `git add -p`: Die Änderungen für Import, Start/Beenden der Aufträge, `job_stop` und Summary-Router mit **y** übernehmen.
Den letzten Hunk mit dem Windows-Icon (`icon.ico` / `_open_window`) mit **n** auslassen. Er war schon vor diesem Auftrag vorhanden.

Deine vorher vorhandenen Änderungen an `CLAUDE.md`, `AGENTS.md`, `backend/pyproject.toml`, `backend/uv.lock`,
`backend/studirag/icon.ico` und am Windows-Icon-Hunk bleiben außerhalb dieses Commits. Verwende deshalb hier kein `git add .`.

```bash
git diff --cached --stat
git diff --cached
git commit -m "feat: persist learning jobs and add study summaries"
git push -u origin feat/persistent-jobs-study-summaries
gh pr create \
  --base feat/local-only-models \
  --head feat/persistent-jobs-study-summaries \
  --title "Persist learning jobs and add study summaries" \
  --body-file PR_DESCRIPTION_5_6.md
```

Falls Aufgaben 1–4 inzwischen vollständig in `main` gemergt sind, verwende beim PR `--base main`.
Die lokale Git-Historie zeigte beim Erstellen dieser Anleitung noch `feat/local-only-models` als passenden Vorgänger.
Der Gegencheck für **alle sechs Aufgaben** steht in `REVIEW_PROMPT.md`; er berücksichtigt auch die vier früheren Commits.
