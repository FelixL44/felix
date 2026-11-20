# Notebooks und YouTube-Quellen für Félix

Ausgangsstand: `5e556e1` (main), 19.11.2026. Kein Commit, Push oder PR durch den Agenten.

## Umfang

- Mehrere benannte Notebooks pro Modul, jeweils mit Beschreibung, Quellen, Notizen und eigenen Chats.
- Vorhandene Dateien verknüpfen oder neue Dateien/Textquellen direkt im Notebook hinzufügen. Gemeinsame Quellen werden nicht kopiert.
- Quellen einzeln für den Notebook-Chat ein-/ausschließen. Die Suche bleibt strikt innerhalb des Notebooks und Moduls, auch nach Quelländerungen.
- Notizen und gespeicherte Chat-Antworten verwenden den vorhandenen Markdown-Editor. Erst „Fertig“ indexiert Notizen.
- Archivieren/Wiederherstellen und Entfernen eines Notebooks. Entfernen löscht seine Chats und Verknüpfungen, Dateien und Notizen bleiben im Modul.
- YouTube-Link importieren: vorhandene Untertitel (Deutsch/Englisch bevorzugt, sonst verfügbare Sprache) als lokale Markdown-Datei mit Zeitmarken speichern und indexieren.
- Keine Audio-Transkription, automatischen Übersetzungsdienste, eingebetteten YouTube-Player oder Cloud-Modellaufrufe in dieser Version. Fehlende/gesperrte Untertitel werden verständlich erklärt.

## Übernahme aus Open Notebook

Referenz: `/Users/FelixLick/open-notebook/open-notebook`, Version 1.15.1, insbesondere
`docs/2-CORE-CONCEPTS/notebooks-sources-notes.md`, Notebook-/Quellen-APIs und `open_notebook/graphs/source.py`.
Open Notebook steht unter MIT. Der Arbeitsablauf wird auf Félix übertragen; dessen SQLite-, Datei-, Chat- und Index-Helfer bleiben Grundlage.
SurrealDB, Next.js, LangGraph und der große Content-Core-Stack werden nicht als zusätzliche Laufzeit eingebaut.

## Umsetzung

1. Additive SQLite-Migration: Notebooks, Quellen-/Notizverknüpfungen, Notebook-Zugehörigkeit von Chats und Herkunfts-URL einer Datei.
2. Notebook-API mit Modulvalidierung und atomarer Verknüpfung neu angelegter Dateien/Notizen.
3. Bestehenden Chat um dynamischen Notebook-Bereich und Projektbeschreibung erweitern; normale und ausgewählte Chats bleiben kompatibel.
4. YouTube-Import mit kleiner Transkript-Bibliothek, strikter URL-/Hostprüfung, deaktivierten Umgebungs-Proxies/Weiterleitungen und festen deutschen Fehlermeldungen.
5. Neuer Bereich „Notebooks“, Upload/Quellenauswahl, Notizen und vorhandener Chat in einer Arbeitsansicht.
6. Tests, Dokumentation, Herkunftshinweis und genaue Commit-/PR-Befehle für den Nutzer.

## Datenschutz

YouTube ist eine ausdrücklich gestartete zusätzliche Internetverbindung zum Abrufen der gewählten öffentlichen Quelle.
Es werden nur Video-ID und YouTube-Protokolldaten gesendet, keine lokalen Unterlagen, Notizen oder Fragen.
Kein YouTube-Player oder Vorschaubild lädt beim Öffnen eines Notebooks. Modellverarbeitung und Index bleiben lokal.
URLs, Titel und Transkripttexte werden niemals in die Nutzungsstatistik aufgenommen.

## Prüfung

- Vor der Abhängigkeitsänderung Intel-Basis unter Rosetta prüfen, danach ARM- und Intel-Suiten mit der neuen Lock-Datei.
- CRUD/Archivierung, gemeinsame Quellen, Uploads, Notizen, Migrationen und Datei-/Modul-Löschung testen.
- Chat-Isolation einschließlich leeres Notebook, ausgeschlossene, gelöschte oder aus dem Modul verschobene Quellen testen.
- YouTube mit ausschließlich synthetischen Transkripten/HTTP-Antworten testen: URLs, Sprachwahl, Zeitmarken, Fehler, Deduplizierung, Redirect-/Proxy-/Hostgrenze und Schreibfehler.
- Frontend-Tests, Lint und Build; UI mit Testdaten prüfen, soweit Browserzugriff möglich ist.

## Ergebnisse

- Die Nutzerentscheidung wurde bestätigt: mehrere Notebooks innerhalb eines Moduls, YouTube ausschließlich über vorhandene Untertitel/Transkripte.
- Umsetzung fertig auf `feat/notebooks-youtube`. Bestehende Dateien, Modul-Chats, ausgewählte Chats, Karteikarten und Lernaufträge bleiben erhalten; die Migration ergänzt nur die neuen Tabellen/Spalten.
- Intel-Basis **vor** der Abhängigkeitsänderung: **344 bestanden, 5 übersprungen** unter Rosetta, einschließlich echter Docling-/OCR-Verarbeitung.
- Neue Abhängigkeit: **youtube-transcript-api 1.2.5** im Lock; requests und defusedxml waren bereits vorhanden. ARM- und Intel-Umgebungen aus derselben Lock-Datei installiert.
- Finaler ARM-Lauf: **404 bestanden, 5 übersprungen** (40,96 s), einschließlich echter Docling/OCR. Vollständiger Intel/Rosetta-Lauf: **401 bestanden, 5 übersprungen** (105,72 s); danach die zwei zusätzlich abgesicherten Metadatenfehler, die Suche erst nach dem Einlesen einer neuen Notiz und sämtliche Notebook-/YouTube-Prüfungen gezielt erneut: **60 bestanden**.
- Frontend: **3 Tests bestanden**, Build erfolgreich; Lint **8 bestehende Warnungen, keine Fehler**. Die bisherige Warnung zur Bundle-Größe bleibt. `git diff --check` bestanden.
- Der Desktop-Browserhost war nicht verfügbar. Stattdessen lief ein isolierter temporärer Chromium-/Playwright-Test gegen eine eigene App auf localhost:8873, mit ausschließlich synthetischen Dateien, simulierten Modellantworten und einem simulierten YouTube-Transkript. Die Test-App lief zusätzlich unter nativer Netzsperre außer localhost; externe Browser-Anfragen wurden abgefangen und blockiert.
- Browserabläufe bestanden: Notebook anlegen, Textquelle, Datei-Upload, bestehende Quelle gemeinsam verknüpfen, Chat, Antwort als Notebook-Notiz speichern und mit „Fertig“ abschließen, YouTube-Testimport, Quelle ausschließen, Fehlerspeicherung eines Häkchens mit Rücksetzen, Archivieren/Wiederherstellen und alten Chat öffnen. Keine JavaScript-Fehler oder externen Browser-Anfragen. Ansicht bei **900/1440 Pixeln**, hell und dunkel, geprüft.
- Dabei wurde die unmittelbare Checkbox-Rückmeldung korrigiert: optimistisch anzeigen, bei Schreibfehler zurücksetzen; laufende Metadatenabfragen überschreiben diese Rückmeldung nicht. Kleine Fenster zeigen die Notebook-Aktionen in einer zweiten Zeile.
- Backend-Tests umfassen gemeinsame Quellen ohne Kopie, getrennte gleich benannte Notizen, Originale beim Entfernen erhalten, Migration alter ausgewählter Chats, Modul-/Quelllöschung/-verschiebung, leere/ausgeschlossene Quellen ohne Suchausweitung, Schreibfehler mit Rückrollen und Datenschutz der Statistik.
- Eine neue, noch nicht eingelesene Notiz löst keine Suche/Embedding-Anfrage aus. Nach „Fertig“ wird dieselbe Notiz im bestehenden Notebook-Chat gefunden; dieser Übergang ist zusätzlich getestet.
- YouTube-Tests umfassen zusätzlich kanonische Video-IDs, abgelehnte Hosts/URLs ohne DNS, Sprachwahl, Minuten-Zeitmarken, leere/zu lange/fehlerhafte Daten, Wiederverwendung im Modul, feste Fehlermeldungen und die **echte Transkript-Bibliothek** gegen synthetische abgefangene HTTP-Antworten. Es wird kein Proxy, Cookie-Login oder Cloud-Transkriptionsdienst eingerichtet.

## Noch nicht geprüft / Grenzen

- Kein echter YouTube-Videoabruf oder fachlicher Modell-Benchmark in diesem Test. YouTube kann Untertitel deaktivieren, Login verlangen oder Anfragen blockieren. Dafür gibt es eine verständliche Fehlermeldung; es entsteht keine leere Quelle.
- Safari/pywebview und echte Intel-/Windows-Zielgeräte bleiben manuell zu prüfen; Rosetta prüft den Intel-Softwarestack auf dem M5.
- Es wird Transkripttext verarbeitet, keine Bilder/Folien aus Videos und kein Audio ohne Untertitel. Automatische Untertitel können fehlerhaft sein. Allgemeine Webseiten, Podcasts und die übrigen Open-Notebook-Funktionen sind nicht Teil dieses Auftrags.
- Die Browserprüfung war ein separater temporärer Test, keine neue Projekt-/Frontend-Testabhängigkeit. Testinstanz und Browser wurden beendet, die temporäre Browserinstallation entfernt. Manuelle Wiederholschritte stehen in `TESTEN.md`.

## Übergabe

- Nutzerhilfe: `README.md`, Handtests: `TESTEN.md`, technische Entscheidungen: `AGENTS.md` und `CLAUDE.md`.
- Open-Notebook-Herkunft und MIT-Lizenz: `THIRD_PARTY_NOTICES.md`.
- PR-Beschreibung: `PR_DESCRIPTION_NOTEBOOKS.md`, genaue Commit-/Push-/PR-Befehle nach **main**: `GIT_PR_NOTEBOOKS.md`.
- Kein Commit, Push oder Pull Request durch den Agenten.
