"""Mitschreiben: neue Mitschrift im Ordner „Notizen“, automatisch speichern, erst beim Schließen einlesen."""

import pytest

pytestmark = pytest.mark.usefixtures("paragraphs_as_pages")


def status(c, name):
    return next(f["status"] for f in c.get("/api/tree").json()["files"] if f["name"] == name)


def test_note_is_saved_while_typing_and_only_read_in_when_done(client, data_dir):
    module = client.post("/api/folders", json={"name": "Statistik"}).json()["id"]
    r = client.post("/api/notes", json={"folder_id": module, "title": "VL05 Mitschrift"})
    assert r.status_code == 200, r.text
    note = r.json()
    path = data_dir / "Module/Statistik/Notizen/VL05 Mitschrift.md"
    assert note["name"] == "VL05 Mitschrift.md" and path.read_text() == "# VL05 Mitschrift\n\n"
    # noch nicht einlesen: nur die Überschrift wäre „Kein Text gefunden“ (Fehler direkt nach dem Anlegen)
    assert status(client, "VL05 Mitschrift.md") == "done" and client.app.state.indexer.drain() == 0

    typing = client.put(f"/api/files/{note['id']}/text", json={"text": "# VL05\n\n- **ANOVA** vergleicht Mittelwerte"})
    assert typing.status_code == 200 and path.read_text().startswith("# VL05\n\n- **ANOVA**")
    assert status(client, "VL05 Mitschrift.md") == "done"  # beim Tippen nicht neu einlesen (Rechenzeit in der Vorlesung)

    client.put(f"/api/files/{note['id']}/text", json={"text": "# VL05\n\nFertig", "done": True})
    assert status(client, "VL05 Mitschrift.md") == "pending"
    client.app.state.indexer.drain()
    assert status(client, "VL05 Mitschrift.md") == "done"
    assert not list(data_dir.rglob("*.part"))


def test_note_closed_without_done_is_read_in_at_the_next_start(client):
    """App beendet, ohne die Mitschrift zu schließen: der Abgleich findet das geänderte Datum."""
    module = client.post("/api/folders", json={"name": "Statistik"}).json()["id"]
    note = client.post("/api/notes", json={"folder_id": module, "title": "Notiz"}).json()
    client.app.state.indexer.drain()
    client.put(f"/api/files/{note['id']}/text", json={"text": "Neuer Inhalt, nie geschlossen"})
    client.post("/api/rescan")
    assert status(client, "Notiz.md") == "pending"


def test_only_text_files_can_be_edited(client):
    module = client.post("/api/folders", json={"name": "Statistik"}).json()["id"]
    r = client.post("/api/files", data={"folder_id": module, "paths": ["Folien.pdf"]}, files=[("files", ("x", b"%PDF"))])
    r = client.put(f"/api/files/{r.json()['ids'][0]}/text", json={"text": "überschrieben"})
    assert r.status_code == 400 and "Notizen" in r.json()["detail"]
    assert client.post("/api/notes", json={"folder_id": module, "title": "a/b"}).status_code == 400


def test_ai_note_never_finished_is_read_in_at_the_next_start_but_empty_notes_are_not(client):
    """KI-Notiz gespeichert, Félix beendet, ohne „Fertig“: sonst stünde sie für immer als eingelesen da, ohne Suchtreffer."""
    module = client.post("/api/folders", json={"name": "Statistik"}).json()["id"]
    ai = client.post("/api/notes", json={"folder_id": module, "title": "Chatnotiz", "text": "# Chatnotiz\n\nPower ist 1 − β.\n"}).json()
    client.post("/api/notes", json={"folder_id": module, "title": "Leer"})
    assert client.app.state.indexer.drain() == 0
    client.post("/api/rescan")  # derselbe Abgleich wie beim Start
    assert status(client, "Chatnotiz.md") == "pending" and status(client, "Leer.md") == "done"
    client.app.state.indexer.drain()
    assert status(client, "Chatnotiz.md") == "done" and client.app.state.index.count(ai["id"]) > 0
    client.post("/api/rescan")
    assert status(client, "Chatnotiz.md") == "done"  # eingelesen: nicht noch einmal


@pytest.mark.parametrize("in_subfolder", [False, True])
def test_note_with_initial_text_is_saved_in_destination_and_indexed_only_after_review(client, data_dir, in_subfolder):
    module = client.post("/api/folders", json={"name": "Statistik"}).json()["id"]
    destination = module
    directory = data_dir / "Module/Statistik/Notizen"
    if in_subfolder:
        destination = client.post("/api/folders", json={"name": "Lernzettel", "parent_id": module}).json()["id"]
        directory = data_dir / "Module/Statistik/Lernzettel"
    text = "# Power\n\n**KI-generiert von Félix. Bitte anhand der Quellen prüfen.**\n\n## Frage\n\nWas ist Power?\n\n## Antwort\n\nTeststärke [2].\n\n## Quellen\n\n- [2] Skript.pdf, S. 12 — Statistik / Paper\n"
    response = client.post("/api/notes", json={"folder_id": destination, "title": "Power", "text": text})
    assert response.status_code == 200, response.text
    note = response.json()
    assert note["name"] == "Power.md"
    assert (directory / "Power.md").read_text() == text
    assert client.get(f"/api/files/{note['id']}/raw").text == text
    assert client.app.state.indexer.drain() == 0
    assert client.app.state.index.count(note["id"]) == 0

    reviewed = text.replace("Teststärke [2].", "Geprüft: Power = 1 − β [2].")
    assert client.put(f"/api/files/{note['id']}/text", json={"text": reviewed, "done": True}).status_code == 200
    assert status(client, "Power.md") == "pending"
    assert client.app.state.indexer.drain() == 1
    assert any("Geprüft:" in c["text"] for c in client.app.state.index.file_chunks(note["id"]))


def test_creating_note_does_not_overwrite_an_existing_note(client, data_dir):
    module = client.post("/api/folders", json={"name": "Statistik"}).json()["id"]
    first = client.post("/api/notes", json={"folder_id": module, "title": "Power", "text": "Meine eigene Notiz"}).json()
    second = client.post("/api/notes", json={"folder_id": module, "title": "Power", "text": "KI-generierte Antwort"}).json()
    assert first["id"] != second["id"] and second["name"] == "Power (2).md"
    directory = data_dir / "Module/Statistik/Notizen"
    assert (directory / "Power.md").read_text() == "Meine eigene Notiz"
    assert (directory / "Power (2).md").read_text() == "KI-generierte Antwort"


def test_failed_note_creation_leaves_no_empty_note_or_overwritten_file(client, data_dir, monkeypatch):
    from studirag import storage

    module = client.post("/api/folders", json={"name": "Statistik"}).json()["id"]
    client.post("/api/notes", json={"folder_id": module, "title": "Power", "text": "Meine eigene Notiz"})
    before = client.get("/api/tree").json()

    def full_disk(*args):
        raise OSError("Test: Datenträger voll")

    monkeypatch.setattr(storage.os, "replace", full_disk)
    with pytest.raises(OSError, match="Datenträger voll"):
        client.post("/api/notes", json={"folder_id": module, "title": "Power", "text": "KI-generierte Antwort"})
    assert client.get("/api/tree").json() == before
    assert (data_dir / "Module/Statistik/Notizen/Power.md").read_text() == "Meine eigene Notiz"
    assert not list(data_dir.rglob("*.part"))
    assert not list(data_dir.rglob("Power (2).md"))


def test_initial_note_text_is_validated_before_creating_any_file(client):
    module = client.post("/api/folders", json={"name": "Statistik"}).json()["id"]
    assert client.post("/api/notes", json={"folder_id": module, "title": "a/b", "text": "Antwort"}).status_code == 400
    assert client.post("/api/notes", json={"folder_id": 99999, "title": "Notiz", "text": "Antwort"}).status_code == 404
    assert client.post("/api/notes", json={"folder_id": module, "title": "Zu lang", "text": "x" * 2_000_001}).status_code == 422
    assert client.get("/api/tree").json()["files"] == []
