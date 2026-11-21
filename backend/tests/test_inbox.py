"""Eingang: lose Dateien landen dort, Félix schlägt nach dem Einlesen Modul und Ordner vor."""

import pytest
from conftest import InlineExecutor, folder, upload
from fastapi.testclient import TestClient

from studirag.main import create_app

pytestmark = pytest.mark.usefixtures("paragraphs_as_pages")
TOPICS = ["anova", "varianz", "mittelwert", "konformität", "gruppe", "asch"]


def topic_embed(texts):
    """Ein Wort, eine Achse: Statistik und Sozialpsychologie liegen weit auseinander."""
    return [[t.lower().count(w) + 0.01 for w in TOPICS] for t in texts]


@pytest.fixture
def client(data_dir):
    app = create_app(data_dir, embed=topic_embed, executor=InlineExecutor(), start_worker=False)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Felix-Token": app.state.session_token, "X-Studirag": "1"}) as c:
        yield c


def test_loose_file_gets_module_by_content_and_folder_by_kind(client):
    upload(client, {
        "Statistik II/Vorlesungsfolien/VL05.txt": "ANOVA vergleicht Mittelwerte.\n\nVarianz zwischen und innerhalb.",
        "Statistik II/Notizen/Mitschrift.md": "Mittelwert und Varianz",
        "Sozialpsychologie/Paper/Asch_1951.txt": "Konformität in der Gruppe: Asch.\n\nGruppe und Konformität.",
    })  # fmt: skip
    assert client.get("/api/tree").json()["inbox"] is None  # erst beim ersten losen Upload angelegt
    inbox = client.post("/api/inbox").json()["id"]
    assert client.post("/api/inbox").json()["id"] == inbox
    names = ["VL06 ANOVA.pdf", "Mitschrift 25.10.2026.md"]
    texts = [b"Zweifaktorielle ANOVA\n\nVarianz", b"Asch und die Gruppe"]
    client.post("/api/files", data={"folder_id": inbox, "paths": names}, files=[("files", ("x", t)) for t in texts])
    client.app.state.indexer.drain()

    tree = client.get("/api/tree").json()
    ids = {f["name"]: f["id"] for f in tree["files"]}
    got = client.get("/api/inbox/suggestions").json()
    social = next(f["id"] for f in tree["folders"] if f["name"] == "Sozialpsychologie")
    # zweite Wahl: kein Folienordner und keine PDFs im Modul → ins Modul selbst
    assert got[str(ids["VL06 ANOVA.pdf"])] == [folder(client, "Vorlesungsfolien"), social]
    # Datum im Namen ist kein Paper; ohne Notizen-Ordner im Modul bleibt sie im Modul selbst
    assert got[str(ids["Mitschrift 25.10.2026.md"])][0] == social

    r = client.patch(f"/api/files/{ids['VL06 ANOVA.pdf']}", json={"folder_id": folder(client, "Vorlesungsfolien")})
    assert r.status_code == 200 and str(ids["VL06 ANOVA.pdf"]) not in client.get("/api/inbox/suggestions").json()


def test_inbox_is_not_a_module_name(client):
    r = client.post("/api/folders", json={"name": "eingang"})
    assert r.status_code == 409 and "reserviert" in r.json()["detail"]
    inbox = client.post("/api/inbox").json()["id"]
    upload_into = client.post("/api/files", data={"folder_id": inbox}, files=[("files", ("a.txt", b"ANOVA"))])
    assert upload_into.status_code == 200
    client.app.state.indexer.drain()
    assert client.get("/api/inbox/suggestions").json() == {}  # noch kein Modul zum Vergleichen
