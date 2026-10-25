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
