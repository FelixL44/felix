"""Chat über die eigenen Unterlagen: Suche → Prompt mit nummerierten Quellen → gestreamte Antwort → gespeichert.

Das Modell zitiert mit [1], [2] (kleine lokale Modelle schaffen Nummern zuverlässiger als Dateinamen);
jede Quelle bringt ihr fertiges Label „Datei, S. x“ mit, das die Oberfläche als Link anzeigt.
"""

import json
import re
import time
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path
from threading import Thread
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import exa, fach, jobs, notebooks
from .api import store
from .db import connect
from .providers import FOREIGN_SCRIPT, ProviderError, get_provider, warm_up
from .search import label, search
from .settings import load
from .storage import NotFound, Store, UserError
from .telemetry import error_code

router = APIRouter(prefix="/api")

SOURCES = 5  # Stellen je Antwort: 5 × ~500 Tokens + Verlauf passen gut in num_ctx 8192
FAST_SOURCES = 3  # Schnellmodus: Wartezeit bis zum ersten Wort wächst mit der Länge der Quellen
HISTORY = 2  # nur die vorige Frage zählt (für Suche und Prompt), frühere Antworten nicht
NEW_TITLE = "Neuer Chat"
NOTHING_FOUND = "Dazu habe ich in deinen Unterlagen nichts gefunden."
WEB_NOTHING_FOUND = "Dazu habe ich im Internet nichts gefunden."
# Fach aus dem Modul („Jura“ → „Jura-Studentin“), sonst neutral. Fachmodelle werden mit genau diesem Prompt trainiert
# (training/): Wortlaut ändern heißt neu trainieren.
SYSTEM_TEMPLATE = f"""Du bist ein Lernassistent für eine {{studentin}}. Du beantwortest Fragen anhand der nummerierten Quellen \
aus ihren Unterlagen, die mit jeder Frage mitkommen, und erklärst sie so, wie es eine gute Tutorin tun würde: \
verständlich, in ganzen Sätzen und mit den Zusammenhängen.

Regeln:
- Antworte immer auf Deutsch, auch wenn die Quellen englisch sind.
- Beginne mit der Kernaussage in ein bis zwei Sätzen. Danach erklärst du genauer: bei „Was ist …?“ Definition, \
Erklärung und ein Beispiel; bei „Warum/Wie …?“ Gründe oder Ablauf; bei Vergleichen Gemeinsamkeiten, dann Unterschiede.
- Schreibe flüssig in Absätzen. Aufzählungen nur für echte Listen wie Schritte oder Merkmale.
- Jeder Satz mit Inhalt aus den Quellen endet mit der Nummer seiner Quelle in eckigen Klammern, zum Beispiel: \
„Der Effekt war klein [2].“
- Eigene Schlussfolgerungen, Verbindungen oder Einordnungen, die so nicht in den Quellen stehen, kennzeichnest du direkt \
dahinter: „(Interpretation: …)“. Erfinde dabei keine Zahlen, Studien, Namen oder Seitenzahlen.
- Prüfe genau, ob eine Quelle die Frage wirklich beantwortet. Ähnliche Begriffe oder Zahlen aus einem anderen \
Zusammenhang zählen nicht.
- Steht die Antwort nicht in den Quellen, schreibe nur diesen einen Satz: „{NOTHING_FOUND}“ Rate nicht.
- Rückfragen wie „Und wer hat das kritisiert?“ beziehen sich auf die vorige Frage; suche die Antwort in den Quellen."""


def system_prompt(fach_name: str | None = None) -> str:
    return SYSTEM_TEMPLATE.format(studentin=f"{fach_name}-Studentin" if fach_name else "Studentin")


SYSTEM = system_prompt()
# Auf dem Intel-Mac schreibt das Modell nur ~5 Tokens/s: jeder eingesparte Satz spart Sekunden
FAST_RULE = "\n- Fasse dich kurz: Kernaussage und höchstens vier weitere Sätze."


def build_messages(question: str, sources: list[dict], history: list[dict], fast: bool = False, notebook: dict | None = None,
                   fach_name: str | None = None, web: bool = False) -> list[dict]:
    context = "\n\n".join(f"[{s['n']}] {s['label']}\n{s['text']}" for s in sources)
    # Frühere Antworten bewusst nicht mitschicken: qwen2.5:7b schrieb sie bei neuen Fragen ab und ergänzte Wissen von
    # außen (Pilot 25.10.2026; Testdaten, je 5 Läufe: Wiederholung 3 → 0, erfundene Formel 5 → 0, Rückfragen 8/10 → 10/10)
    previous = next((m["content"] for m in reversed(history) if m["role"] == "user"), None)
    # Die vorige Frage ausdrücklich nennen: Ohne sie erkannte qwen2.5:7b Rückfragen nicht (getestet)
    asked = f"Vorige Frage: {previous}\nFrage: {question}" if previous else f"Frage: {question}"
    project = (
        f"Projektinformation (keine Wissensquelle):\nNotebook: {notebook['name']}\nBeschreibung: {notebook['description']}\n\n"
        if notebook is not None else ""
    )
    system = system_prompt(fach_name)
    if web:  # gleiche Regeln, nur die Herkunft der Quellen stimmt dann
        system = system.replace("aus ihren Unterlagen", "aus einer Internetsuche").replace(NOTHING_FOUND, WEB_NOTHING_FOUND)
    return [
        {"role": "system", "content": project + system + (FAST_RULE if fast else "")},
        # Sprache auch ganz am Ende: kleine Modelle halten sich am stärksten an das zuletzt Gelesene (Qwen → Chinesisch)
        {"role": "user", "content": f"Quellen:\n\n{context}\n\n{asked}\n\nAntworte auf Deutsch."},
    ]


FileId = Annotated[int, Field(strict=True, gt=0)]


class ChatIn(BaseModel):
    folder_id: int | None = None  # Suchbereich: None = alle Module, sonst ein Modul oder Ordner
    file_ids: list[FileId] | None = Field(default=None, min_length=1)
    notebook_id: FileId | None = None


class ChatPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    folder_id: int | None = None  # nur wenn mitgeschickt; null = alle Module
    file_ids: list[FileId] | None = Field(default=None, min_length=1)  # null hebt die Dateiauswahl auf


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


def _with_files(s: Store, rows) -> list[dict]:
    chats = []
    for row in rows:
        chat = dict(row)
        files_only = chat.pop("files_only")
        chat["file_ids"] = notebooks.source_ids(s, chat["notebook_id"]) if chat["notebook_id"] is not None else (
            [r[0] for r in s.conn.execute("SELECT file_id FROM chat_files WHERE chat_id = ? ORDER BY file_id", (chat["id"],))]
            if files_only else None
        )
        chats.append(chat)
    return chats


def _chat(s: Store, chat_id: int) -> dict:
    row = s.conn.execute("SELECT * FROM chats WHERE id = ?", (chat_id,)).fetchone()
    if row is None:
        raise NotFound("Chat nicht gefunden.")
    return _with_files(s, [row])[0]


def _validate_files(s: Store, file_ids: list[int] | None, folder_id: int | None) -> None:
    if file_ids is None:
        return
    allowed = set(s.file_ids_under(folder_id)) if folder_id is not None else None
    for file_id in set(file_ids):
        file, _ = s.file(file_id)
        if allowed is not None and file_id not in allowed:
            raise UserError("Die ausgewählten Dateien müssen im gewählten Modul oder Ordner liegen.")
        if file["status"] != "done":
            raise UserError(f"„{file['name']}“ ist noch nicht durchsuchbar. Bitte zuerst einlesen lassen.")


def _set_files(s: Store, chat_id: int, file_ids: list[int] | None) -> None:
    s.conn.execute("UPDATE chats SET files_only = ? WHERE id = ?", (file_ids is not None, chat_id))
    s.conn.execute("DELETE FROM chat_files WHERE chat_id = ?", (chat_id,))
    s.conn.executemany("INSERT INTO chat_files (chat_id, file_id) VALUES (?, ?)", [(chat_id, i) for i in set(file_ids or [])])


def _scope(s: Store, folder_id: int | None) -> tuple[int | None, int | None]:
    """(Modul, engerer Ordner): Chats werden pro Modul gespeichert, der Ordner grenzt die Suche weiter ein."""
    if folder_id is None:
        return None, None
    module = s.module_of(folder_id)
    return module, (folder_id if folder_id != module else None)


@router.get("/chats")
def list_chats(s: Store = Depends(store)):
    return _with_files(s, s.conn.execute("SELECT * FROM chats ORDER BY id DESC").fetchall())


@router.post("/chats")
def create_chat(body: ChatIn, s: Store = Depends(store)):
    if body.notebook_id is not None:
        book = notebooks.notebook(s, body.notebook_id, writable=True)
        if body.folder_id not in (None, book["module_id"]) or body.file_ids is not None:
            raise UserError("Der Suchbereich eines Notebook-Chats wird durch seine Notebook-Quellen bestimmt.")
        module_id, folder_id = book["module_id"], None
    else:
        module_id, folder_id = _scope(s, body.folder_id)
        _validate_files(s, body.file_ids, body.folder_id)
    with s.conn:
        chat_id = s.conn.execute(
            "INSERT INTO chats (module_id, folder_id, title, notebook_id) VALUES (?, ?, ?, ?)",
            (module_id, folder_id, NEW_TITLE, body.notebook_id),
        ).lastrowid
        if body.file_ids is not None:
            _set_files(s, chat_id, body.file_ids)
    return _chat(s, chat_id)


@router.get("/chats/{chat_id}")
def get_chat(chat_id: int, s: Store = Depends(store)):
    rows = s.conn.execute("SELECT id, role, content, sources, created_at FROM messages WHERE chat_id = ? ORDER BY id", (chat_id,))
    messages = [{**dict(r), "sources": json.loads(r["sources"]) if r["sources"] else None} for r in rows]
    return {**_chat(s, chat_id), "messages": messages}


@router.patch("/chats/{chat_id}")
def update_chat(chat_id: int, body: ChatPatch, s: Store = Depends(store)):
    chat = _chat(s, chat_id)
    if chat["notebook_id"] is not None and ({"folder_id", "file_ids"} & body.model_fields_set):
        raise UserError("Bitte die Quellen direkt im Notebook auswählen. Sein Chat bleibt auf dieses Notebook begrenzt.")
    if "folder_id" in body.model_fields_set or "file_ids" in body.model_fields_set:
        scope = body.folder_id if "folder_id" in body.model_fields_set else chat["folder_id"] or chat["module_id"]
        _validate_files(s, body.file_ids if "file_ids" in body.model_fields_set else chat["file_ids"], scope)
    with s.conn:
        if body.title is not None:
            s.conn.execute("UPDATE chats SET title = ? WHERE id = ?", (body.title, chat_id))
        if "folder_id" in body.model_fields_set:
            s.conn.execute("UPDATE chats SET module_id = ?, folder_id = ? WHERE id = ?", (*_scope(s, body.folder_id), chat_id))
        if "file_ids" in body.model_fields_set:
            _set_files(s, chat_id, body.file_ids)
    return _chat(s, chat_id)


@router.delete("/chats/{chat_id}")
def delete_chat(chat_id: int, s: Store = Depends(store)):
    _chat(s, chat_id)
    with s.conn:
        s.conn.execute("DELETE FROM chats WHERE id = ?", (chat_id,))
    return {"ok": True}


@router.post("/chats/{chat_id}/messages")
def ask(chat_id: int, body: MessageIn, request: Request, s: Store = Depends(store)):
    """Antwort als NDJSON-Stream: {type: sources}, {type: token}…, dann {type: done} oder {type: error}."""
    chat = _chat(s, chat_id)
    book = notebooks.notebook(s, chat["notebook_id"], writable=True) if chat["notebook_id"] is not None else None
    settings = load(s.conn)
    model = _chat_model(s, settings, chat["module_id"])
    if not model:
        raise UserError("Bitte zuerst in den Einstellungen ein Chat-Modell auswählen.")

    history = [
        dict(r)
        for r in s.conn.execute(
            "SELECT role, content FROM messages WHERE chat_id = ? ORDER BY id DESC LIMIT ?", (chat_id, HISTORY)
        )
    ][::-1]
    previous = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
    # shortcut: Rückfragen („Und bei Milgram?“) werden zusammen mit der vorigen Frage gesucht; ein eigener
    # Umformulierungs-Aufruf ans Modell wäre genauer, kostet auf dem Intel-Mac aber viele Sekunden
    query = f"{previous}\n{body.content}" if previous else body.content
    count = FAST_SOURCES if settings["fast_mode"] else SOURCES
    module = s.folder(chat["module_id"]) if chat["module_id"] else None
    web = settings["web_search"]
    if web:  # Internetsuche (Schalter im Chat): nur die Frage geht an Exa, das lokale Modell schreibt die Antwort
        sources = [{"n": n, **h} for n, h in enumerate(exa.search(settings["exa_api_key"], query, count), 1)]
    else:
        hits = search(
            s, request.app.state.index, request.app.state.embed, query, chat["folder_id"] or chat["module_id"], count,
            file_ids=chat["file_ids"], fach=module and module["fach"], embed_model=settings["embed_model"],
        )
        sources = [
            {
                "n": n,
                **{k: h[k] for k in ("file_id", "file", "module", "folder", "page")},
                "label": label(h["file"], h["page"], h["heading"]),
                "text": h["text"],
            }
            for n, h in enumerate(hits, 1)
        ]
    if sources:
        fach_name = fach.FAECHER.get(module["fach"] or "", {}).get("name") if module else None
        messages = build_messages(body.content, sources, history, fast=settings["fast_mode"], notebook=book, fach_name=fach_name, web=web)
        start = partial(get_provider(settings).chat_stream, model, messages)
    elif web:
        start = partial(iter, [f"{WEB_NOTHING_FOUND} Versuch es mit anderen Stichworten."])
    else:
        reason = (
            "In diesem Notebook sind noch keine eingeschlossenen Quellen durchsuchbar. Bitte Quellen hinzufügen oder einlesen lassen."
            if book is not None else
            "Die ausgewählten Dateien sind in diesem Bereich nicht mehr durchsuchbar. Bitte starte einen neuen Chat mit einer anderen Auswahl."
            if chat["file_ids"] is not None else "In diesem Bereich gibt es noch keine durchsuchbaren Dateien."
        )
        start = partial(iter, [f"{NOTHING_FOUND} {reason}"])
    question = (chat_id, body.content, chat["title"] == NEW_TITLE)
    track = partial(request.app.state.track, schnellmodus=settings["fast_mode"], internet=web)
    return StreamingResponse(_stream(request.app.state.db_path, question, sources, start, track), media_type="application/x-ndjson")


def _chat_model(s: Store, settings: dict, module_id: int | None) -> str:
    """Eigenes Modell des Moduls, sonst das Fachmodell (falls installiert), sonst das Standard-Chatmodell."""
    module = s.folder(module_id) if module_id else None
    if module is None:
        return settings["chat_model"]
    return module["chat_model"] or fach.model(module["fach"], settings) or settings["chat_model"]


class WarmupIn(BaseModel):
    folder_id: int | None = None  # Modul oder Ordner darin: das Modul kann ein eigenes Chat-Modell haben
    learn: bool = False  # Lernmodell (Karten, Glossar, Abfrage) statt Chat-Modell


@router.post("/warmup")
def warmup(body: WarmupIn, s: Store = Depends(store)):
    """Lädt die Modelle schon beim Öffnen von Chat oder Lernen; antwortet sofort, geladen wird im Hintergrund."""
    settings = load(s.conn)
    if body.learn:
        model = jobs.learning_model(settings)
    else:
        model = _chat_model(s, settings, s.module_of(body.folder_id) if body.folder_id is not None else None)
    Thread(target=warm_up, args=(settings, model), daemon=True).start()
    return {"ok": True}


def _line(**event) -> str:
    return json.dumps(event, ensure_ascii=False) + "\n"


def _execute(db_path: Path, sql: str, args: tuple) -> int | None:
    conn = connect(db_path)  # eigene Verbindung: die der Anfrage ist beim Streamen schon zu
    try:
        with conn:
            return conn.execute(sql, args).lastrowid
    finally:
        conn.close()


def _stream(
    db_path: Path,
    question: tuple[int, str, bool],
    sources: list[dict],
    start: Callable[[], Iterator[str]],
    track: Callable[..., object] = lambda *a, **k: None,
) -> Iterator[str]:
    """Erst die gefundenen Stellen (sofort), dann die Antwort.

    Ollama schickt bis zum ersten Wort nichts, auf dem Intel-Mac 1–3 Minuten; so kann sie schon die Stellen lesen.
    Die Frage wird erst gespeichert, wenn das Modell antwortet: Ist Ollama aus, bleibt der Chat unverändert.
    """
    chat_id, content, retitle = question
    answer: list[str] = []
    tokens = None
    saved = asked = False
    began, first = time.monotonic(), None
    outcome = {"neustart": False, "fehler": False, "abgebrochen": True}  # abgebrochen, bis done oder error kommt

    def save(suffix: str = "") -> int | None:
        nonlocal saved
        text = "".join(answer) + suffix
        if saved or not answer:
            return None
        saved = True
        return _execute(
            db_path,
            "INSERT INTO messages (chat_id, role, content, sources) VALUES (?, 'assistant', ?, ?)",
            (chat_id, text, json.dumps(sources, ensure_ascii=False)),
        )

    try:
        yield _line(type="sources", sources=sources)
        for attempt in (1, 2):
            tokens = start()  # Verbindungs- und Modellfehler fallen hier auf, noch vor dem ersten Wort
            for text in _stop_after_nothing_found(tokens) if sources else tokens:
                if attempt == 1 and FOREIGN_SCRIPT.search(text):
                    break  # ins Chinesische gerutscht: einmal von vorn, statt Unlesbares stehen zu lassen
                if not asked:
                    asked = True
                    _execute(db_path, "INSERT INTO messages (chat_id, role, content) VALUES (?, 'user', ?)", (chat_id, content))
                    if retitle:
                        _execute(db_path, "UPDATE chats SET title = ? WHERE id = ?", (content[:80], chat_id))
                if first is None:
                    first = time.monotonic()
                answer.append(text)
                yield _line(type="token", text=text)
            else:
                break
            _close(tokens)
            answer.clear()
            outcome["neustart"] = True
            yield _line(type="restart")
        outcome["abgebrochen"] = False
        yield _line(type="done", message_id=save())
    except ProviderError as e:
        outcome.update(fehler=True, abgebrochen=False)
        track("error", code=error_code(e), ort="chat")
        save(f"\n\n(Antwort abgebrochen: {e})")
        yield _line(type="error", detail=str(e))
    finally:
        save()  # Browser hat die Verbindung getrennt: Bisheriges trotzdem behalten
        _close(tokens)  # beendet auch die Anfrage an das Modell
        text = "".join(answer)
        track(
            "chat_answer", **outcome, quellen=len(sources), belege=len(set(re.findall(r"\[(\d+)\]", text))),
            nichts_gefunden=text.startswith((NOTHING_FOUND, WEB_NOTHING_FOUND)), gesamt_ms=round((time.monotonic() - began) * 1000),
            erstes_wort_ms=round((first - began) * 1000) if first else None,
        )  # fmt: skip


def _stop_after_nothing_found(tokens: Iterator[str]) -> Iterator[str]:
    """Beginnt die Antwort mit „nichts gefunden“, ist danach Schluss. Mit dem ausführlicheren Antwortstil (FEL-158) redete
    qwen2.5:7b dort weiter, mit Wissen von außen (§ 823 BGB frei erfunden als Mietrecht); der Prompt allein hielt es nicht auf."""
    text = ""
    for token in tokens:
        before, text = text, text + token
        if done := next((nf for nf in (NOTHING_FOUND, WEB_NOTHING_FOUND) if text.startswith(nf)), None):
            if len(before) < len(done):
                yield done[len(before):]
            return
        yield token


def _close(tokens) -> None:
    if close := getattr(tokens, "close", None):
        close()
