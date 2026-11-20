import argparse
import os
import sys
import threading
import time
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import cards, chat, glossary, jobs, notebooks, onboarding, quiz, settings, summaries, youtube
from .api import router
from .db import connect, migrate
from .indexing import Indexer, setup_models
from .providers import ProviderError, ollama_embed
from .search import Index
from .storage import INBOX, Store, UserError
from .telemetry import Sender, Tracker, close_open_sessions, error_code, system_info

HOST, PORT = "127.0.0.1", int(os.environ.get("STUDIRAG_PORT", 8765))
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def create_app(data_dir: Path | None = None, embed=None, executor=None, start_worker: bool = True) -> FastAPI:
    """embed/executor/start_worker gibt es für Tests (Fake-Embeddings, Docling im selben Prozess)."""
    data_dir = Path(data_dir or os.environ.get("STUDIRAG_DATA") or Path.home() / "StudiRAG")
    # Kein Netz zur Laufzeit: Modelle kommen aus dem lokalen Cache (geladen per --setup)
    for var in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY"):
        os.environ.setdefault(var, "1")
    internal = data_dir / ".studirag"

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.job_stop.clear()
        internal.mkdir(parents=True, exist_ok=True)
        app.state.index = Index(internal / "index")
        conn = connect(app.state.db_path)
        try:
            migrate(conn)
            jobs.recover(conn)
            Store(conn, app.state.modules_dir).reconcile()
            app.state.index.purge(conn)
            close_open_sessions(conn)
            s = settings.load(conn)
            settings.save(conn, {"sessions": s["sessions"] + 1, "first_start": s["first_start"] or time.time()})
            counts = conn.execute(
                """SELECT (SELECT COUNT(*) FROM folders WHERE parent_id IS NULL AND name != ?),
                          (SELECT COUNT(*) FROM files), (SELECT COUNT(*) FROM cards WHERE status = 'active')""",
                (INBOX,),
            ).fetchone()
        finally:
            conn.close()
        app.state.track(
            "app_start", **system_info(), chat_modell=s["chat_model"], lern_modell=s["cards_model"],
            such_modell=s["embed_model"], anbieter=s["provider"], schnellmodus=s["fast_mode"],
            sitzung_nr=s["sessions"] + 1, module=counts[0], dateien=counts[1], karten=counts[2],
        )  # fmt: skip
        indexer = Indexer(
            app.state.db_path, app.state.modules_dir, app.state.cache_dir, app.state.index, app.state.embed, executor,
            app.state.track,
        )  # fmt: skip
        app.state.indexer = indexer
        app.state.sender = Sender(app.state.db_path)
        if start_worker:
            indexer.start()
            app.state.sender.start()  # sendet nur mit Zustimmung
        yield
        jobs.stop(app)
        indexer.stop()
        app.state.sender.stop()
        app.state.track.end_session()

    app = FastAPI(title="Félix.", lifespan=lifespan)
    app.state.modules_dir = data_dir / "Module"
    app.state.db_path = internal / "studirag.db"
    app.state.cache_dir = internal / "cache"  # Docling-Ergebnisse je Datei-Hash
    app.state.pull = {"running": False, "model": None, "completed": 0, "total": 0, "error": None}  # Modelle laden
    app.state.job_stop = threading.Event()
    app.state.track = Tracker(app.state.db_path)  # anonyme Nutzungsdaten, siehe telemetry.py

    def embed_with_settings(texts: list[str]) -> list[list[float]]:
        conn = connect(app.state.db_path)  # Einstellungen bei jedem Aufruf frisch: Wechsel greift sofort
        try:
            s = settings.load(conn)
        finally:
            conn.close()
        return ollama_embed(texts, s["ollama_url"].rstrip("/"), s["embed_model"])

    app.state.embed = embed or embed_with_settings

    @app.exception_handler(UserError)
    async def user_error(request: Request, exc: UserError):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @app.exception_handler(ProviderError)
    async def provider_error(request: Request, exc: ProviderError):
        place = {"quiz": "abfrage", "cards": "karten", "glossary": "glossar", "settings": "einstellungen"}
        app.state.track("error", code=error_code(exc), ort=place.get(request.url.path.split("/")[2], "sonst"))
        return JSONResponse({"detail": str(exc)}, status_code=503)

    @app.middleware("http")
    async def require_app_header(request: Request, call_next):
        # Fremde Webseiten können per Formular an 127.0.0.1 posten, aber keine eigenen Header setzen (CSRF)
        if request.method not in ("GET", "HEAD") and request.headers.get("x-studirag") != "1":
            return JSONResponse({"detail": "Anfrage abgelehnt."}, status_code=403)
        return await call_next(request)

    # Nur unser eigener Hostname: verhindert DNS-Rebinding von fremden Webseiten
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    app.include_router(router)
    app.include_router(settings.router)
    app.include_router(chat.router)
    app.include_router(cards.router)
    app.include_router(glossary.router)
    app.include_router(jobs.router)
    app.include_router(summaries.router)
    app.include_router(notebooks.router)
    app.include_router(youtube.router)
    app.include_router(quiz.router)
    app.include_router(onboarding.router)
    if FRONTEND_DIST.exists():
        app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
    return app


def run() -> None:
    parser = argparse.ArgumentParser(prog="studirag")
    parser.add_argument("--window", action="store_true", help="im eigenen App-Fenster statt im Browser öffnen")
    parser.add_argument("--no-open", action="store_true", help="weder Browser noch Fenster öffnen")
    parser.add_argument("--setup", action="store_true", help="einmalig Modelle herunterladen (braucht Internet)")
    args = parser.parse_args()
    if args.setup:
        setup_models()
        return

    url = f"http://{HOST}:{PORT}"
    if _already_running(url):  # zweiter Doppelklick: nur Fenster bzw. Browser öffnen
        if args.window:
            _open_window(url)
        elif not args.no_open:
            webbrowser.open(url)
        return

    server = uvicorn.Server(uvicorn.Config(create_app(), host=HOST, port=PORT))
    # Warten über ein Event statt thread.join(): ein von Ctrl+C unterbrochenes join() markiert in Python 3.12
    # den noch laufenden Thread als beendet, dann stürbe der Server ohne Herunterfahren
    stopped = threading.Event()

    def serve():
        try:
            server.run()
        finally:
            stopped.set()

    threading.Thread(target=serve, daemon=True).start()
    while not server.started and not stopped.is_set():
        time.sleep(0.05)
    if not server.started:
        raise SystemExit(f"Félix konnte nicht starten: Ein anderes Programm benutzt Port {PORT}.")
    try:
        if args.window:
            _open_window(url)  # blockiert, bis das Fenster geschlossen wird
        else:
            if not args.no_open:
                webbrowser.open(url)
            while not stopped.wait(0.5):
                pass
    except KeyboardInterrupt:
        pass
    # Sauber herunterfahren: beendet auch einen laufenden Docling-Kindprozess (sonst bliebe die App unsichtbar aktiv)
    server.should_exit = True
    stopped.wait(15)


def _already_running(url: str) -> bool:
    try:
        return "counts" in httpx.get(f"{url}/api/status", timeout=1).json()
    except (httpx.HTTPError, ValueError):
        return False


def _open_window(url: str) -> None:
    import webview

    if sys.platform == "darwin":  # Name in der Menüleiste „Félix.“ statt „Python“
        try:
            from Foundation import NSBundle

            bundle = NSBundle.mainBundle()
            (bundle.localizedInfoDictionary() or bundle.infoDictionary())["CFBundleName"] = "Félix."
        except Exception:
            pass
    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.create_window("Félix.", url, width=1280, height=840, min_size=(900, 600))
    # Windows (WinForms) braucht eine .ico-Datei, mit dem PNG stürzt das Fenster ab; icon.ico ist per Pillow aus icon.png erzeugt
    webview.start(icon=str(Path(__file__).with_name("icon.ico" if sys.platform == "win32" else "icon.png")))
