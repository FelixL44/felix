"""Persistente Aufträge: Neustart, atomare Abschnitte, Wiederholung und Schutz vor alten Workern."""

import threading

import pytest
from fastapi.testclient import TestClient

from conftest import InlineExecutor, fake_embed, folder, upload
from studirag import cards, jobs
from studirag.db import connect
from studirag.main import create_app
from studirag.providers import ProviderError
from studirag.storage import UserError
from test_cards import FakeModel, wait_for

pytestmark = pytest.mark.usefixtures("paragraphs_as_pages")


@pytest.fixture
def corpus(client):
    upload(client, {"Testmodul/Paper/test.txt": "Erster Teil " + "A" * 5000 + "\n\nZweiter Teil " + "B" * 5000})
    return client, client.get("/api/tree").json()["files"][0]["id"]


class DeferredThread:
    def __init__(self, target, args, daemon):
        self.target, self.args = target, args

    def start(self):
        pass


class TwoBatches:
    def __init__(self, fail=True):
        self.calls = 0
        self.fail = fail

    def __call__(self, settings):
        return self

    def complete_json(self, model, messages, schema):
        self.calls += 1
        if self.fail and self.calls == 2:
            raise ProviderError("Test: beim zweiten Teil unterbrochen")
        letter = "A" if "AAAA" in messages[1]["content"] else "B"
        return {"karten": [{"frage": f"Frage {letter}", "antwort": f"Antwort {letter}", "abschnitt": 1}]}


def test_restart_preserves_progress_and_retry_does_not_repeat_completed_batches(corpus, monkeypatch, data_dir):
    c, file_id = corpus
    first = TwoBatches()
    monkeypatch.setattr(jobs, "get_provider", first)
    job = c.post("/api/cards/generate", json={"file_id": file_id, "count": 10}).json()
    failed = wait_for(c, job["id"])
    assert (failed["created"], failed["received"], failed["next_batch"], failed["total"]) == (1, 1, 1, 2)
    conn = connect(c.app.state.db_path)
    try:
        with conn:
            conn.execute("UPDATE jobs SET status = 'running' WHERE id = ?", (job["id"],))  # Stand bei einem harten Abbruch.
    finally:
        conn.close()
    app = create_app(data_dir, embed=fake_embed, executor=InlineExecutor(), start_worker=False)
    second = TwoBatches(fail=False)
    monkeypatch.setattr(jobs, "get_provider", second)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Felix-Token": app.state.session_token, "X-Studirag": "1"}) as reopened:
        interrupted = reopened.get(f"/api/jobs/{job['id']}").json()
        assert interrupted["status"] == "interrupted" and interrupted["created"] == 1
        assert reopened.post(f"/api/jobs/{job['id']}/retry").status_code == 200
        done = wait_for(reopened, job["id"])
        assert (done["status"], done["created"], done["received"], done["next_batch"], done["attempt"]) == ("done", 2, 2, 2, 1)
        assert second.calls == 1
        assert sorted(d["front"] for d in reopened.get("/api/cards?status=draft").json()) == ["Frage A", "Frage B"]
        assert reopened.post(f"/api/jobs/{job['id']}/retry").status_code == 409


def test_duplicate_active_jobs_and_retries_are_rejected(corpus, monkeypatch):
    c, file_id = corpus
    monkeypatch.setattr(jobs, "Thread", DeferredThread)
    job = c.post("/api/cards/generate", json={"file_id": file_id}).json()
    assert c.post("/api/cards/generate", json={"file_id": file_id}).status_code == 409
    assert c.post(f"/api/jobs/{job['id']}/retry").status_code == 409
    assert len(c.get("/api/jobs").json()) == 1


def test_an_old_worker_cannot_overwrite_a_new_attempt(corpus, monkeypatch):
    c, file_id = corpus
    monkeypatch.setattr(jobs, "Thread", DeferredThread)
    job = c.post("/api/cards/generate", json={"file_id": file_id}).json()
    conn = connect(c.app.state.db_path)
    try:
        old = jobs._job(conn, job["id"])
        jobs.recover(conn)
    finally:
        conn.close()
    assert c.post(f"/api/jobs/{job['id']}/retry").status_code == 200
    jobs._run(c.app, old)
    current = c.get(f"/api/jobs/{job['id']}").json()
    assert current["attempt"] == 1 and current["status"] == "waiting"
    assert c.get("/api/cards?status=draft").json() == []


def test_a_failed_batch_rolls_back_its_results_and_progress(corpus, monkeypatch):
    c, file_id = corpus
    model = FakeModel({"karten": [{"frage": "A"}, {"frage": "B"}]})
    monkeypatch.setattr(jobs, "get_provider", model)

    def broken_work(app, job):
        def save(conn, item, source):
            if item["frage"] == "B":
                raise UserError("Test: Speichern fehlgeschlagen")
            conn.execute("INSERT INTO cards (module_id, front, back, file_id) VALUES (?, 'A', 'Antwort', ?)", (job["module_id"], job["file_id"]))
            return 1
        return jobs.over_file(app, job, 5, "Test", {}, "karten", save)

    monkeypatch.setattr(cards, "generate_cards", broken_work)
    job = c.post("/api/cards/generate", json={"file_id": file_id}).json()
    failed = wait_for(c, job["id"])
    assert (failed["status"], failed["created"], failed["received"], failed["next_batch"]) == ("error", 0, 0, 0)
    assert c.get("/api/cards").json() == []


def test_changed_content_prevents_retry_from_using_old_progress(corpus, monkeypatch):
    c, file_id = corpus
    monkeypatch.setattr(jobs, "get_provider", TwoBatches())
    job = c.post("/api/cards/generate", json={"file_id": file_id, "count": 10}).json()
    wait_for(c, job["id"])
    c.put(f"/api/files/{file_id}/text", json={"text": "Geänderter Lernstoff", "done": True})
    c.app.state.indexer.drain()
    second = TwoBatches(fail=False)
    monkeypatch.setattr(jobs, "get_provider", second)
    c.post(f"/api/jobs/{job['id']}/retry")
    failed = wait_for(c, job["id"])
    assert "Inhalte der Datei haben sich geändert" in failed["error"] and second.calls == 0
    assert failed["created"] == 1


def test_deleted_source_ids_are_not_reused_and_module_deletion_removes_jobs(corpus, monkeypatch):
    c, file_id = corpus
    monkeypatch.setattr(jobs, "get_provider", FakeModel(error=ProviderError("Testfehler")))
    job = c.post("/api/cards/generate", json={"file_id": file_id}).json()
    wait_for(c, job["id"])
    c.delete(f"/api/files/{file_id}")
    upload(c, {"Testmodul/Paper/ersatz.txt": "Anderer Text"})
    assert c.get(f"/api/jobs/{job['id']}").json()["file_id"] is None
    assert c.post(f"/api/jobs/{job['id']}/retry").status_code == 404
    c.delete(f"/api/folders/{folder(c, 'Testmodul')}")
    assert c.get("/api/jobs").json() == []


def test_shutdown_blocks_inflight_results(corpus, monkeypatch):
    c, file_id = corpus
    entered, release, exited = threading.Event(), threading.Event(), threading.Event()

    class SlowModel(FakeModel):
        def complete_json(self, *args):
            entered.set()
            assert release.wait(5)
            return {"karten": [{"frage": "Zu spät", "antwort": "Nicht speichern", "abschnitt": 1}]}

    original = jobs._run
    def run(*args):
        try:
            original(*args)
        finally:
            exited.set()

    monkeypatch.setattr(jobs, "_run", run)
    monkeypatch.setattr(jobs, "get_provider", SlowModel())
    job = c.post("/api/cards/generate", json={"file_id": file_id}).json()
    assert entered.wait(5)
    jobs.stop(c.app)
    release.set()
    assert exited.wait(5)
    assert c.get(f"/api/jobs/{job['id']}").json()["status"] == "interrupted"
    assert c.get("/api/cards?status=draft").json() == []


def test_oversized_chunks_are_split_without_losing_text_or_page():
    chunk = {"page": 4, "heading": "Beispiel", "text": "A" * (jobs.BATCH_CHARS * 2 + 1)}
    batches = jobs.batches([chunk])
    assert len(batches) == 3
    assert all(sum(len(c["text"]) for c in b) <= jobs.BATCH_CHARS for b in batches)
    assert "".join(c["text"] for b in batches for c in b) == chunk["text"]
    assert all(c["page"] == 4 and c["heading"] == "Beispiel" for b in batches for c in b)


def test_cancel_discards_the_inflight_answer_and_keeps_finished_parts_for_retry(corpus, monkeypatch):
    c, file_id = corpus
    entered, release, exited = threading.Event(), threading.Event(), threading.Event()

    class SecondPartSlow(TwoBatches):
        def complete_json(self, model, messages, schema):
            if self.calls == 1:
                entered.set()
                assert release.wait(5)
            return super().complete_json(model, messages, schema)

    original = jobs._run
    def run(*args):
        try:
            original(*args)
        finally:
            exited.set()

    monkeypatch.setattr(jobs, "_run", run)
    monkeypatch.setattr(jobs, "get_provider", SecondPartSlow(fail=False))
    job = c.post("/api/cards/generate", json={"file_id": file_id, "count": 10}).json()
    assert entered.wait(5)
    cancelled = c.post(f"/api/jobs/{job['id']}/cancel").json()
    assert cancelled["status"] == "interrupted" and cancelled["error"] == jobs.CANCELLED
    release.set()
    assert exited.wait(5)
    after = c.get(f"/api/jobs/{job['id']}").json()
    assert (after["status"], after["error"], after["created"], after["next_batch"]) == ("interrupted", jobs.CANCELLED, 1, 1)
    assert [d["front"] for d in c.get("/api/cards?status=draft").json()] == ["Frage A"]
    assert c.post(f"/api/jobs/{job['id']}/cancel").status_code == 409

    monkeypatch.setattr(jobs, "_run", original)
    resumed = TwoBatches(fail=False)
    monkeypatch.setattr(jobs, "get_provider", resumed)
    assert c.post(f"/api/jobs/{job['id']}/retry").status_code == 200
    assert wait_for(c, job["id"])["status"] == "done"
    assert resumed.calls == 1  # nur der abgebrochene Teil


def test_only_stopped_jobs_can_be_hidden_and_hiding_keeps_results(corpus, monkeypatch):
    c, file_id = corpus
    monkeypatch.setattr(jobs, "Thread", DeferredThread)
    job = c.post("/api/cards/generate", json={"file_id": file_id}).json()
    assert c.delete(f"/api/jobs/{job['id']}").status_code == 409
    assert c.post(f"/api/jobs/{job['id']}/cancel").status_code == 200
    c.post("/api/cards", json={"module_id": folder(c, "Testmodul"), "front": "Eigene", "back": "Karte"})
    assert c.delete(f"/api/jobs/{job['id']}").status_code == 200
    assert c.get(f"/api/jobs/{job['id']}").status_code == 404
    assert c.delete("/api/jobs/gibt-es-nicht").status_code == 404
    assert c.post("/api/jobs/gibt-es-nicht/cancel").status_code == 404
    assert [card["front"] for card in c.get("/api/cards").json()] == ["Eigene"]


def test_restart_forgets_finished_card_and_glossary_jobs_but_keeps_failures_and_summaries(corpus):
    c, file_id = corpus
    module_id = folder(c, "Testmodul")
    conn = connect(c.app.state.db_path)
    try:
        with conn:
            for job_id, kind, status in [("k", "cards", "done"), ("g", "glossary", "done"), ("f", "cards", "error"), ("s", "summary", "done")]:
                conn.execute(
                    "INSERT INTO jobs (id, kind, file_id, file, module_id, count, status, started) VALUES (?, ?, ?, 'test.txt', ?, 5, ?, 0)",
                    (job_id, kind, file_id, module_id, status),
                )
        jobs.recover(conn)
    finally:
        conn.close()
    assert sorted(j["id"] for j in c.get("/api/jobs").json()) == ["f", "s"]
