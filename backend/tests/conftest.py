import hashlib
import os
import shutil
import socket
import sys
from concurrent.futures import Executor, Future
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

for _var in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY"):
    os.environ[_var] = "1"

from studirag import indexing, storage  # noqa: E402
from studirag.main import create_app  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "testdata"))


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Jeder Verbindungsversuch nach außen lässt den Test scheitern („kein Netz“ als Test, nicht als Behauptung).

    Erfasst nur Python-Sockets; nativer Code (Rust/C) wird hiermit nicht geprüft.
    """
    def guarded(real):
        def connect(sock, address):
            if sock.family != socket.AF_UNIX and address[0] not in ("127.0.0.1", "::1", "localhost"):
                raise AssertionError(f"Verbindung nach außen: {address}")
            return real(sock, address)

        return connect

    monkeypatch.setattr(socket.socket, "connect", guarded(socket.socket.connect))
    monkeypatch.setattr(socket.socket, "connect_ex", guarded(socket.socket.connect_ex))


@pytest.fixture(autouse=True)
def no_fachpakete(tmp_path, monkeypatch):
    """Lokal gebaute Fachpakete (studirag/fach/, nicht eingecheckt) dürfen Tests nicht beeinflussen."""
    from studirag import fach

    monkeypatch.setattr(fach, "PAKETE", tmp_path / "keine-fachpakete")
    fach.paket.cache_clear()
    yield
    fach.paket.cache_clear()


class InlineExecutor(Executor):
    """Führt Docling im Testprozess aus statt im Kindprozess (schneller, Netzsperre greift)."""

    def submit(self, fn, /, *args, **kwargs):
        future = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except BaseException as e:
            future.set_exception(e)
        return future


def fake_embed(texts):
    return [[b / 255 for b in hashlib.sha256(t.encode()).digest()[:8]] for t in texts]


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    bin_dir = tmp_path / "papierkorb"
    bin_dir.mkdir()
    monkeypatch.setattr(storage, "trash", lambda p: shutil.move(p, bin_dir / Path(p).name))
    return tmp_path / "StudiRAG"


@pytest.fixture
def telemetry_on(data_dir):
    """Nutzungsstatistik schon vor dem Start erlaubt (sonst zählt Félix nichts, auch nicht app_start)."""
    from studirag import settings
    from studirag.db import connect, migrate

    (data_dir / ".studirag").mkdir(parents=True)
    conn = connect(data_dir / ".studirag/studirag.db")
    migrate(conn)
    settings.save(conn, {"telemetry": True})
    conn.close()


@pytest.fixture
def client(data_dir):
    """App ohne Hintergrund-Thread; Tests rufen app.state.indexer.drain() selbst auf."""
    app = create_app(data_dir, embed=fake_embed, executor=InlineExecutor(), start_worker=False)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Felix-Token": app.state.session_token, "X-Studirag": "1"}) as c:
        yield c


@pytest.fixture
def paragraphs_as_pages(monkeypatch):
    """Ersetzt Docling: jeder Absatz einer Datei wird ein Chunk, Absatz n = Seite n (Format egal)."""

    def fake(path, sha, cache_dir):
        paragraphs = Path(path).read_text().split("\n\n")
        return [{"page": n, "heading": "Überschrift", "text": t} for n, t in enumerate(paragraphs, 1)]

    monkeypatch.setattr(indexing, "process_document", fake)


def upload(c, files: dict[str, str]):
    """files: Pfad mit Modul vorne → Inhalt; oberster Ordner wird Modul. Indexiert danach."""
    c.post("/api/files", data={"paths": list(files)}, files=[("files", ("x", t.encode())) for t in files.values()])
    c.app.state.indexer.drain()


def folder(c, name):
    return next(f["id"] for f in c.get("/api/tree").json()["folders"] if f["name"] == name)
