"""Suche: Bereichsfilter, Ergebnisfelder, Volltext für Namen und Fachbegriffe.

Die Embeddings sind hier Attrappen, deshalb prüfen die Tests den Volltextteil der Hybridsuche.
Wie gut die Suche mit echten Embeddings ist, misst scripts/eval_search.py.
"""

import pytest

from conftest import folder, upload
from studirag.providers import EmbedderUnavailable

pytestmark = pytest.mark.usefixtures("paragraphs_as_pages")


def search(c, query, folder_id=None, k=5):
    r = c.post("/api/search", json={"query": query, "folder_id": folder_id, "k": k})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def corpus(client):
    upload(
        client,
        {
            "Sozialpsychologie/Notizen/bystander.txt": "Einleitung zur Hilfeleistung\n\nDarley und Latané (1968) beschreiben Verantwortungsdiffusion",
            "Sozialpsychologie/Paper/Studie/milgram.txt": "Milgram untersuchte Gehorsam gegenüber Autoritäten",
            "Entwicklungspsychologie/Skript/piaget.txt": "Äquilibration verbindet Assimilation und Akkommodation",
        },
    )
    return client


def test_result_contains_file_module_folder_and_page(corpus):
    hit = search(corpus, "Verantwortungsdiffusion")[0]
    assert {k: hit[k] for k in ("file", "module", "folder", "page", "heading", "label")} == {
        "file": "bystander.txt",
        "module": "Sozialpsychologie",
        "folder": "Notizen",
        "page": 2,
        "heading": "Überschrift",
        "label": "bystander.txt, S. 2",
    }
    assert "Latané" in hit["text"] and hit["score"] > 0


def test_names_and_terms_are_found_without_accents_and_umlauts(corpus):
    assert search(corpus, "Latane")[0]["file"] == "bystander.txt"
    assert search(corpus, "aquilibration")[0]["file"] == "piaget.txt"
    assert search(corpus, "Was beschreibt Milgram?")[0]["file"] == "milgram.txt"


def test_question_of_only_filler_words_still_returns_results(corpus):
    hits = search(corpus, "Was ist das?")  # nichts für die Volltextsuche übrig → nur Vektorsuche
    assert 0 < len(hits) <= 5 and all("score" in h for h in hits)


def test_scope_limits_results_to_module_or_folder_with_subfolders(corpus):
    soz = folder(corpus, "Sozialpsychologie")
    assert {r["module"] for r in search(corpus, "Piaget Milgram Latané", soz, k=10)} == {"Sozialpsychologie"}
    paper = folder(corpus, "Paper")  # enthält nur den Unterordner Studie
    assert [r["file"] for r in search(corpus, "Milgram Latané", paper, k=10)] == ["milgram.txt"]
    # Vektorsuche liefert immer die nächsten Treffer, aber nie außerhalb des Bereichs
    assert {r["file"] for r in search(corpus, "Milgram", folder(corpus, "Skript"))} == {"piaget.txt"}


def test_empty_scope_and_unknown_folder(corpus):
    empty = corpus.post("/api/folders", json={"name": "Leer", "parent_id": folder(corpus, "Sozialpsychologie")}).json()["id"]
    assert search(corpus, "Milgram", empty) == []
    assert corpus.post("/api/search", json={"query": "x", "folder_id": 9999}).status_code == 404
    assert corpus.post("/api/search", json={"query": ""}).status_code == 422


def test_deleted_files_disappear_from_results(corpus):
    milgram = next(f["id"] for f in corpus.get("/api/tree").json()["files"] if f["name"] == "milgram.txt")
    corpus.delete(f"/api/files/{milgram}")
    assert all(r["file"] != "milgram.txt" for r in search(corpus, "Milgram Gehorsam", k=10))


def test_search_without_ollama_explains_the_problem(corpus, monkeypatch):
    def down(texts):
        raise EmbedderUnavailable("Ollama ist nicht erreichbar. Bitte die Ollama-App starten.")

    monkeypatch.setattr(corpus.app.state, "embed", down)
    r = corpus.post("/api/search", json={"query": "Milgram"})
    assert r.status_code == 503 and "Ollama" in r.json()["detail"]


def test_search_before_anything_is_indexed(client):
    assert search(client, "Milgram") == []
