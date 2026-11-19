# Unabhängiger Gegencheck: Félix, Aufgaben 1–6

Kopiere den folgenden Prompt in eine neue Sitzung eines anderen Modells mit Zugriff auf dieses Repository.

---

Prüfe die Umsetzung der sechs unten beschriebenen Aufgaben unabhängig und kritisch. Arbeite zunächst nur lesend;
du darfst Tests mit temporären Testdaten ausführen. Ändere keine Projektdateien, führe keine Git-Commits oder Pushes
aus und erstelle keinen PR. Nutze keine echten Studienunterlagen, lade keine Modelle herunter und sende keine Inhalte
an externe Dienste. Verwende ausschließlich synthetische oder freigegebene Daten aus `testdata/` und lokale Modelle.

Repository: `/Users/FelixLick/01_Coding_Projects/01_private/02_business/vivi_psy_vienna`.
Die App heißt **Félix.**; `studirag`, `STUDIRAG_*`, `~/StudiRAG` und `X-Studirag` bleiben aus Kompatibilitätsgründen intern bestehen.
Lies die geltenden `AGENTS.md`-Anweisungen und `IMPLEMENTATION_PLAN.md`. Die Aussagen im Plan sind zu prüfen,
nicht als Beweis zu übernehmen. Die Entwicklung erfolgt auf Apple Silicon; Zielgerät ist ein Intel-MacBook Pro 2019,
16 GB RAM, Safari/pywebview. Python 3.12, SQLite ohne ORM, LanceDB, React ohne Router/State-Library.

## Prüfbereich und Git-Historie

Vergleiche mit dem Stand **`3e0e2de` vor Aufgabe 1**. Die bisherige Historie:

- `cdbb060`: Chat mit ausgewählten Dateien.
- `5a2a1f3`: Chat-Antwort als Lernnotiz.
- `4c2f82f`: Unvollständige Modellausgabe erkennen.
- `0cdb8e3`: Nur lokale Modell-Endpunkte zulassen.
- Aufgaben 5 und 6 sind zum Zeitpunkt dieses Prompts Änderungen im Arbeitsverzeichnis; sie können inzwischen vom Nutzer committet sein.

Beginne mit `git status --short`, `git log --oneline` und `git diff 3e0e2de`.
**Lies zusätzlich neue, noch unversionierte Dateien**, denn `git diff` zeigt sie nicht:
insbesondere `backend/studirag/summaries.py`, `backend/tests/test_jobs.py`, `backend/tests/test_summaries.py`,
`frontend/src/Jobs.tsx` und `frontend/src/Summaries.tsx`.
Prüfe zusammenhängende Aufrufer und bestehende Helfer, nicht nur den Diff.

Bereits vorher vorhandene Änderungen an `CLAUDE.md`, `AGENTS.md`, `backend/pyproject.toml`, `backend/uv.lock`,
`backend/studirag/icon.ico` und der Windows-Icon-Hunk am Ende von `backend/studirag/main.py` gehören nicht zu diesen Aufgaben.
Die Import-, Router- und Job-Lifecycle-Änderungen in `main.py` gehören dagegen dazu.
Berichte Wechselwirkungen, aber rechne fremde Änderungen nicht dieser Umsetzung zu.

## Die sechs Aufgaben

1. **Chat mit ausgewählten Dateien.** Auswahl für neue Chats im gewählten Modul/Ordner oder über alle Module, Shortcut
   im Dateibaum, dauerhaft gespeicherte Auswahl. Die Suche muss Auswahl und bisherigen Ordnerbereich schneiden.
   Gelöschte, verschobene oder nicht mehr eingelesene Dateien dürfen den Chat niemals still auf andere Dokumente erweitern.
   Unbeschränkte bestehende Chats, Rückfragen, Quellen und Drei-/Fünf-Quellen-Limits müssen weiter funktionieren.

2. **Antwort als Notiz.** Fertige Chat-Antwort mit Frage, Formeln, Zitatziffern, Quellenbezeichnungen und KI-Hinweis
   im gewählten Modul speichern. Bestehenden Notiz-Editor öffnen; erst „Fertig“ indexiert den neuen Text.
   Prüfe Abbruch, mehrstufige Dialoge, Dateinamenskollisionen, Zielvalidierung und Schreibfehler ohne Verlust des Chats.

3. **Unvollständige Modellausgaben.** Ollama `done`/`done_reason` und OpenAI-kompatible `finish_reason`/`[DONE]`
   auswerten. Prüfe Limits, vorzeitiges EOF, Transportfehler, leere Antworten und gültiges JSON trotz Abbruchsignal.
   Teilantworten im Chat sollen mit Quellen und Warnung erhalten bleiben. Strukturierte Lernresultate müssen bei
   unvollständiger Ausgabe verworfen werden. Normale Antworten mit optional fehlender Abschlussursache sollen funktionieren.
   Prüfe auch Abbruch durch die Nutzerin und Freigabe von Streams/Verbindungen.

4. **Nur lokale Verarbeitung.** Modell-Endpunkte ausschließlich auf `127.0.0.1`, `localhost`, `[::1]` zulassen,
   `localhost` vor der Anfrage auf Loopback festlegen. Remote/LAN, URL-Zugangsdaten, Query/Fragment, Umgebungs-Proxies
   und Weiterleitungen dürfen keine Inhalte abfließen lassen. Alte gespeicherte Remote-Werte müssen vor jedem
   inhaltstragenden Aufruf blockiert werden: Chat, Embeddings, Karten, Glossar, Quiz und neue Zusammenfassungen.
   Setup, Warmup und Verbindungstests berücksichtigen. Lokale OpenAI-kompatible Server weiter erlauben.
   Opt-in-Statistik bleibt getrennt; sie darf keine Dokumenttexte, Dateinamen oder Modellfehlermeldungen aufnehmen.

5. **Aufträge nach Neustart.** Status und Fortschritt in SQLite statt Prozessspeicher. Beim Start/Beenden offene
   Aufträge als unterbrochen markieren. Kein automatisches Weiterarbeiten: expliziter Retry setzt nach dem letzten
   atomar gespeicherten Teil fort. Prüfe Ergebnisse und Fortschritt in derselben Transaktion, Dubletten,
   parallele Requests, alte Worker/Attempt-Nummern, Shutdown während einer Modellantwort, geänderte/gelöschte/verschobene
   Quellen, Modul-Kaskaden und ID-Wiederverwendung. Karten-/Glossar-Teilergebnisse und Polling-/Retry-Fehler müssen sichtbar bleiben.

6. **Lernzusammenfassungen.** Bei einer eingelesenen Datei alle vorhandenen Textabschnitte in begrenzten Paketen verarbeiten,
   in Lesereihenfolge und ohne die Stichprobenauswahl der Kartenfunktion. Teilresultate persistent speichern.
   Strukturierte Punkte mit gültigen Abschnittsnummern verlangen; Datei-/Seiten-/Folien-/Abschnittsbelege im Code erzeugen.
   Eindeutig als „References“, „Bibliography“ oder „Literaturverzeichnis“ gegliederte Teile direkt als Literaturverzeichnis
   kennzeichnen; aus ihren Titeln keine Befunde erzeugen lassen. Prüfe reine und gemischte Pakete und die Erkennungsgrenzen.
   Entwurf lokal speichern, Vorschau/Bearbeitung anbieten, ungespeicherte Änderungen vor Schließen schützen.
   Erst auf Wunsch als Markdown-Notiz speichern; doppelte Requests dürfen dieselbe Notiz nicht zweimal anlegen oder überschreiben.
   Schreibfehler müssen Job-Verknüpfung und Datei-/DB-Eintrag zurückrollen. Indexierung erst mit „Fertig“.

## Besonders kritisch prüfen

- Migration bestehender Datenbanken: alte Chats, Karten, Glossarbegriffe und Notizen bleiben intakt.
- Neue API-Eingaben, Ausgabeschemas, SQLite-Transaktionsgrenzen und Dateisystemfehler.
- Race Conditions zwischen Retry, Shutdown, Indexierung, Quelländerungen und verspäteten Modellresultaten.
- Zusammenspiel der sechs Funktionen: etwa ausgewählter Chat → Notiz → Zusammenfassung oder abgebrochene strukturierte Ausgabe → Retry.
- Frontend: Modulwechsel, stale Polling-Antworten, unmount, Fehlermeldungen, Doppelklicks, Tastatur, Dialogfokus,
  Escape, Dark Mode, Safari/pywebview-Kompatibilität und Wiederöffnen gespeicherter Ergebnisse.
- Behauptete Abdeckung gegenüber wirklicher Prüfung: Mocks beweisen keine fachliche Qualität und kein Verhalten auf Intel.
- Neue Abhängigkeiten, unnötige Komplexität und Änderungen außerhalb des vereinbarten Umfangs.

Bekannte Grenzen sind keine automatisch neuen Bugs: Ein lokaler Server kann seinerseits Inhalte weiterleiten;
das kann die App nicht kontrollieren. Gültige Quellenbezeichnungen beweisen keine inhaltliche Belegtreue.
Zusammenfassungen bearbeiten alle **indexierten** Texte, nicht Inhalte, die OCR/Docling gar nicht erkannt hat.
Die Ausgabe besteht aus Teilzusammenfassungen ohne zusätzlichen globalen Verdichtungslauf und kann lang sein.
Bibliografien mit anderen oder fehlenden Überschriften können weiter ans Modell gelangen.
Neustarts wiederholen nur den noch nicht abgeschlossenen Teil; Aufträge aus alten Versionen waren nicht persistent.

## Tests

Aus `backend/`: `uv run pytest -q` (oder vorhandene `.venv/bin/python -m pytest -q`),
schnell: `uv run pytest -q -m "not slow"`.
Aus `frontend/`: `npm test`, `npm run lint`, `npm run build`.
Keine Installation oder Änderung an Lockfiles nötig. Bei blockierten lokalen Testservern oder Apple-Vision-OCR
den Sandbox-Grund benennen; keinen echten Produktfehler daraus ableiten. Nicht bestandene oder ausgelassene Prüfungen
explizit nennen. Handtests stehen in `TESTEN.md`.

## Gewünschtes Ergebnis

Beginne mit konkreten Findings, sortiert nach Schweregrad. Für jedes Finding:
Datei und Zeile, reproduzierbarer Fall, tatsächliches gegenüber erwartetem Verhalten, Folge für die Nutzerin
und kleinster sinnvoller Fix. Markiere belegte Fehler, Vermutungen und fehlende Testabdeckung klar getrennt.
Dann kurze Bewertung pro Aufgabe (erfüllt/teilweise/fehlerhaft), ausgeführte Checks mit Resultat und offene
Hardware-/Browserprüfungen. Wenn du nichts findest, sage das und nenne trotzdem die Grenzen deiner Prüfung.
Keine Änderungen vornehmen, bis ich die Findings geprüft und ausdrücklich einen Fix beauftragt habe.
