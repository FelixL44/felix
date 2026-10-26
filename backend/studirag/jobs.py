"""Aufträge ans Sprachmodell im Hintergrund (Karteikarten, Glossar).

Sie laufen nacheinander, weil Ollama ohnehin nur eine Anfrage zügig rechnet. Der Status liegt nur im Speicher;
was ein Auftrag erzeugt hat, steht sofort in SQLite und überlebt einen Neustart.
"""

import json
import logging
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable

from fastapi import APIRouter, FastAPI, Request

from .db import connect
from .providers import FOREIGN_SCRIPT, ProviderError, get_provider
from .search import label
from .settings import load
from .storage import Conflict, Store, UserError
from .telemetry import error_code

log = logging.getLogger("studirag.jobs")
router = APIRouter(prefix="/api")
_one_at_a_time = threading.Lock()


def start(app: FastAPI, kind: str, file: dict, module_id: int, count: int, work: Callable[[dict], int]) -> dict:
    job = {
        "id": uuid.uuid4().hex[:8],
        "kind": kind,  # "cards" | "glossary"
        "file_id": file["id"],
        "file": file["name"],
        "module_id": module_id,
        "count": count,
        "status": "waiting",
        "error": None,
        "created": 0,
        "started": time.time(),
    }
    app.state.jobs[job["id"]] = job
    threading.Thread(target=_run, args=(app, job, work), daemon=True).start()
    return job


def _run(app: FastAPI, job: dict, work: Callable[[dict], int]) -> None:
    place = {"cards": "karten", "glossary": "glossar"}[job["kind"]]
    with _one_at_a_time:
        job["status"] = "running"
        began = time.monotonic()
        try:
            job["created"] = work(job)
            job["status"] = "done"
            seconds = time.monotonic() - began
            if job["kind"] == "cards":
                app.state.track(
                    "cards_generated", vorgeschlagen=job["created"], erhalten=job.get("received", 0),
                    gewuenscht=job["count"], dauer_s=seconds,
                )  # fmt: skip
            else:
                app.state.track("glossary_generated", anzahl=job["created"], erhalten=job.get("received", 0), dauer_s=seconds)
        except (ProviderError, UserError) as e:
            job["status"], job["error"] = "error", str(e)
            if isinstance(e, ProviderError):
                app.state.track("error", code=error_code(e), ort=place)
        except Exception:
            log.exception("Auftrag %s für Datei %s fehlgeschlagen", job["kind"], job["file_id"])
            job["status"], job["error"] = "error", "Unerwarteter Fehler. Details stehen im Protokoll."
            app.state.track("error", code="unerwartet", ort=place)


@router.get("/jobs")
def jobs(request: Request, kind: str | None = None):
    found = [j for j in request.app.state.jobs.values() if kind is None or j["kind"] == kind]
    return sorted(found, key=lambda j: j["started"], reverse=True)


BATCH_CHARS = 7000  # ~1.800 Tokens Unterlagen je Anfrage; mehr macht es auf dem Intel-Mac sehr langsam


def indexed_file(s: Store, file_id: int) -> dict:
    file, _ = s.file(file_id)
    if file["status"] != "done":
        raise Conflict("Die Datei ist noch nicht eingelesen. Das geht erst, wenn sie durchsuchbar ist.")
    return dict(file)


def learning_model(settings: dict) -> str:
    """Modell für Karteikarten, Glossar und Abfragen: gründlicher als das schnelle Chat-Modell."""
    model = settings["cards_model"] or settings["chat_model"]
    if not model:
        raise UserError("Bitte zuerst in den Einstellungen ein Modell auswählen.")
    return model


def sections(file_name: str, batch: list[dict]) -> str:
    return "\n\n".join(f"[{n}] {label(file_name, c['page'], c['heading'])}\n{c['text']}" for n, c in enumerate(batch, 1))


def batches(chunks: list[dict]) -> list[list[dict]]:
    found, current, size = [], [], 0
    for chunk in chunks:
        if current and size + len(chunk["text"]) > BATCH_CHARS:
            found.append(current)
            current, size = [], 0
        current.append(chunk)
        size += len(chunk["text"])
    return found + ([current] if current else [])


def pick_evenly(items: list, wanted: int) -> list:
    """Abschnitte gleichmäßig über die Datei verteilt, damit nicht nur der Anfang drankommt."""
    if wanted >= len(items):
        return items
    if wanted == 1:
        return [items[len(items) // 2]]
    indices = sorted({round(i * (len(items) - 1) / (wanted - 1)) for i in range(wanted)})
    return [items[i] for i in indices]


def over_file(
    app: FastAPI,
    job: dict,
    per_batch: int,
    prompt: str,
    schema: dict,
    key: str,
    save: Callable[[sqlite3.Connection, dict, dict], int],
) -> int:
    """Schickt gleichmäßig verteilte Abschnitte der Datei ans Modell; save(conn, eintrag, quell_abschnitt) speichert."""
    conn = connect(app.state.db_path)
    try:
        settings = load(conn)
        model = learning_model(settings)
        chunks = app.state.index.file_chunks(job["file_id"])
        if not chunks:
            raise UserError("In dieser Datei wurde kein Text gefunden.")
        picked = pick_evenly(batches(chunks), -(-job["count"] // per_batch))
        wanted = [job["count"] // len(picked) + (i < job["count"] % len(picked)) for i in range(len(picked))]
        provider, created = get_provider(settings), 0
        for batch, n in zip(picked, wanted):
            messages = [{"role": "system", "content": prompt.format(n=n)}, {"role": "user", "content": sections(job["file"], batch)}]
            items = provider.complete_json(model, messages, schema).get(key, [])[:n]
            job["received"] = job.get("received", 0) + len(items)  # vom Modell geliefert, vor dem Aussortieren
            for item in items:
                if FOREIGN_SCRIPT.search(json.dumps(item, ensure_ascii=False)):
                    continue  # ins Chinesische gerutscht
                number = item.get("abschnitt")
                source = batch[number - 1] if isinstance(number, int) and 1 <= number <= len(batch) else batch[0]
                created += save(conn, item, source)
        return created
    finally:
        conn.close()
