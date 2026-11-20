"""Notebooks verwenden gemeinsame lokale Dateien, bleiben im Modul und verlieren keine Originale."""

import json

import pytest

from conftest import folder, upload
from studirag import chat, storage
from studirag.db import MIGRATIONS, connect, migrate
from test_chat import FakeModel, ask

pytestmark = pytest.mark.usefixtures("paragraphs_as_pages")


def create(c, module_id, name="Prüfung", description=""):
    response = c.post("/api/notebooks", json={"module_id": module_id, "name": name, "description": description})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def corpus(client, monkeypatch):
    upload(client, {"Modul/Paper/eins.txt": "Objektpermanenz ab acht Monaten.",
                    "Modul/Paper/zwei.txt": "Die Fremde Situation hat acht Episoden.",
                    "Anderes/Paper/fremd.txt": "Darf nie im Notebook-Chat auftauchen."})
    model = FakeModel()
    monkeypatch.setattr(chat, "get_provider", model)
    client.put("/api/settings", json={"chat_model": "testmodell"})
    files = {f["name"]: f["id"] for f in client.get("/api/tree").json()["files"]}
    book = create(client, folder(client, "Modul"), description="Schwerpunkt Bindung und Entwicklung")
    return client, book, files, model


def test_create_edit_archive_and_restore_are_module_scoped(corpus):
    c, book, files, _ = corpus
    assert book["archived"] is False
    assert c.post("/api/notebooks", json={"module_id": book["module_id"], "name": "PRÜFUNG"}).status_code == 409
    assert c.post("/api/notebooks", json={"module_id": folder(c, "Paper"), "name": "Falsch"}).status_code == 400
    assert c.get(f"/api/notebooks?module_id={folder(c, 'Anderes')}").json() == []
    c.post(f"/api/notebooks/{book['id']}/sources", json={"file_ids": [files["eins.txt"]]})
    assert c.get("/api/notebooks").json()[0]["source_count"] == 1
    changed = c.patch(f"/api/notebooks/{book['id']}", json={"name": "Klausur", "description": "Nur Bindung", "archived": True}).json()
    assert (changed["name"], changed["description"], changed["archived"]) == ("Klausur", "Nur Bindung", True)
    assert c.post("/api/chats", json={"notebook_id": book["id"]}).status_code == 409
    assert c.post(f"/api/notebooks/{book['id']}/notes", json={"title": "Nicht jetzt"}).status_code == 409
    assert c.patch(f"/api/notebooks/{book['id']}", json={"archived": False}).status_code == 200
    assert len(c.get(f"/api/notebooks/{book['id']}").json()["files"]) == 1


def test_sources_are_shared_and_unlinking_never_deletes_a_file(corpus):
    c, book, files, _ = corpus
    second = create(c, book["module_id"], "Hausarbeit")
    for b in (book, second):
        assert c.post(f"/api/notebooks/{b['id']}/sources", json={"file_ids": [files["eins.txt"], files["eins.txt"]]}).status_code == 200
    assert len(c.get("/api/tree").json()["files"]) == 3
    assert c.delete(f"/api/notebooks/{book['id']}/sources/{files['eins.txt']}").status_code == 200
    assert c.get(f"/api/notebooks/{book['id']}").json()["files"] == []
    assert c.get(f"/api/notebooks/{second['id']}").json()["files"][0]["id"] == files["eins.txt"]
    assert c.get(f"/api/files/{files['eins.txt']}/raw").status_code == 200


def test_invalid_source_batch_rolls_back_and_cannot_link_another_module(corpus):
    c, book, files, _ = corpus
    response = c.post(f"/api/notebooks/{book['id']}/sources", json={"file_ids": [files["eins.txt"], files["fremd.txt"]]})
    assert response.status_code == 400
    assert c.get(f"/api/notebooks/{book['id']}").json()["files"] == []
    assert c.post(f"/api/notebooks/{book['id']}/sources", json={"file_ids": [True]}).status_code == 422
    assert c.post(f"/api/notebooks/{book['id']}/sources", json={"file_ids": [99999]}).status_code == 404


def test_upload_and_pasted_text_are_local_files_and_indexed(corpus):
    c, book, _, _ = corpus
    response = c.post(f"/api/notebooks/{book['id']}/files", data={"paths": ["Quellen/quelle.txt", ".DS_Store"]},
                      files=[("files", ("x", b"Synthetische Quelle")), ("files", ("x", b"ignoriert"))])
    assert response.status_code == 200 and len(response.json()["ids"]) == 1
    text = c.post(f"/api/notebooks/{book['id']}/text", json={"title": "Definition", "text": "# Definition\n\nEin Testbegriff."})
    assert text.status_code == 200
    c.app.state.indexer.drain()
    linked = c.get(f"/api/notebooks/{book['id']}").json()["files"]
    assert len(linked) == 2 and all(f["status"] == "done" and f["included"] is True for f in linked)
    assert all(c.app.state.index.count(f["id"]) > 0 for f in linked)
    assert c.post(f"/api/notebooks/{book['id']}/text", json={"title": "Leer", "text": "   "}).status_code == 400


def test_failed_upload_rolls_back_file_and_notebook_link(corpus, monkeypatch, data_dir):
    c, book, _, _ = corpus
    def fail(*args):
        raise OSError("Test: Schreibfehler")
    monkeypatch.setattr(storage.os, "replace", fail)
    with pytest.raises(OSError):
        c.post(f"/api/notebooks/{book['id']}/files", files=[("files", ("kaputt.txt", b"Testtext"))])
    assert c.get(f"/api/notebooks/{book['id']}").json()["files"] == []
    assert len(c.get("/api/tree").json()["files"]) == 3
    assert not list(data_dir.rglob("*.part"))


def test_notebook_notes_are_independent_and_index_only_after_done(corpus):
    c, book, _, _ = corpus
    second = create(c, book["module_id"], "Hausarbeit")
    notes = [c.post(f"/api/notebooks/{b['id']}/notes", json={"title": "Meine Notiz", "text": "Geprüfte Erkenntnis"}).json() for b in (book, second)]
    assert notes[0]["id"] != notes[1]["id"]
    for b, note in zip((book, second), notes):
        linked = c.get(f"/api/notebooks/{b['id']}").json()["files"]
        assert len(linked) == 1 and linked[0]["role"] == "note"
        assert c.app.state.index.count(note["id"]) == 0
    c.put(f"/api/files/{notes[0]['id']}/text", json={"text": "Geprüfte Erkenntnis", "done": True})
    c.app.state.indexer.drain()
    assert c.app.state.index.count(notes[0]["id"]) > 0
    assert c.app.state.index.count(notes[1]["id"]) == 0


def test_notebook_chat_uses_current_included_sources_and_description(corpus):
    c, book, files, model = corpus
    c.post(f"/api/notebooks/{book['id']}/sources", json={"file_ids": [files["eins.txt"]]})
    created = c.post("/api/chats", json={"notebook_id": book["id"]}).json()
    first = ask(c, created["id"], "Was steht darin?")
    assert {s["file_id"] for s in first[0]["sources"]} == {files["eins.txt"]}
    prompt = model.calls[0][1]
    assert "Schwerpunkt Bindung und Entwicklung" in prompt[0]["content"] and chat.SYSTEM in prompt[0]["content"]
    assert "Darf nie" not in json.dumps(prompt, ensure_ascii=False)
    c.patch(f"/api/notebooks/{book['id']}/sources/{files['eins.txt']}", json={"included": False})
    empty = ask(c, created["id"], "Und jetzt?")
    assert empty[0]["sources"] == [] and len(model.calls) == 1
    assert "In diesem Notebook" in "".join(e.get("text", "") for e in empty)
    c.post(f"/api/notebooks/{book['id']}/sources", json={"file_ids": [files["zwei.txt"]]})
    second = ask(c, created["id"], "Noch einmal")
    assert {s["file_id"] for s in second[0]["sources"]} == {files["zwei.txt"]}
    assert c.get(f"/api/chats/{created['id']}").json()["notebook_id"] == book["id"]


def test_unindexed_notebook_note_does_not_start_search_until_done(corpus, monkeypatch):
    c, book, _, model = corpus
    note = c.post(f"/api/notebooks/{book['id']}/notes", json={"title": "Entwurf", "text": "Ein neuer Testbefund."}).json()
    created = c.post("/api/chats", json={"notebook_id": book["id"]}).json()
    calls, embed = [], c.app.state.embed
    def counted(texts):
        calls.append(texts)
        return embed(texts)
    monkeypatch.setattr(c.app.state, "embed", counted)
    assert ask(c, created["id"], "Was steht in der Notiz?")[0]["sources"] == []
    assert calls == [] and model.calls == []
    c.put(f"/api/files/{note['id']}/text", json={"text": "Ein neuer Testbefund.", "done": True})
    c.app.state.indexer.drain()
    result = ask(c, created["id"], "Und jetzt?")
    assert {s["file_id"] for s in result[0]["sources"]} == {note["id"]}
    assert len(calls) == 1 and len(model.calls) == 1


@pytest.mark.parametrize("change", ["move", "delete", "error"])
def test_unavailable_sources_never_expand_notebook_chat(corpus, monkeypatch, change):
    c, book, files, model = corpus
    c.post(f"/api/notebooks/{book['id']}/sources", json={"file_ids": [files["eins.txt"]]})
    created = c.post("/api/chats", json={"notebook_id": book["id"]}).json()
    if change == "move":
        c.patch(f"/api/files/{files['eins.txt']}", json={"folder_id": folder(c, "Anderes")})
        assert c.get(f"/api/notebooks/{book['id']}").json()["files"][0]["in_module"] is False
    elif change == "delete":
        c.delete(f"/api/files/{files['eins.txt']}")
    else:
        conn = connect(c.app.state.db_path)
        with conn:
            conn.execute("UPDATE files SET status = 'error' WHERE id = ?", (files["eins.txt"],))
        conn.close()
    monkeypatch.setattr(c.app.state, "embed", lambda _: pytest.fail("Leerer Notebook-Bereich darf nicht suchen."))
    result = ask(c, created["id"], "Was steht darin?")
    assert result[0]["sources"] == [] and model.calls == []


def test_empty_notebook_and_scope_changes_cannot_escape_to_module(corpus):
    c, book, files, model = corpus
    created = c.post("/api/chats", json={"notebook_id": book["id"]}).json()
    assert ask(c, created["id"], "Frage")[0]["sources"] == [] and model.calls == []
    for body in ({"folder_id": None}, {"file_ids": None}, {"folder_id": folder(c, "Anderes")}):
        assert c.patch(f"/api/chats/{created['id']}", json=body).status_code == 400
    assert c.post("/api/chats", json={"notebook_id": book["id"], "file_ids": [files["eins.txt"]]}).status_code == 400
    assert c.post("/api/chats", json={"notebook_id": book["id"], "folder_id": folder(c, "Anderes")}).status_code == 400
    c.patch(f"/api/notebooks/{book['id']}", json={"archived": True})
    assert c.post(f"/api/chats/{created['id']}/messages", json={"content": "Archiviert"}).status_code == 409


def test_deleting_notebook_removes_its_chats_and_keeps_all_files(corpus):
    c, book, files, _ = corpus
    second = create(c, book["module_id"], "Hausarbeit")
    for b in (book, second):
        c.post(f"/api/notebooks/{b['id']}/sources", json={"file_ids": [files["eins.txt"]]})
    note = c.post(f"/api/notebooks/{book['id']}/notes", json={"title": "Behalten"}).json()
    created = c.post("/api/chats", json={"notebook_id": book["id"]}).json()
    ask(c, created["id"], "Frage")
    assert c.delete(f"/api/notebooks/{book['id']}").status_code == 200
    assert c.get(f"/api/chats/{created['id']}").status_code == 404
    assert c.get(f"/api/files/{note['id']}/raw").status_code == 200
    assert c.get(f"/api/notebooks/{second['id']}").json()["files"][0]["id"] == files["eins.txt"]
    assert c.get(f"/api/notebooks/{book['id']}").status_code == 404
    assert create(c, book["module_id"], "Neu")["id"] != book["id"]
    c.delete(f"/api/folders/{book['module_id']}")
    assert c.get("/api/notebooks").json() == []


def test_migration_keeps_existing_selected_chats_and_files(tmp_path):
    conn = connect(tmp_path / "legacy.db")
    for n, sql in enumerate(MIGRATIONS[:-1], 1):
        conn.executescript(f"BEGIN; {sql}; PRAGMA user_version = {n}; COMMIT;")
    with conn:
        conn.execute("INSERT INTO folders (id, name) VALUES (1, 'Modul')")
        conn.execute("INSERT INTO files (id, folder_id, name, size, mtime) VALUES (1, 1, 'test.txt', 10, 0)")
        conn.execute("INSERT INTO chats (id, module_id, title, files_only) VALUES (1, 1, 'Alt', 1)")
        conn.execute("INSERT INTO chat_files (chat_id, file_id) VALUES (1, 1)")
        conn.execute("INSERT INTO messages (chat_id, role, content) VALUES (1, 'user', 'Alte Frage')")
    migrate(conn)
    assert conn.execute("SELECT title, files_only, notebook_id FROM chats").fetchone()[:] == ("Alt", 1, None)
    assert conn.execute("SELECT * FROM chat_files").fetchone()[:] == (1, 1)
    assert conn.execute("SELECT content FROM messages").fetchone()[0] == "Alte Frage"
    assert conn.execute("SELECT source_url FROM files").fetchone()[0] is None
    conn.close()
