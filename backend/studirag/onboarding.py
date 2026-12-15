"""Einrichtung in der App: Läuft Ollama? Sind die Modelle da? Fehlende Modelle lädt Vivi mit Fortschrittsanzeige.

Ollama selbst muss sie von Hand installieren (eine App darf keine Programme installieren), den Rest erledigt ein Knopf.
"""

import json
import threading

import httpx
from fastapi import APIRouter, Depends, Request

from .api import store
from .providers import ProviderError, local_url, short
from .settings import load
from .storage import Store, UserError

router = APIRouter(prefix="/api")
SIZES = {"bge-m3": "1,2 GB", "qwen3.5:9b": "6,6 GB", "qwen2.5:7b": "4,7 GB", "qwen2.5:3b": "1,9 GB", "llama3.1:8b": "4,9 GB"}


def needed(settings: dict) -> list[tuple[str, str]]:
    """(Modell, wofür) in Ladereihenfolge: das Suchmodell zuerst, dann kann das Einlesen schon anfangen."""
    wanted = [(settings["embed_model"], "Suchmodell")]
    if settings["provider"] == "ollama":
        wanted += [(settings["chat_model"], "Sprachmodell"), (settings["cards_model"], "Lernmodell")]
    found: dict[str, tuple[str, str]] = {}
    for model, role in wanted:
        if model and short(model) not in found:
            found[short(model)] = (model, role)
    return list(found.values())


def installed(url: str) -> set[str] | None:
    """Modelle in Ollama; None = Ollama läuft nicht."""
    url = local_url(url)
    try:
        return {short(m["name"]) for m in httpx.get(f"{url}/api/tags", timeout=5, trust_env=False, follow_redirects=False).json()["models"]}
    except (httpx.HTTPError, ValueError, KeyError):
        return None


@router.get("/setup")
def status(request: Request, s: Store = Depends(store)):
    settings = load(s.conn)
    have = installed(settings["ollama_url"])
    models = [
        {"name": model, "role": role, "size": SIZES.get(short(model)), "installed": have is not None and short(model) in have}
        for model, role in needed(settings)
    ]
    return {"ollama": have is not None, "models": models, "pull": request.app.state.pull}


@router.post("/setup/pull")
def pull(request: Request, s: Store = Depends(store)):
    """Lädt alle fehlenden Modelle nacheinander im Hintergrund; den Fortschritt zeigt GET /api/setup."""
    state = request.app.state.pull
    if state["running"]:
        return state
    settings = load(s.conn)
    have = installed(settings["ollama_url"])
    if have is None:
        raise UserError("Ollama läuft nicht. Bitte zuerst Ollama öffnen.")
    missing = [model for model, _ in needed(settings) if short(model) not in have]
    state.update(running=True, model=None, completed=0, total=0, error=None)
    threading.Thread(target=_pull_all, args=(state, settings["ollama_url"].rstrip("/"), missing), daemon=True).start()
    return state


def _pull_all(state: dict, url: str, models: list[str]) -> None:
    try:
        url = local_url(url)
        for model in models:
            state.update(model=model, completed=0, total=0)
            # Ollama meldet den Fortschritt zeilenweise als JSON, je Teil der Datei mit total/completed
            with httpx.stream("POST", f"{url}/api/pull", json={"model": model}, timeout=httpx.Timeout(10, read=600), trust_env=False, follow_redirects=False) as r:
                if r.status_code != 200:
                    state["error"] = f"Ollama konnte „{model}“ nicht laden (Fehler {r.status_code})."
                    return
                for line in r.iter_lines():
                    event = json.loads(line) if line.strip() else {}
                    if "error" in event:
                        state["error"] = f"Ollama konnte „{model}“ nicht laden: {event['error']}"
                        return
                    if event.get("total"):
                        state.update(completed=event.get("completed", 0), total=event["total"])
    except ProviderError as e:
        state["error"] = str(e)
    except (httpx.HTTPError, ValueError):
        state["error"] = "Das Laden wurde unterbrochen. Ist das Internet verbunden? Bitte noch einmal versuchen."
    finally:
        state.update(running=False, model=None)
