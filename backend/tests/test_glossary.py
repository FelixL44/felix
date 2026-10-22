"""Glossar: Begriffe von Hand oder vom Modell gesammelt, pro Modul, ohne Dubletten."""

import pytest
from test_cards import FakeModel, file_id, wait_for

from conftest import folder, upload
from studirag import jobs

pytestmark = pytest.mark.usefixtures("paragraphs_as_pages")


@pytest.fixture
def c(client):
    upload(client, {"Entwicklungspsychologie/Skript/piaget.txt": "Einleitung\n\nObjektpermanenz ab acht Monaten\n\nKritik von Baillargeon"})
    return client


def test_own_terms_are_sorted_and_unique_per_module(c):
    module = folder(c, "Entwicklungspsychologie")
    assert c.post("/api/glossary", json={"term": "Schema", "definition": "Denkstruktur.", "module_id": module}).status_code == 200
    term = c.post("/api/glossary", json={"term": "Akkommodation", "definition": "Anpassen.", "file_id": file_id(c), "page": 2}).json()
    assert term["module_id"] == module and term["source"]["label"] == "piaget.txt, S. 2"
    assert [t["term"] for t in c.get("/api/glossary", params={"module_id": module}).json()] == ["Akkommodation", "Schema"]

    r = c.post("/api/glossary", json={"term": "schema", "definition": "doppelt", "module_id": module})
    assert r.status_code == 409 and "schon im Glossar" in r.json()["detail"]
    assert c.patch(f"/api/glossary/{term['id']}", json={"term": "Schema"}).status_code == 409

    assert c.patch(f"/api/glossary/{term['id']}", json={"definition": "Schemata an die Welt anpassen."}).json()["definition"] == "Schemata an die Welt anpassen."
    assert c.delete(f"/api/glossary/{term['id']}").status_code == 200
    c.delete(f"/api/folders/{module}")
    assert c.get("/api/glossary").json() == []  # mit dem Modul gelöscht


def test_collected_terms_skip_duplicates(c, monkeypatch):
    reply = {
        "begriffe": [
            {"begriff": "Objektpermanenz", "definition": "Wissen, dass Dinge weiter existieren.", "abschnitt": 2},
            {"begriff": "objektpermanenz", "definition": "doppelt, wird übersprungen", "abschnitt": 2},
            {"begriff": "", "definition": "leer", "abschnitt": 1},
        ]
    }
    model = FakeModel(reply)
    monkeypatch.setattr(jobs, "get_provider", model)
    c.put("/api/settings", json={"chat_model": "qwen2.5:3b", "cards_model": "qwen2.5:7b"})
    job = c.post("/api/glossary/generate", json={"file_id": file_id(c), "count": 3}).json()
    assert job["kind"] == "glossary" and wait_for(c, job["id"])["created"] == 1

    [term] = c.get("/api/glossary").json()
    assert (term["term"], term["page"]) == ("Objektpermanenz", 2)
    assert "Höchstens 3 Begriffe" in model.calls[0][0]["content"] and model.model == "qwen2.5:7b"
    assert [j["id"] for j in c.get("/api/jobs", params={"kind": "cards"}).json()] == []
