# Félix. (intern: Studi-RAG)

Die App heißt für Nutzerinnen **Félix.** („Félix“ in #7845CC, „.“ in #00F5D4; im Fließtext „Félix“ ohne Punkt). Intern bleiben Paket `studirag`, Datenordner `~/StudiRAG`, `STUDIRAG_*`-Variablen und Header `X-Studirag`, damit vorhandene Daten weiter funktionieren.

Lokaler Studienassistent für eine Psychologie-Studentin (keine Entwicklerin). Ablage für Uni-Unterlagen plus Chat über die eigenen Dokumente. **Kein lokaler Dokumentinhalt darf den Rechner verlassen** (Uni-Vorgabe): Verarbeitung und Sprachmodell laufen lokal. Zusätzlich erlaubt: ausdrücklich gestarteter Abruf öffentlicher YouTube-Untertitel (nur Video-ID/YouTube-Protokolldaten, nie lokale Inhalte) sowie anonyme Nutzungsstatistik an PostHog EU, nur mit Zustimmung (siehe „Statistik-Versand“).

- Entwickelt wird **nur mit Testdaten** unter `testdata/` (selbst erzeugt oder Open Access mit CC-BY). Nie nach echten Unterlagen fragen.
- Zielrechner: MacBook Pro 2019, Intel i9, 16 GB, Safari. Entwicklungsrechner: Apple Silicon (M5).

## Befehle

```bash
# Backend (aus backend/)
uv run studirag --setup                                  # einmalig mit Internet: Docling-Modelle, Tokenizer (Ollama-Modelle lädt die App)
uv run pytest -q                                         # alle Tests (inkl. echter Docling-Indexierung, ~30 s)
uv run pytest -q -m "not slow"                           # schnell, ohne Docling
uv run studirag                                          # App starten, öffnet den Browser (http://127.0.0.1:8765)
uv run studirag --window                                 # im eigenen App-Fenster (pywebview)
uv run uvicorn --factory studirag.main:create_app --reload --port 8765   # Entwicklung mit Auto-Reload
STUDIRAG_DATA=/tmp/studirag-test uv run studirag         # anderes Datenverzeichnis (Standard ~/StudiRAG)
STUDIRAG_PORT=8766 uv run studirag                       # anderer Port (wenn 8765 belegt ist)
uv run python ../testdata/make_testdata.py               # Testdaten neu erzeugen
uv run python scripts/eval_search.py [--fresh] [-v]      # Suchqualität: Anteil Fragen mit richtiger Stelle in den Top 5 (braucht Ollama)
uv run python scripts/ask.py --modell qwen2.5:7b         # Chat im Terminal gegen die laufende App
uv run python scripts/tempotest.py --modelle a,b [--nur-cpu] [--threads N]   # Tempo: Einlesen, Embeddings, Antwortzeit

# Frontend (aus frontend/)
npm run dev      # Vite auf :5173, leitet /api an :8765 weiter
npm run build    # nach frontend/dist, das FastAPI dann selbst ausliefert
```

Hat die Shell ein fremdes `VIRTUAL_ENV` gesetzt, warnt uv nur und nimmt trotzdem `backend/.venv`.

Offline-Nachweis inklusive nativem Code: App unter `sandbox-exec` mit einem Profil starten, das `network-outbound` außer `localhost` verbietet, dann Testdaten hochladen (am 21.10.2026 durchgelaufen, vor dem Statistik-Versand). Seitdem darf mit Zustimmung `eu.i.posthog.com` dazukommen; ohne Netz versucht Félix es still später.

Testinstanz mit Zustimmung, aber ohne Versand an den echten PostHog: `STUDIRAG_POSTHOG_KEY= STUDIRAG_DATA=… STUDIRAG_PORT=8766 uv run studirag` (leerer Schlüssel = nichts senden).

## Struktur

```
backend/studirag/   main.py (App, Middleware, Start), api.py (Routen), storage.py (Ablage), db.py (SQLite + Migrationen),
                    indexing.py (Worker, Docling, Chunking), search.py (LanceDB, Suche), providers.py (Ollama/OpenAI-kompatibel),
                    settings.py (Einstellungen + Verbindungstest), chat.py (Chats, Prompt, Streaming),
                    cards.py (Karteikarten), glossary.py (Glossar), quiz.py („Frag mich ab“),
                    jobs.py (Hintergrundaufträge ans Modell + gemeinsame Helfer für Karten/Glossar),
                    notebooks.py (Arbeitsplätze im Modul, Quellen-/Notizverknüpfungen), youtube.py (gezielter Untertitelimport),
                    onboarding.py (Einrichtung in der App: Ollama-Status, Modelle laden mit Fortschritt),
                    telemetry.py (anonyme Nutzungsdaten: Positivliste EVENTS, Tracker, Systeminfo)
backend/tests/      pytest; conftest: Netzsperre für alle Tests, Papierkorb → Temp-Ordner, Fake-Embeddings, Docling im Testprozess
testdata/           make_testdata.py erzeugt Beispiel-Unterlagen in allen Formaten (Ordner = Module zum Reinziehen),
                    dazu 4 PLOS-ONE-Paper (CC BY 4.0, siehe QUELLEN.md); questions.json = Fragen mit erwarteter Datei/Seite
backend/scripts/    eval_search.py indexiert testdata/ nach testdata/.eval/ (wiederverwendet) und misst die Suche
frontend/src/       App.tsx (Hülle: Seitenleiste, Suchfeld, Status-Polling, Banner, Viewer, Farbschema), Files.tsx, FolderTree.tsx,
                    Chat.tsx, Cards.tsx (+ useJobs, fileOptions, CardEditor), Quiz.tsx, Glossary.tsx, Search.tsx,
                    Onboarding.tsx (Félix: Begrüßung, Einrichtung, Rundgang; Memojis in public/felix/),
                    Settings.tsx, Viewer.tsx (+ FileView), Dialog.tsx, api.ts, reward.ts (Töne, Konfetti),
                    Markdown.tsx (gemeinsame Darstellung: Listen, Überschriften, fett, Formeln), Notes.tsx (Mitschreiben), Inbox.tsx (Eingang),
                    Feedback.tsx (Félix fragt nach), index.css (Dunkelmodus-Palette)
Tempotest.command   Tempotest zum Doppelklick (lädt qwen2.5:3b als Vergleich zu qwen2.5:7b); Ausgabezeile TEMPOTEST … zurückschicken lassen
Einrichten.command  einmalige Einrichtung (Quarantäne entfernen, uv, uv sync --frozen --no-dev, studirag --setup), öffnet danach die App
Einrichten.bat      dasselbe für Windows; start.bat/Einrichten.bat setzen PYTHONPATH (siehe Entscheidungen)
release.sh          baut release/Felix-<Datum>.zip für Tester (ohne Entwicklerdateien, Testdaten, .git); TESTEN.md liegt bei
Félix..app          Mini-App-Bundle (Finder zeigt „Félix.“): Shell-Skript Contents/MacOS/Felix startet backend/.venv/bin/studirag --window per exec (Log: ~/Library/Logs/Felix.log). Symbol: studirag/icon.png → AppIcon.icns per sips/iconutil
start.command, start.bat   Start im Browser
frontend/public/pdfjs/   pdf.js 6.4.299 (legacy build), unverändert aus dem GitHub-Release, ohne Sourcemaps
```

Daten: `<Datenverzeichnis>/Module/<Modul>/<Ordner>/…` (normale Dateien), intern `<Datenverzeichnis>/.studirag/` (`studirag.db`, `index/` = LanceDB, `cache/` = Docling-Ergebnisse je Datei-Hash). Sichern = den ganzen Ordner kopieren.

## Entscheidungen

- **Ein Modul ist ein Ordner mit `parent_id NULL`**: eine Tabelle `folders`, ein Baum. Neue Module bekommen „Vorlesungsfolien“, „Paper“, „Notizen“.
- **Die Platte ist die Quelle der Wahrheit, SQLite spiegelt sie.** Jede Änderung: DB-Änderung und Dateisystem-Operation in einer Transaktion, die Dateisystem-Operation zuletzt (schlägt sie fehl, wird zurückgerollt). Beim Start und per „Neu einlesen“ gleicht `Store.reconcile()` Änderungen aus dem Finder ab; unveränderte Einträge behalten ihre ID. Einen Live-Dateiwächter gibt es nicht.
- **Im Finder umbenannt/verschoben = dieselbe ID** (sonst löschte die Kaskade Karten, Glossar und Chats des Moduls; nachgestellt 24.10.2026). Ordner: fehlt auf der Platte, am selben Platz neuer Ordner mit mindestens einem gleichen Dateinamen (oder beide ohne Dateien) → nur Name ändern. Dateien: gleiche Endung, Größe, Änderungszeit (+ Hash, falls indexiert) → `folder_id`/Name ändern, Index bleibt. Grenze: Dateien aus einem im Finder aufgelösten Ordner kommen als neue zurück.
- **Namen**: NFC-normalisiert (macOS liefert teils NFD), Groß/Klein-unabhängig eindeutig (`COLLATE NOCASE`), keine Windows-verbotenen Zeichen. Eingetippte Namen werden abgelehnt, bei Uploads werden verbotene Zeichen durch `_` ersetzt. Gleicher Name beim Upload ergibt „Name (2).pdf“, außer der Inhalt ist auch gleich (Ordner erneut hineingezogen): dann bleibt es bei der vorhandenen Datei. Versteckte Dateien (`.DS_Store`, `~$…`) werden ignoriert.
- **Löschen = System-Papierkorb** (`send2trash`), nach Bestätigungsdialog.
- **Sicherheit trotz localhost**: `TrustedHostMiddleware` (nur 127.0.0.1/localhost, gegen DNS-Rebinding). Schreibende Requests brauchen den Header `X-Studirag: 1` (gegen CSRF). Rohdateien werden mit `CSP: sandbox` + `nosniff` ausgeliefert.
- **PDFs im eigenen pdf.js-Viewer** (`/pdfjs/web/viewer.html?file=…#page=N`), weil Safari bzw. WebKit `#page` im eingebauten Viewer ignoriert.
- **Fundstelle markiert** (Quellen aus Chat und Suche; Karten/Glossar kennen nur die Seite): `quoteOf()` in api.ts nimmt die ersten 8 Wörter der längsten Zeile des Abschnitts (Fließtext statt Kopfzeile/Bildunterschrift; Aufzählungszeichen und doppelte Nummern wie „9. 23 .“ ab; Zeilen mit zusammengeklebten Wörtern nur zur Not). PDF: `#page=N&search=…&phrase=true` (pdf.js markiert und springt hin). Office/Text: Félix markiert ab der Stelle bis Zeilenende und scrollt dorthin. Gemessen 24.10.2026 mit Test-Harness gegen pdf.js: 21/21 Stellen in PDFs mit Textebene markiert (eine auf der Folgeseite, wo der Satz wirklich steht); eingescannte PDFs ohne Textebene (2) nur Seite.
- **Desktop-App = pywebview-Fenster** um dieselbe Web-App (kein Swift, weil Docling und LanceDB nur Python können). Eigene Dialoge statt `window.prompt/confirm`, weil die in WebKit-Fenstern unzuverlässig sind.
- **Kein ORM, kein Router, keine State-Library**: sqlite3 aus der Standardbibliothek, Frontend lädt nach jeder Änderung `/api/tree` neu.
- **Windows + Sonderzeichen im Pfad** (z. B. Ordner „Félix“, Benutzer „Jürgen“): Python 3.12 liest die `.pth`-Datei der editierbaren Installation in der Windows-Kodierung (cp1252, erst 3.13 nimmt UTF-8) → `ModuleNotFoundError: studirag` (beim Vater des Auftraggebers aufgetreten, 21.10.2026). Deshalb setzen die .bat-Skripte `PYTHONPATH` auf `backend` (gilt auch für den Docling-Kindprozess; auf dem Mac mit absichtlich kaputter .pth nachgestellt: Start, Einlesen, Suche ok). Zusätzlich heißt der Ordner im Release-ZIP „Felix“ ohne Akzent.
- **Python 3.12 fest.** `uv.lock` muss auch auf dem Intel-Mac installierbar sein (`[tool.uv] required-environments`). Dort gibt es PyTorch nur bis 2.2.2, daraus folgen Plattform-Marker in `pyproject.toml`: `numpy<2`, `pyarrow<26` (verlangt sonst zur Laufzeit numpy 2, ohne es zu deklarieren), `transformers<5` (schaltet PyTorch < 2.4 still ab, dann scheitern PDFs), LanceDB 0.25. PEP-508-Marker kennen kein `not`, das Gegenteil wird ausgeschrieben.
- **Intel-Stack testen** (auf dem M5 unter Rosetta, vor jeder Änderung an Abhängigkeiten):
  `UV_PROJECT_ENVIRONMENT=/tmp/venv-x86 uv sync --frozen --python cpython-3.12-macos-x86_64-none && /tmp/venv-x86/bin/python -m pytest -q`
  Am 21.10.2026: 26/26 grün, Ende-zu-Ende-Lauf mit Kindprozess und Ollama ebenfalls; nach Prio 1–5 und Félix-Begleiter: 83/83 auf beiden Stacks.

### Indexierung (M2)

- **Warteschlange = `files.status`** (`pending → processing → done | error`, andere Formate `unsupported`). Ein Worker-Thread arbeitet sie ab; beim Start wird `processing` auf `pending` zurückgesetzt.
- **Docling läuft in einem Kindprozess** (`ProcessPoolExecutor`, spawn, `max_tasks_per_child=25` gegen Speicherwachstum). Stürzt er ab, wird die Datei mit Meldung als Fehler markiert und ein neuer Prozess gestartet.
- **Docling-Ergebnis wird je Datei-Hash gecacht** (`cache/<sha256>.json`): neu chunken/einbetten ohne neues OCR, gleiche Datei an zwei Orten nur einmal lesen. Verwaiste Cache-Dateien werden nicht aufgeräumt.
- **Änderungserkennung**: Beim Abgleich wird nur bei geändertem Datum/Größe gehasht; gleicher Hash wie indexiert → nicht neu verarbeiten.
- **Chunks speichern nur `file_id`, Seite, Überschrift, Text, Vektor.** Modul, Ordner, Dateiname und Typ kommen beim Suchen aus SQLite. Umbenennen und Verschieben ändern den Index deshalb nie. Bewusste Abweichung vom Wortlaut der Spezifikation („Metadaten im Chunk“), gleiche Funktion.
- **Löschen**: Trigger `files_deleted` schreibt jede gelöschte Datei (auch per Ordner-Kaskade oder Abgleich) nach `deleted_files`, `Index.purge()` entfernt die Chunks sofort nach dem Request.
- **Chunking**: `HybridChunker` mit bge-m3-Tokenizer, `merge_peers=False`. Kleine Stücke fasse ich selbst zusammen, aber **nur innerhalb derselben Seite und Überschrift** (bis 600 Tokens), sonst stimmt die Seitenzahl nicht (Docling hatte Scan-Seiten und Excel-Blätter zusammengelegt). Überlappung (~300 Zeichen) ebenfalls nur innerhalb einer Seite. Text = Überschriften + Inhalt.
- **Seiten**: PDF/Bild = Seite, PPTX = Folie, XLSX = Blatt; DOCX/MD/HTML/TXT haben keine (`page = NULL`, Überschrift statt Seite).
- **OCR**: macOS → Apple Vision (`ocrmac`, de/en, lokal); andere Systeme → RapidOCR (schwächer bei Umlauten). RapidOCR rechnet mit `onnxruntime`, das weder Docling noch rapidocr mitbringen; eigene Abhängigkeit nur außerhalb macOS (fehlte bis 26.10.2026: unter Windows scheiterte jedes PDF mit „Die Datei konnte nicht gelesen werden …“, im Konsolenfenster `ImportError: onnxruntime is not installed`).
- **Alte Office-Formate** (.doc/.ppt/.xls) wandelt Docling selbst per LibreOffice um; fehlt es, gibt es eine verständliche Fehlermeldung.
- **TXT** geht als Markdown an Docling; erst UTF-8, sonst cp1252 (alte Windows-Dateien).
- **Ollama aus oder Modell fehlt** → Indexierung pausiert (`/api/status` → `problem`), Dateien bleiben `pending`, neuer Versuch alle 15 s. Fehlende Docling-Modelle ebenso.
- **Offline**: `create_app` setzt `HF_HUB_OFFLINE`/`TRANSFORMERS_OFFLINE`; Modelle kommen nur per `--setup`. LanceDB-OpenTelemetry ist opt-in und bleibt aus.

### Suche (M3)

- **Hybrid in LanceDB**: Vektor (Kosinus, exakt, kein ANN-Index) + BM25, fusioniert mit dem eingebauten `RRFReranker`, je 100 Kandidaten. Bereich (Modul/Ordner samt Unterordnern) wird über SQLite zu `file_id IN (…)` als Vorfilter.
- **Volltextindex sprachneutral**: kein Stemming, keine Stoppwörter im Index, ASCII-Folding an (Ä = A, é = e). Deutsches oder englisches Stemming brachte gemessen nichts.
- **Füllwörter fliegen aus der Volltext-Anfrage** (`STOPWORDS`, de+en). Ohne den Filter traf BM25 bei deutschen Fragen nur „die/der/wie“ in deutschen Dokumenten und verdrängte gute Treffer. Erst mit dem Filter rankt LanceDB 0.25 (Intel) genauso gut wie 0.40. Nur Füllwörter → reine Vektorsuche.
- `create_fts_index` ist veraltet, der Nachfolger `create_index(config=FTS())` fehlt aber in 0.25; die Warnung wird an der Stelle unterdrückt. Kein `.select()` bei der Hybridsuche, sonst loggt Lance bei jeder Suche Warnungen.
- **Messung** (42 Fragen, davon 9 Stichwort-/Autorenanfragen, 223 Chunks): **93 % Top 5 auf ARM und Intel**, MRR 0,82. Nur Vektorsuche: 90 % und 2 der 9 Namen verfehlt; deshalb hybrid. Chunkgröße 500 = 800 (500 gewählt: kürzere Chat-Prompts), 600: 88 %. Suche dauert ~30 ms (M5).
- Bekannte Fehltreffer: freie Umschreibungen mit starken thematischen Ablenkern (Bystander-Tafelbild bei „große Gruppe“, Zufallszuteilung bei Mallinson vs. Zimbardo-Mitschrift). Fragen wurden nicht umformuliert, um besser auszusehen.

### Chat und Modelle (M4)

- **Provider** = Klasse mit `list_models()` und `chat_stream()` in `providers.PROVIDERS`: `Ollama` (`/api/chat`, `think: false`, `keep_alive: 30m`, `num_ctx`) und `OpenAICompatible` (`/chat/completions`, SSE). Getestet wird der zweite echt gegen Ollamas `/v1`. Verbindungs- und Modellfehler werden **vor** dem ersten Token zu `ProviderError` mit deutscher Meldung (Karten/Glossar/Abfrage: HTTP 503; Chat: `error`-Ereignis nach den Quellen, siehe unten).
- **Embeddings immer über Ollama**, unabhängig vom Chat-Provider (sonst gingen beim Indexieren ganze Dokumente an den externen Server). `remote_warning` in `/api/settings`, sobald Ollama oder der Chat-Server nicht lokal ist.
- **Einstellungen** in SQLite (`settings`, JSON-Werte, `DEFAULTS` in settings.py). API-Schlüssel wird nie zurückgegeben. Neues Embedding-Modell → 409, bis `confirm_reindex: true`; dann `Indexer.reindex_all()`: Index leeren, alles `pending` (Docling-Cache spart das Lesen). `Index.generation` verwirft Vektoren, die noch mit dem alten Modell berechnet wurden.
- **Chat**: Suche (5 Quellen, Bereich = Ordner oder Modul des Chats) → Prompt mit nummerierten Quellen → NDJSON-Stream `sources`, `token`…, `done`/`error`. **`sources` geht sofort raus, erst danach wird das Modell angefragt**: Ollama schickt bis zum ersten Wort nicht einmal Header (gemessen 24.10.2026), auf dem i9 1–3 min; so liest sie in der Zeit schon die Fundstellen. Folge: Ollama aus = HTTP 200 mit `sources`, `error` (kein 503); die Oberfläche nimmt dann Frage und Platzhalter zurück. Die Nachricht der Nutzerin wird erst mit dem ersten Wort gespeichert; Teilantworten bei Abbruch bleiben erhalten. Keine Quellen im Bereich → feste Antwort ohne Modellaufruf. Modell pro Modul über `folders.chat_model`.
- **Zitate**: Das Modell schreibt [1], [2]; jede Quelle trägt ihr Label („Datei, S. x“ / „Folie x“ / „Blatt x“ / „Abschnitt „…““).
- **Chinesisch-Schutz**: qwen2.5:7b schrieb beim Auftraggeber (24.10.2026, englisches Skript) mitten in die deutsche Antwort Chinesisch und wiederholte einen Absatz; mit den Testdaten nicht nachstellbar (0/20). Darum „Antworte auf Deutsch.“ zusätzlich am Ende der Frage, und `providers.FOREIGN_SCRIPT` (chinesische Schriftzeichen): Chat bricht ab und fängt einmal neu an (`restart`-Ereignis, Oberfläche leert die Antwort, Frage wird nur einmal gespeichert), Karten/Glossar überspringen den Eintrag, Abfrage nimmt einen neuen Versuch, Bewertung lässt die Rückmeldung weg.
- **Rückfragen**: Suche mit vorheriger + aktueller Frage; im Prompt steht „Vorige Frage: …“ ausdrücklich (ohne das erkannte qwen2.5:7b Rückfragen nicht). Kein eigener Umformulierungs-Aufruf (zu langsam auf Intel). **Frühere Antworten gehen nicht mehr mit** (seit Pilot 25.10.2026: bei unabhängigen Fragen schrieb qwen2.5:7b die vorige Antwort ab und ergänzte Wissen von außen). Gemessen auf den Testdaten, je 5 Läufe: Wiederholung 3 → 0, erfundene Varianz-Formel 5 → 0, echte Rückfragen 8/10 → 10/10. Preis: Vage Fragen („Und wann korreliert etwas?“) bekommen jetzt ehrlich „nichts gefunden“ statt einer Antwort mit Außenwissen; „Wann ist eine Korrelation groß?“ wird beantwortet. Eine strengere Regel („Wiederhole nie …“) und die vorige Frage als Klammerzusatz waren schlechter (mehr „nichts gefunden“, Rückfragen 5/10). Kürzere Prompts sparen auf dem i9 zusätzlich Wartezeit.
- **Kopieren**: Knopf unter jeder Antwort (Antwort + zitierte Quellen), weil pywebview im App-Fenster das Rechtsklick-Menü leert (`willOpenMenu` ohne Debug); ⌘C nach Markieren geht über das Bearbeiten-Menü. `navigator.clipboard`, sonst verstecktes Textfeld + `execCommand('copy')`.
- **Prompt-Regeln** (getestet mit qwen2.5:7b und llama3.2:3b auf den Testdaten): Deutsch, jede Aussage mit [n], nur Quelleninhalt, „Prüfe genau, ob eine Quelle die Frage wirklich beantwortet“ (verringerte erfundene Zahlen), fester Satz „Dazu habe ich in deinen Unterlagen nichts gefunden.“. qwen2.5:7b deutlich zuverlässiger als llama3.2:3b (das wiederholt bei Rückfragen alte Antworten und erfindet eher Zahlen).
- **Chats** gehören zu einem Modul (`module_id`, NULL = modulübergreifend) mit optionalem engerem Ordner; Modul löschen löscht seine Chats.

### Oberfläche und Start (M5)

- **Frontend**: Bereiche Dateien, Chat, Lernen, Einstellungen (⚙︎), Suchfeld und Module links. Status alle 2 s über `/api/status`, Baum wird nur neu geladen, wenn sich die Zählung ändert. Ordner auf die Modulliste ziehen = neues Modul, einzelne Dateien landen im Eingang. Chat streamt mit `fetch` + `TextDecoderStream`, Belege [n], **fett**, Aufzählungen (-, *, •, 1.) und Überschriften (#) werden ohne Markdown-Bibliothek gerendert (zeilenweise, klappt auch mitten im Streamen); Maus/Fokus auf einem Beleg zeigt eine Vorschau (Datei, Seite, Ausschnitt; `position: fixed`, im Fenster gehalten); bis zum ersten Wort Karten mit den Fundstellen (Ausschnitt, Klick öffnet die Datei) und „Félix schreibt deine Antwort … n s“. `useEffect` nie mit Ausdruck als Rumpf (`() => x()`): neuere Browser geben bei `scrollIntoView` ein Promise zurück, React rief es als Aufräumfunktion auf → weiße Seite (Chrome 155, 24.10.2026). Quelle anklicken → Viewer an der Seite (PDF: pdf.js `#page`, Office: `/api/files/{id}/pages` mit hervorgehobener Folie).
- **Kein Router, keine State-Bibliothek, keine Markdown-Bibliothek.** Chat wird beim Modulwechsel per `key` neu angelegt.
- **Formeln** (Chat, Mitschrift, Karteikarten, Abfrage, Glossar; alles über `Markdown.tsx`: `<Markdown>` für ganze Texte, `<Rich>` für kurze): KaTeX (fest 0.19.0; die einen Tag alte 0.19.1 bewusst nicht) mit `output: 'mathml'`: Safari/Chrome zeichnen MathML selbst, also keine Schriftdateien, kein CSS, offline. Abgesetzt `\[…\]`/`$$…$$` (auch über mehrere Zeilen, vor dem zeilenweisen Rendern herausgelöst), im Satz `\(…\)` und `$…$` nach Pandoc-Regel (kein Leerzeichen innen am Rand, keine Ziffer danach: „1 $ oder 20 $“ bleibt Text). `throwOnError: false` zeigt kaputte Formeln rot als Text; ohne `trust` keine Links/Bilder aus Modellantworten. Bündel +270 KB (lokal egal).
- **Start**: `run()` erkennt eine laufende Instanz (`/api/status`) und öffnet dann nur Fenster/Browser. Server läuft im Thread; gewartet wird auf ein `Event`, nicht mit `thread.join()` (in Python 3.12 markiert ein von Ctrl+C unterbrochenes `join()` den laufenden Thread als beendet → Server stirbt ohne Lifespan-Shutdown). Danach `should_exit` → Indexer stoppt, Docling-Kindprozess wird beendet.
- **Fenster**: pywebview mit `icon=studirag/icon.png` (Windows: `icon.ico`, aus dem PNG per Pillow erzeugt; WinForms stürzt mit PNG ab, 26.10.2026), `CFBundleName` wird auf „Studi-RAG“ gesetzt. Die `.app` startet per `exec`, damit der Prozess mit dem Bundle verbunden bleibt.
- **SQLite mit `check_same_thread=False`**: FastAPI öffnet die Verbindung (Dependency) und bearbeitet die Anfrage in verschiedenen Threads; fiel bei parallelen pdf.js-Anfragen auf.
- **Standard-Chatmodell** `RECOMMENDED_CHAT_MODEL = qwen2.5:7b` (settings.py), lädt `--setup` mit. Nach dem Tempotest auf dem i9 ggf. kleiner wählen.
- **Release**: `./release.sh` → `release/Felix-<Datum>.zip` (~4 MB, entpackt ~25 MB). Am 21.10.2026 aus dem ZIP getestet (mit `ditto -x -k` entpackt wie im Finder): Einrichten.command, Start mit eigenem Datenordner/Port, Upload, Einlesen, Suche, Abfrage, Karten- und Glossar-Auftrag, Chat.
- `scripts/eval_search.py --data ~/StudiRAG --questions fragen.json` misst mit echten Unterlagen auf ihrem Laptop; nur die Zahlen kommen zurück.

### Karteikarten (M6)

- **Karteikasten = Modul** (`cards.module_id`, Modul löschen löscht die Karten; Datei löschen setzt nur die Quelle auf NULL). Ordner-ID beim Anlegen wird auf das Modul normalisiert. „Aus Datei erstellen/sammeln“ geht auch bei „Alle Module“ (Liste „Datei (Modul)“, das Backend nimmt das Modul der Datei); nur „Neue Karte/Neuer Begriff“ braucht ein gewähltes Modul. Deaktivierte Knöpfe sind sichtbar ausgegraut (`button` in Files.tsx), vorher wirkte der Knopf im Dunkelmodus kaputt.
- **Lernen ohne Fälligkeit** (Wunsch des Auftraggebers): `level` 0–4; „kann ich gut“ → +1 (max. 4), „weniger gut“ → 0, „verwerfen“ → löschen. Reihenfolge `level, last_seen IS NOT NULL, last_seen` = Schwaches und Ungesehenes zuerst. Die Lernrunde friert die Reihenfolge beim ersten Bewerten ein. Kein Anki-Export.
- **Lerngefühl** (`reward.ts`): Karte dreht sich in 3D um (Tailwind `transform-3d`/`backface-hidden`/`rotate-y-180`, beide Seiten in einer Rasterzelle; `key={card.id}`, damit eine neue Karte nicht sichtbar zurückdreht und ihre Antwort zeigt). Tasten global per `window`-Listener, nicht in Textfeldern/Dialogen: Leertaste umdrehen (nimmt fokussierten Knöpfen die Leertaste weg), 1 = weniger gut, 2 = gut, „Verwerfen“ bewusst ohne Taste (löscht); A–D/1–4 bei Multiple Choice. Töne per Web Audio im Browser erzeugt (keine Dateien/Lizenzen): `settings.sound` = pling | glocke | marimba | retro (Standard, Wahl des Auftraggebers) | off, „richtig“ = zwei Töne, „Runde geschafft“ = Fanfare + Konfetti (nicht bei „Bewegung reduzieren“). Bewusst nur Belohnung, kein Ton bei falsch. Screenshots mit dem rea-Werkzeug spulen CSS-Übergänge vor; Drehung dort nicht sichtbar, im Browser aber geprüft (Testseite, 45° nach 2,5 s von 10 s).
- **Drei Wege**: von Hand; aus dem Chat (Frage → Vorderseite, Antwort ohne [n] → Rückseite, erste zitierte Quelle); vom Modell aus einer Datei → `status='draft'` bis zum Übernehmen.
- **Erzeugung** über `jobs.py`: Hintergrund-Thread, ein Lock für alle Aufträge (Karten und Glossar nacheinander), Status nur im Speicher (`app.state.jobs`), Frontend pollt `/api/jobs?kind=…` (`useJobs`). `jobs.over_file()` ist das gemeinsame Gerüst, Karten und Glossar liefern nur Prompt, Schema und `save()`. Abschnitte der Datei in Paketen à ~7.000 Zeichen, gleichmäßig über die Datei verteilt (`pick_evenly`), je Paket ein `complete_json`-Aufruf mit festem JSON-Schema (Ollama `format`, OpenAI `response_format: json_schema`). Doppelte Fragen werden aussortiert.
- **Weniger Karten als gewünscht** (Pilot 25.10.2026: „5 bestellt, nur eine kam“; mit Testdaten nicht nachstellbar, qwen2.5:7b lieferte 18/18-mal genau 5): Die Oberfläche sagt jetzt „x von n übrig, Doppelte/Unbrauchbare aussortiert, unter Vorschläge“; `cards_generated.erhalten` zählt, was das Modell lieferte, vor dem Aussortieren (Dubletten, leer, chinesisch). Eine erzwungene Anzahl im JSON-Schema (`minItems`) änderte im Test nichts und ist deshalb nicht drin.
- **Eigenes Kartenmodell** (`settings.cards_model`, Standard qwen2.5:7b): Im Test machte qwen2.5:3b inhaltliche Fehler (vertauschte Befunde), überlange Antworten und Dubletten; 7B nach Prompt-Schärfung (kurz, deutsche Fachbegriffe, keine Abbildungs-Fragen) korrekt.

### Schnellmodus (Prio 2)

- `settings.fast_mode` (Schalter im Chat-Kopf, optimistisch gesetzt): 3 statt 5 Quellen (`FAST_SOURCES`) und Prompt-Regel „höchstens 3 Sätze“ (`FAST_RULE`).
- Gemessen (Intel-Simulation, nur CPU): erstes Wort qwen2.5:3b 83 → 48 s, qwen2.5:7b 166 → 91 s (Prompt 3.112 → 1.995 Tokens).
- Kosten: Suche Top 3 = 84 % statt Top 5 = 91 % (55 Fragen). Fehlt die richtige Stelle, sagt 7B „nichts gefunden“, 3B antwortete im Test falsch aus einer anderen Quelle.
- `tempotest.py --schnell` misst diesen Modus.

### Tempo und Modelle (gemessen 21.10.2026, scripts/tempotest.py)

| M5, 5 Quellen ≈ 3.100 Prompt-Tokens | mit GPU: erstes Wort / Tok/s | nur CPU (Intel-Simulation) | RAM | Testfragen (6) |
|---|---|---|---|---|
| qwen2.5:7b | 5 s / 24 | 166 s / 5,5 | 4,4–4,9 GB | 6/6 |
| qwen3:4b (Denkmodell) | 3 s / 40 + Denkzeit | 149 s / 6,9 + Denkzeit | 3,0–3,4 GB | 6/6, aber sehr langsam |
| qwen2.5:3b | 2 s / 58 | 83 s / 13,9 | 2,0–2,4 GB | 5/6 |
| qwen2.5:1.5b | 1 s / 95 | 44 s / 29,5 | 1,2–1,4 GB | 4/6, Belege fehlen |
| llama3.1:8b | 4–8 s je Antwort | 211 s / 5,0 | 5,4 GB | 6/6, gutes Deutsch, knapp |
| deepseek-r1:8b-llama-distill (Denkmodell) | 19–28 s je Antwort | – | ~5 GB | ungeeignet: Belege fehlen, Englisch, verwechselt Fragen |

- Einlesen nur CPU: Docling 0,2 s/Seite (Text), 0,4 s/Seite (Scan), 2,4 GB RAM; bge-m3 1,1 s/Chunk (mit GPU 0,06). Auf Intel dominieren die Embeddings die Einlesezeit.
- Auf Intel bestimmt die Prompt-Länge die Wartezeit bis zum ersten Wort (Zeit ∝ Quellen-Tokens). Hebel: kleineres Modell, weniger Quellen.
- **Vorladen** (`POST /api/warmup`, `providers.warm_up`): Öffnet sie Chat oder Lernen, lädt ein Hintergrund-Thread Sprach- und Suchmodell (`messages: []` bzw. Embedding von „x“, `keep_alive: 30m`, auch das Suchmodell bleibt jetzt 30 min). Gemessen 24.10.2026: Windows-PC des Vaters erste Antwort 50 s, danach 5–7 s; M5 kalt 11,8 s → vorgeladen 4,6 s. Zwei Fallen: `num_ctx` muss der echten Anfrage gleichen, sonst lädt Ollama neu; erst das große Modell, dann das Suchmodell, sonst wirft Ollama (0.40, Metal) das kleine wieder hinaus.
- **Denkmodelle** (Ollama-Capability „thinking“, z. B. qwen3:4b) schreiben ihre Gedanken auch mit `think: false` in die Antwort. Deshalb fragt `Ollama.thinks()` `/api/show` ab und sendet dann `think: true`; das Feld `message.thinking` wird verworfen. Der Verbindungstest warnt, dass solche Modelle langsam sind.
- **Lehrbuch-Test** (OpenStax Psychology 2e, 755 Seiten, CC BY-NC-SA): mit allen Testdaten 2.244 Chunks, Einlesen + Bewertung ~6,5 min auf dem M5. 50/55 Fragen in den Top 5 (91 %), alle 13 Lehrbuchfragen gefunden; 2 „Fehltreffer“ waren gleichwertige Funde im Lehrbuch (Asch-Abweichler S. 428, Burger 2009 S. 431) → fair gezählt 52/55.
- MacBook Air 2015 (i5-5250U, 4 GB, max. macOS 12): Aktuelles Ollama verlangt macOS 14 → läuft nicht; RAM reicht nicht (Einlesen allein ~2,4 GB + bge-m3 1,2 GB + System). Nicht unterstützt.

### Nutzungsdaten (feat/nutzungsdaten, 25.10.2026)

Für den Pilot (Schwester, Freundinnen) fünf Fragen: Kommt sie wieder? Welche Funktionen? Wo hakt es? Vertraut sie den Antworten? Lernt sie damit?

- **Niemals Inhalte, im Code erzwungen**: `telemetry.EVENTS` ist eine Positivliste {Ereignis: {Feld: Prüfer}}. Prüfer erlauben nur Zahlen (`bool` zählt nicht als Zahl), Ja/Nein, Versionsnummern aus Ziffern und Punkten und Werte aus festen Listen (`choice`, unbekannte Modellnamen und Endungen → „andere“). Unbekannte Ereignisse, Felder und Texte werden beim Speichern verworfen. `test_no_field_can_hold_free_text` füttert jedes Feld mit Dateiname, Pfad und Name und prüft, dass nur feste Werte herauskommen; `test_real_use_stores_no_content` durchsucht nach echtem Gebrauch alle gespeicherten Ereignisse nach Inhaltswörtern. Fehler nur als fester Code (`ERROR`), nie als Meldung (die enthalten Pfade und Modellnamen); `error_code()` ordnet ProviderError über unsere eigenen festen Meldungstexte zu.
- **Speicher**: Tabelle `events` (ts, session_id, name, props JSON, sent). `Tracker` (`app.state.track`) öffnet je Ereignis eine eigene Verbindung, Fehler beim Zählen stören die App nie. Oberfläche: `POST /api/events` über `track()` in api.ts; `GET /api/events` zeigt die letzten.
- **Ereignisse und wo sie entstehen**: Backend `app_start` (Version aus pyproject, OS mac/windows + Version, Architektur, RAM, Modelle, Sitzungsnummer = `settings.sessions`, Anzahl Module/Dateien/Karten), `indexing_done` (je abgearbeiteter Warteschlange: Dateien, Seiten, Dauer, Fehler), `chat_answer` (ms bis erstes Wort, Gesamtzeit, Quellen, Belege [n] in der Antwort, Schnellmodus, nichts gefunden, Neustart, abgebrochen = Verbindung vorher getrennt, Fehler), `search` (Treffer), `cards_generated`/`glossary_generated` (Anzahl, Dauer), `card_draft` (Vorschlag übernommen/verworfen), `note_finished` (Zeichen, mit Folien, Folienverweise), `error`. Oberfläche: `view_opened` (Bereich, nicht während des Rundgangs), `files_added` (Anzahl, Endungen, MB, Ziel), `source_clicked` (Herkunft, Position), `card_reviewed` (Bewertung, Stufe vorher, Rundenende), `quiz_answered` (MC/frei, Ergebnis, Wartezeit auf die Frage, Bewertungszeit), `inbox_sorted`, Abstürze der Oberfläche als `error`. `answer_rated` ist schon erlaubt, gesetzt wird es in feat/feedback.
- **Sitzung**: zufällige ID je App-Start. `session_end` (Dauer, besuchte Bereiche) beim Beenden; Dauer bis zur letzten Statusabfrage der Oberfläche (alle 2 s). Hart beendet (Terminal zu, Windows-Konsole) → beim nächsten Start nachgetragen mit dem letzten Ereignis als Ende (`close_open_sessions`).
- **Abweichungen vom Wortlaut**: `search` hat kein Feld „geklickt“; ein Klick ist `source_clicked` mit Herkunft „suche“ und Position. Zusätzlich `view_opened` und `card_draft`.
- **Grenzen**: RAM unter Windows per `GlobalMemoryStatusEx` (ctypes), nur auf macOS getestet; schlägt es fehl, fehlt das Feld. Die App-Version kommt aus `pyproject.toml` (0.1.0) und muss für Releases mitgezählt werden. Tests: 160/160 auf ARM und Intel (Rosetta).

### Statistik-Versand (feat/statistik-versand, 25.10.2026)

- **Zustimmung zuerst**: `settings.telemetry` = None (nicht gefragt) / True / False, Standard aus. Ohne True wird gar nichts gezählt (`telemetry.allowed` in `_insert`), also auch nichts gesendet, und Félix fragt nicht nach Rückmeldung, 👍/👎 sind ausgeblendet. Abschalten löscht ungesendete Ereignisse. Gefragt wird im Onboarding nach dem Namen (Stufe `consent`, ehrlich: was gesendet wird, was nie, „Ja, gern“ und „Lieber nicht“ gleich sichtbar) und nach einem Update einmal allein, falls noch nicht gefragt. Einstellungen → Datenschutz: Schalter, dieselbe Liste (`StatsInfo`), „Was wird gesendet?“ mit den letzten 50 Ereignissen.
- **Versand nur aus dem Backend**: `telemetry.Sender`, eigener Thread, beim Start und alle 24 h, je 500 Zeilen mit `sent = 0`. `posthog.request.batch_post` (synchron, wirft bei jedem Fehler) statt des PostHog-Clients: der schickt aus Hintergrund-Warteschlangen und meldet Fehler nur ins Log, dann wüsste Félix nicht, was angekommen ist. Markiert wird erst nach HTTP 200. Kein Netz oder Fehler → still beim nächsten Mal. Kein posthog-js, kein Autocapture, kein Session Replay.
- **Anonym**: `distinct_id` = zufällige Installations-ID (`settings.install_id`, UUID beim ersten Senden). Je Ereignis eine feste `uuid` aus Installation und Zeilen-ID, damit ein neuer Versuch nach Abbruch keine Doppel erzeugt. Properties nur die geprüften Felder plus `sitzung` und `$geoip_disable`. Im PostHog-Projekt zusätzlich „Discard client IP data“ einschalten (Projekteinstellung, nicht im Code).
- **Schlüssel**: öffentlicher Projektschlüssel (phc_…, darf nur einliefern) als Konstante `POSTHOG_KEY`, überschreibbar mit `STUDIRAG_POSTHOG_KEY` (leer = nie senden, für Testinstanzen). Host `https://eu.i.posthog.com`.
- **Abhängigkeit**: `posthog==7.67.0` fest (am 25.10.2026 die neueste Version, die älter als zwei Wochen war; 7.75.11 war zwei Tage alt). Bringt requests, backoff, distro mit; Intel-Stack geprüft.
- **Tests**: Netzsperre bleibt. `test_nothing_is_counted_or_sent_without_consent` (Schalter aus: nichts gespeichert, `_post` nie aufgerufen), `test_sent_only_after_posthog_confirms` (kein Netz → bleibt ungesendet; danach genau die geprüften Felder). Ein echter Versand an PostHog wurde nicht getestet.

### Feedback (feat/feedback, 25.10.2026)

- **👍/👎 unter jeder fertigen Chat-Antwort** (`Rating` in Chat.tsx), bei 👎 Gründe: falsch, unvollständig, falsche Quelle, zu langsam, Sprache (oder überspringen). Nur als `answer_rated` mit Kategorie, ohne Antwort oder ID; auch ältere Antworten lassen sich bewerten.
- **Félix fragt nach** (Feedback.tsx, Memoji): höchstens 1× pro Woche, ausgelöst nach einer geschafften Kartenrunde oder beim App-Start ab der 3. Sitzung. Ob und welche Frage, entscheidet `telemetry.feedback_question` über `POST /api/feedback/prompt` (in settings.py, weil api.py ↔ settings.py sonst zirkulär importieren); jede gestellte Frage zählt, auch bei „Jetzt nicht“. Abwechselnd „Was hat dir diese Woche am meisten geholfen?“ und „Was hat genervt?“, ab zwei Wochen nach dem ersten Start einmal „Wie enttäuscht wärst du, wenn es Félix nicht mehr gäbe?“ (sehr/etwas/gar nicht, Sean-Ellis-Frage). Nie beim Mitschreiben, in der Abfrage, während einer Antwort (Chat meldet `onBusy`) oder im Rundgang; die Frage wartet dann, bis es passt. Zustand in `settings` (`first_start`, `feedback_last`, `feedback_count`, `feedback_pmf_asked`, intern, nicht über die API änderbar).
- **Freitext = einzige Ausnahme** von der Inhaltsregel (`telemetry.free_text`, max. 1.000 Zeichen, nur `feedback.text`; `test_only_feedback_text_is_free` hält das fest). Im Pop-up steht direkt darunter, dass der Text genau so mitgeschickt wird.

### Eingang mit Sortiervorschlag (feat/eingang-sortieren, 25.10.2026)

- **Eingang = Ordner „Eingang“** neben den Modulen (`storage.INBOX`, `parent_id NULL`, ohne Standardordner, angelegt beim ersten losen Upload per `POST /api/inbox`). `tree.inbox` nennt seine ID; das Frontend blendet ihn als Modul aus (Modulliste, Einstellungen, „Aus Datei erstellen“), Chat und Suche finden die Dateien trotzdem. Ein Modul „Eingang“ anlegen → 409. Lose Dateien = einzeln auf die Modulliste, auf „Eingang“ oder in die Eingang-Ansicht gezogen; Ordner werden dort flach abgelegt. Wer in einen Ordner oder ein Modul zieht, bekommt keinen Vorschlag (Wunsch des Auftraggebers).
- **Vorschlag** (`search.suggest`, `GET /api/inbox/suggestions`, nur für eingelesene Dateien, ~10 ms je Datei auf dem M5): **Modul nach Inhalt** aus den vorhandenen Vektoren (kein Modellaufruf): 20 Abschnitte der Datei, je Modul Mittel der 3 ähnlichsten Abschnitte, minus Grundrauschen des Moduls (wie nah kommen zufällige Abschnitte anderer Module). Ohne den Abzug zog das OpenStax-Lehrbuch fast alles an. **Ordner im Modul nach Dateiart** (`KINDS`: Folien/Notizen/Paper per Endung und Name, erste passende Art entscheidet; sonst Ordner mit den meisten Dateien gleicher Endung; sonst Modul selbst). Der Inhalt taugt dafür nicht (0–2/15). Gezeigt werden die zwei besten Module, Einsortieren = `PATCH /files/{id}` (Index bleibt).
- **Gemessen** (Testdaten, jede Datei einzeln in den Eingang): erstes Modul 9/15, unter den ersten zwei 13/15; ohne das Lehrbuch 13/14. Fehltreffer fast nur durch das Lehrbuch (Zimbardo, Bystander, Konformität → „Einführung Psychologie“, inhaltlich vertretbar). Ordner bei richtigem Modul 7/9. Probe mit eigener Notiz zum Zuschauereffekt: Sozialpsychologie › Notizen.

### Mitschreiben (feat/mitschreiben, 25.10.2026)

- **Mitschrift = Markdown-Datei** im Ordner „Notizen“ des Moduls (`POST /api/notes`, `Store.create_note`, Inhalt „# Titel“), also auch im Finder lesbar; „Bearbeiten“ bei jeder .md/.txt in der Dateiliste. Nur `.md/.markdown/.txt` dürfen per `PUT /api/files/{id}/text` geschrieben werden.
- **Speichern ≠ Einlesen**: automatisch 1,5 s nach dem letzten Tastendruck (nur die Datei, `.part` + `os.replace`); eingelesen wird erst bei „Fertig“/Esc (`done: true` → Größe/Datum in SQLite, `pending`). Grund: auf dem i9 kostete jedes Einlesen in der Vorlesung Rechenzeit. Schließt sie nicht (App beendet), findet der Abgleich beim nächsten Start das neue Datum. Getestet in test_notes.py. Eine neue Mitschrift wird beim Anlegen gar nicht eingelesen (`status='done'`, `sha256` NULL): nur „# Titel“ ergab sonst sofort „Kein Text gefunden“ als Fehler in der Dateiliste.
- **Editor = Variante A** (Wunsch des Auftraggebers): Textfeld mit Markdown-Zeichen, Leiste (fett/⌘B, Überschrift „## “, Punkt „- “, „Folie n“), Enter setzt Aufzählungen fort, Enter auf leerem Punkt beendet sie. Klickt sie hinaus, zeigt `<Markdown>` alles dargestellt (wie im Chat, mit Formeln); Klick wieder rein schreibt am Ende weiter. Schreibmarke nach Knopf/Taste per `useLayoutEffect` (mit `requestAnimationFrame` landete schnell Getipptes hinter „****“).
- **Folien daneben** optional (PDF/PPTX des Moduls, neueste zuerst; `FileView` aus Viewer.tsx). „Folie n“: bei PDF `PDFViewerApplication.page` aus dem pdf.js-iframe (gleicher Ursprung), bei PowerPoint die oberste sichtbare `section#seite-n`. **Folienverweis anklickbar**: „(Folie n)“ wird in der Ansicht zum Knopf (`slide`-Hook in `<Markdown>`, Chat/Karten lassen es Text); PDF blättert per `PDFViewerApplication.page`, PowerPoint scrollt zur Folie und rahmt sie ein (`FileView page`, bei PDF bewusst nicht: neues `#page` lädt pdf.js neu). Die Mitschrift merkt sich ihre Folien als Zeile „Folien: Datei“ unter dem Titel; „Bearbeiten“ zeigt sie dann wieder daneben.
- Bewusst nicht: Karteikarten-Angebot direkt nach „Fertig“ (Wunsch des Auftraggebers; der Hinweis verweist auf „Lernen“).

### Frag mich ab, Glossar, Suche, Dunkelmodus (Prio 3–5)

- **Frag mich ab** (`quiz.py`, ohne Zustand auf dem Server): `POST /api/quiz/question {folder_id}` nimmt eine zufällige eingelesene Datei im Bereich, daraus einen zufälligen Abschnitt ≥ 300 Zeichen, und lässt das Lernmodell eine Frage + erwartete Antwort erzeugen (leere Frage = kein Lernstoff → bis zu 3 Versuche). `POST /api/quiz/grade` bewertet richtig/teilweise/falsch mit kurzer Rückmeldung. Die App holt die nächste Frage schon, während sie antwortet. „Weiß ich nicht“ zeigt die Lösung ohne Modellaufruf.
- **Multiple Choice** (Standard, `choice: true`): eine Modellanfrage je Frage, bewertet wird im Browser (spart auf dem i9 ~1 min pro Frage). Schema `kernaussage` → `frage` → `richtig` → `falsch` (3); die Kernaussage zuerst zwingt qwen2.5:7b, erst das Wesentliche zu finden (ohne sie: Fragen zu Methodendetails, Frage und Antwort passten nicht, englische Antworten). Sie dient danach als Erklärung. Mischen im Code (`_options`), Dubletten → neuer Versuch. Stichprobe Testdaten (13 Fragen, 24.10.2026): ~10 gut, 2 mittel, 1 inhaltlich schief; deutsche Unterlagen deutlich besser als englische Paper. M5 5–9 s je Frage, i9 geschätzt ~1 min. Die Wahl MC/frei gilt bis zum Neustart (State in App.tsx).
- Prompt-Regeln aus Tests mit qwen2.5:7b: Frage muss ohne den Text verständlich sein (sonst „Welche Phänomene werden in diesem Abschnitt …“); „Sagt ihre Antwort inhaltlich dasselbe, ist sie immer richtig“ (vorher bekam die wörtliche Musterlösung einmal „teilweise“). Bewertung danach 24/24 wie erwartet (wörtlich, umschrieben, Englisch, halb, falsch; je zweimal).
- **Glossar** (`glossary.py`, Tabelle `glossary`, eindeutig pro Modul ohne Groß/Klein): von Hand oder per Auftrag „Aus Datei sammeln“ (`INSERT OR IGNORE`, der erste Begriff gewinnt). Sortiert wird im Frontend mit `localeCompare('de')`, weil SQLite Ä hinter Z einsortiert. qwen2.5:7b liefert bei deutschen Texten gute Begriffe; bei englischen Papern ist das Deutsch holprig („Anbindung“ statt „Bindung“) trotz Beispielen im Prompt → Grenze des Modells.
- **Ein Modell für Karten, Glossar und Abfragen** (`cards_model`, in der Oberfläche „Modell für Karteikarten, Glossar und Abfragen“, `jobs.learning_model`).
- **Suche** (Feld oben links): `/api/search` mit k=20 über alle Module, Ergebnisse tragen jetzt `label` (`label()` liegt dafür in search.py). Wörter ≥ 3 Zeichen werden markiert, Ausschnitt rund um die erste Fundstelle.
- **Dunkelmodus**: keine `dark:`-Klassen, sondern `:root[data-theme='dark']` in index.css überschreibt die benutzten Tailwind-Farbvariablen (Grau-Skala gespiegelt, `white` = dunkle Fläche, farbige Knöpfe heller mit dunkler Schrift). Neue Farbtöne im Code brauchen dort einen Eintrag. `index.html` setzt `data-theme` vor dem ersten Bild nach dem System, App.tsx danach nach `settings.theme` (system/light/dark). In SQLite statt localStorage, weil pywebview standardmäßig privat startet.
- Navigation: Bereich „Lernen“ mit Reitern Karteikarten | Frag mich ab | Glossar (der Reiter bleibt beim Modulwechsel).

### Félix als Begleiter (Begrüßung, Einrichtung, Rundgang)

- **Erster Start** (`settings.onboarded = false`): Félix fragt nach dem Namen (`settings.user_name`, max. 40 Zeichen), prüft die Einrichtung und zeigt einen Rundgang. Wiederholbar unter Einstellungen → Félix (startet bei der Einrichtung).
- **Einrichtung aufgeteilt**: Das Terminal (`Einrichten.command`) macht nur, was vor der App passieren muss (uv, Bibliotheken, Docling-Modelle, Tokenizer) und öffnet dann die App. Ollama und die Ollama-Modelle richtet Félix in der App ein: `GET /api/setup` (läuft Ollama, welche Modelle fehlen; alle 2 s abgefragt, so merkt er, wenn Ollama gestartet wurde), `POST /api/setup/pull` lädt fehlende Modelle nacheinander per gestreamtem `/api/pull` mit Fortschritt (`app.state.pull`). Ollama selbst muss sie installieren (Link auf ollama.com; pywebview öffnet externe Links im Standardbrowser).
- **Rundgang** = Liste `STEPS` in Onboarding.tsx: je Schritt Ansicht/Reiter, Ziel per `data-tour`-Attribut, Memoji-Stimmung, Text. Hervorhebung = Rahmen in #00F5D4 mit großem `box-shadow` als Abdunklung; die Karte steht rechts neben schmalen Zielen, sonst darunter. „Frag mich ab“ wird nur gezeigt (Reiter), nicht geöffnet, sonst würde der Rundgang eine Modellanfrage auslösen.
- Memojis des Auftraggebers: `happy` Begrüßung/Chat, `idea` Tipps, `wink` Namensfrage/Ollama fehlt, `party` geschafft (auch „Runde geschafft“). Der Name erscheint im Chat, nach der Lernrunde und bei „Richtig“ in der Abfrage; in die Prompts ans Modell geht er nicht.

### Geplant (noch nicht gebaut)

Nichts committen, bis der Auftraggeber es sagt.

- Tempotest auf dem i9 → Modellempfehlung (Kandidaten: qwen2.5:3b schnell, qwen2.5:7b oder llama3.1:8b gründlich); Auslieferung (ZIP/USB) klären.
- Prioritäten 1–5 und Suchfeld fertig (21.10.2026). Nächster Schritt: Test durch Auftraggeber und seinen Vater mit dem Release-ZIP (TESTEN.md), danach Übergabe an die Schwester.
- V2: EU-Cloud-Anbieter (siehe unten) mit Voreinstellungen im Provider „openai“.
- **V3: App für iPad und iPhone** (Wunsch des Auftraggebers, 25.10.2026), offline zum Lernen unterwegs: Karteikarten samt Lernstand, Glossar, Mitschriften schreiben und speichern. Der Mac bleibt die Quelle der Wahrheit und macht alles mit Modell (Einlesen, Chat, Karten erzeugen); Mitschriften vom Gerät landen als .md im Ordner „Notizen“ des Moduls und werden dort eingelesen wie nach „Fertig“. Idee: React-Frontend per Capacitor verpacken (Umdrehen, Töne, Formeln wiederverwendbar), Verteilung per TestFlight (Apple Developer Program). Offen: Abgleich ohne Cloud (WLAN mit Kopplung, dann lauscht der Server nicht mehr nur auf 127.0.0.1; oder AirDrop) oder iCloud, falls die Uni-Regel das erlaubt (auch das iPhone-Backup nimmt App-Daten mit, sonst ausschließen). Dieselbe Mitschrift auf beiden Geräten geändert → beide behalten („Name (iPad).md“), nie überschreiben. Folien daneben bräuchten die PDFs auf dem Gerät (= Dokumentinhalt verlässt den Mac). Félix mit Chat auf dem iPad wäre ein Neubau in Swift (kein Python/Ollama/Docling unter iPadOS), nicht geplant.
- **Verteilung**: Homebrew nicht (Intel-Macs dort nur noch Tier 3 ohne Bottles, laut Homebrew ab Sept. 2027 gar nicht mehr; Repo privat; mehr Schritte als Einrichten.command). Später ggf. signierte und notarisierte App (Apple Developer Program, 99 €/Jahr), dann entfällt der `xattr`-Trick.
- Offen: Datenordner in der Oberfläche wählbar. Windows: Einrichten.bat und Start beim Vater ohne Probleme (24.10.2026, 16 GB).
- **Reihenfolge (24.10.2026, je ein Branch):** 1 `feat/modell-vorwaermen` · 2 `feat/lernkarten-gefuehl` (Umdreh-Animation, Leertaste/1–3/A–D global, Töne + Konfetti, Ton-aus) · 3 `feat/quellen-markiert` (PDF mit `#search=` markiert, Vorschau beim Darüberfahren über [n], Listen/Überschriften in Antworten) · 4 `feat/mitschreiben` (Notizen neben den Folien, „Folie n“-Verweis, automatisch eingelesen) · 5 `feat/fortschritt-serie` (Fortschritt pro Modul aus Kartenstufen, Lernserie mit Joker) · 6 `feat/startseite-heute` · 7 `feat/eingang-sortieren` (nur lose Dateien; Vorschlag Modul/Ordner nach dem Einlesen). — 1–4 und 7 erledigt (24./25.10.2026), dazu Formeln. 5 und 6 zurückgestellt (Auftraggeber: „eher Dinge, die es zu einem Duolingo machen“).
- **Bewusst nicht:** Tagesziel und Erinnerungs-/Schuld-Nachrichten, Hinweis auf neue Version, Auto-Update, ZIP-Import.
- **TODO (später):** Altklausuren-Modus (Fragen aus alter Klausur holen, je Frage Antwort mit Belegen, als Hintergrundauftrag). Vorlesen erst mit der Handy-Version (V3).
- **TODO (später) – eigener Kontext je Nutzerin** (Idee 26.10.2026): pro Modul „Hinweise für Félix“ (z. B. „Klausur ist Multiple Choice, wichtig: Studien mit Autor/Jahr, Effektgrößen“) plus einmal global „Über mich“ (Studiengang, Semester). Wirkt in Chat, Karteikarten, „Frag mich ab“ und Glossar. Für qwen2.5:7b besser feste Schalter (Antwortlänge, Fachbegriffe de/en/beide, Fragestil Definition/Anwendung/Klausur) plus kurzes Textfeld (≤ 300 Zeichen; jedes Zeichen kostet auf dem i9 Wartezeit). Kontext vor die festen Regeln, die Regeln behalten das letzte Wort („nur aus den Quellen, mit Belegen“). Bleibt lokal; in die Statistik höchstens „Modul hat Hinweise: ja/nein“. Vor der Übergabe an den Testdaten messen, ob das Modell die Wünsche umsetzt. Später mit dem Altklausuren-Modus verbinden (Félix schlägt die Hinweise aus einer alten Klausur vor).
- **TODO (später) – Uni-Ordner direkt nutzen statt kopieren:** Modul-Ordner = ihr bestehender Uni-Ordner (z. B. „Uni/Semester 3“), Félix liest an Ort und Stelle, Index/Cache bleiben in `~/StudiRAG/.studirag`. Eingelesen wird trotzdem alles (Chunks, Embeddings), nur die Kopie der Originale entfällt. Nicht dringend: Laptop hat 1 TB. Vorsicht bei iCloud mit „Mac-Speicher optimieren“ (Dateien offline nicht lesbar). Alternative „Verschieben beim Hineinziehen“ (pywebview kennt den Pfad: `pywebviewFullPath`) verworfen: Cloud-Ordner/USB verlieren die Datei.
- **Später:** Zusammenfassungen/Lernzettel pro Datei (Test 24.10.2026: deutsche Folien korrekt, ein Kernpunkt fehlte; englisches Paper kam auf Englisch → Prompt erst nachschärfen; i9 ~2 min je 7.000 Zeichen, 15-Seiten-Paper ~20 min). Drucken/PDF für Glossar und Karteikarten. APA-Angabe + „Beleg finden“ für Hausarbeiten (Felder per Modell, APA-Format im Code; an den 4 PLOS-Papern messbar).
- **TODO (sobald Freundinnen Félix nutzen):** Knopf „Problem melden“, der `Felix.log` und Systeminfos (macOS, RAM, Modelle) zusammenpackt. Ohne Dokumentinhalte, aber Achtung: Fehlermeldungen im Log enthalten Dateipfade und -namen. Für die Schwester reicht vorerst WhatsApp.
- Tempo auf dem i9 bleibt der Engpass (lokal ~1–3 min pro Antwort). Besprochen: EU-Anbieter mit OpenAI-kompatibler API (IONOS, STACKIT, Scaleway, Mistral, T-Systems) über den vorhandenen Provider „openai“ – im Chat verlassen nur die 3–5 Quellen-Ausschnitte den Rechner, Embeddings/Dokumente bleiben lokal (Lernfunktionen: siehe TODO darunter); vorher Uni-Regel und Lizenzen der Unterlagen klären. Alternative: gebrauchtes Apple-Silicon-Gerät.
- **TODO vor V2 – Datenmenge der Lernfunktionen:** Karteikarten, Glossar und „Frag mich ab“ nutzen denselben Provider wie der Chat (`jobs.over_file`, `quiz.question`/`quiz.grade` über `get_provider`). Mit einem externen Server gingen beim Auftrag „20 Karten aus Datei“ bis zu 4 × 7.000 Zeichen der Datei hinaus, nicht nur 3–5 Ausschnitte; `remote_warning` spricht nur von „Textausschnitten“. Entscheiden: Lernfunktionen fest über Ollama (`Ollama(settings)` statt `get_provider(settings)`, 3 Stellen) oder Warnung und Angaben gegenüber der Uni ehrlich anpassen.

### Notebooks und YouTube-Quellen (19.11.2026)

- **Notebook = logischer Arbeitsplatz im Modul**, kein neues Dateiformat: `notebooks` (Name, Beschreibung, archiviert), `notebook_files` (Datei-ID, Quelle/Notiz, im Chat eingeschlossen), `chats.notebook_id`. Migration 9 ergänzt vorhandene Daten. Namen werden NFC-normalisiert und über `name_key`/`casefold` auch bei Umlauten eindeutig gehalten.
- **Quellen sind normale Moduldateien**: vorhandene verknüpfen oder im Notebook hochladen/Text einfügen. Eine Datei kann in mehreren Notebooks vorkommen. Entfernen einer Verknüpfung/Notebook löscht keine Dateien; Notebook löschen entfernt seine Chats. Aus dem Modul verschobene Quellen bleiben sichtbar, werden beim Suchen aber ausgeschlossen. Leerer Bereich weicht niemals auf andere Moduldateien aus.
- **Notizen** verwenden `Store.create_note` und den bestehenden Editor; erst „Fertig“ indexiert. Notebook-Notizen erhalten auch bei gleichem Titel/Inhalt eigene Dateien (`deduplicate=False`), damit zwei Arbeitsplätze nicht versehentlich dieselbe Notiz bearbeiten. Neue Datei und Verknüpfung werden über den bestehenden `on_create`-Callback zusammen gespeichert.
- **Notebook-Chat** nutzt die aktuelle Quellen-/Notizauswahl, auch in alten Sitzungen. Name/Beschreibung stehen als Projektinformation vor den festen Quellenregeln. Der normale Modul-Chat bleibt getrennt. Vorladen über den vorhandenen lokalen Warmup-Endpunkt beim Öffnen eines Notebooks.
- **YouTube** nutzt `youtube-transcript-api` (Lock: 1.2.5). Nur explizit über „Importieren“: streng geprüfte Video-URL → Video-ID → anonyme Session, HTTPS nur zu youtube.com/www.youtube.com, ohne Umgebungs-Proxies oder Redirects. Keine Browser-Cookies, Audio-/Videodownloads, eingebetteten Player oder automatische Übersetzung. Deutsch, dann Englisch, sonst verfügbare Sprache; lokale Markdown-Datei mit Minuten-Zeitmarken und `files.source_url`. Dasselbe Video im selben Modul wird wiederverwendet.
- **Datenschutz**: keine lokalen Dateien, Notizen, Notebook-Beschreibungen oder Chat-Fragen an YouTube. Keine Titel/URLs/Inhalte in Telemetrie; nur der feste Bereichswert `notebooks` ist ergänzt. Fehlende/gesperrte Untertitel erzeugen feste deutsche Meldungen ohne rohe Providerdetails. Herkunft/Lizenz der Open-Notebook-Referenz: `THIRD_PARTY_NOTICES.md`. Prüfungen/Abgrenzung: `NOTEBOOK_PLAN.md`.

## Konventionen

- Oberfläche und Fehlermeldungen auf Deutsch, verständlich für Nicht-Techniker (`UserError`/`NotFound`/`Conflict` → HTTP 400/404/409 mit `detail`).
- Keine CDNs, keine Webfonts. Modelle nur auf localhost; zusätzlich gezielter YouTube-Untertitelabruf nach „Importieren“ und mit ihrer Zustimmung die anonyme Nutzungsstatistik an PostHog EU (nur aus dem Backend, nur Positivliste, nie lokale Inhalte).
- Server lauscht nur auf `127.0.0.1:8765` (`STUDIRAG_PORT` überschreibt den Port).
