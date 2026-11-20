"""Fachpaket (fach.py): Fach pro Modul, Gesetze ins Modul, Beispielfragen stimmen in der Suche für Paragraphen."""

import json
from pathlib import Path

import numpy as np
import pytest

from conftest import fake_embed, folder
from studirag import fach, indexing
from studirag.db import connect
from studirag.search import paragraph_of, search
from studirag.storage import Store

LAWS = """# Kaufrecht (BGB § 433 bis 437)

## § 433 Vertragstypische Pflichten beim Kaufvertrag

Durch den Kaufvertrag wird der Verkäufer einer Sache verpflichtet, dem Käufer die Sache zu übergeben.

## § 434 Sachmangel

Die Sache ist frei von Sachmängeln, wenn sie bei Gefahrübergang den Anforderungen entspricht.

## § 437 Rechte des Käufers bei Mängeln

Ist die Sache mangelhaft, kann der Käufer Nacherfüllung verlangen, zurücktreten oder mindern.
"""
QUESTION = "Mein neuer Kaffeevollautomat tropft seit dem ersten Tag, was kann ich tun?"


@pytest.fixture
def package(tmp_path, monkeypatch):
    """Kleines Jura-Paket im Raum der Fake-Embeddings: die Beispielfrage zeigt auf § 437."""
    root = tmp_path / "fach"
    (root / "jura" / "gesetze").mkdir(parents=True)
    (root / "jura" / "gesetze" / "Kaufrecht.md").write_text(LAWS)
    (root / "jura" / "paket.json").write_text(json.dumps({"fach": "jura", "embed_model": "bge-m3"}))
    questions = [QUESTION, "Wer muss beim Kauf die Ware übergeben?"]
    np.savez(root / "jura" / "fragen.npz", vectors=np.asarray(fake_embed(questions), dtype=np.float16),
             paragraphs=json.dumps([["§ 437", "§ 9999 DROP TABLE"], ["§ 433"]]))
    monkeypatch.setattr(fach, "PAKETE", root)
    fach.paket.cache_clear()
    yield root
    fach.paket.cache_clear()


@pytest.fixture
def headings_as_chunks(monkeypatch):
    """Ersetzt Docling: jede „## …“-Überschrift wird ein Abschnitt mit Überschriftenpfad wie bei Markdown."""

    def fake(path, sha, cache_dir):
        title, *sections = Path(path).read_text().split("\n## ")
        return [{"page": None, "heading": f"{title.lstrip('# ').strip()} › {s.splitlines()[0]}", "text": s} for s in sections]

    monkeypatch.setattr(indexing, "process_document", fake)


def test_fach_per_module_copies_the_laws_once(client, package):
    client.post("/api/folders", json={"name": "Zivilrecht"})
    module = folder(client, "Zivilrecht")
    assert client.get("/api/settings").json()["faecher"] == {"jura": "Jura"}

    assert client.patch(f"/api/folders/{module}", json={"fach": "jura"}).status_code == 200
    client.patch(f"/api/folders/{module}", json={"fach": "jura"})  # zweimal: Gesetze nicht doppelt
    tree = client.get("/api/tree").json()
    assert next(f for f in tree["folders"] if f["id"] == module)["fach"] == "jura"
    laws = [f for f in tree["files"] if f["folder_id"] == folder(client, "Gesetze")]
    assert [f["name"] for f in laws] == ["Kaufrecht.md"]
    assert (client.app.state.modules_dir / "Zivilrecht" / "Gesetze" / "Kaufrecht.md").read_text() == LAWS

    assert client.patch(f"/api/folders/{module}", json={"fach": "bwl"}).status_code == 400  # kein Paket
    assert client.patch(f"/api/folders/{folder(client, 'Gesetze')}", json={"fach": "jura"}).status_code == 400  # kein Modul
    client.patch(f"/api/folders/{module}", json={"fach": None})
    assert next(f for f in client.get("/api/tree").json()["folders"] if f["id"] == module)["fach"] is None


def test_example_questions_vote_for_their_paragraph(client, package, headings_as_chunks):
    client.post("/api/folders", json={"name": "Zivilrecht"})
    module = folder(client, "Zivilrecht")
    client.patch(f"/api/folders/{module}", json={"fach": "jura"})
    client.app.state.indexer.drain()
    state = client.app.state
    store = Store(connect(state.db_path), state.modules_dir)
    plain = search(store, state.index, state.embed, QUESTION, module, 1)
    voted = search(store, state.index, state.embed, QUESTION, module, 1, fach="jura", embed_model="bge-m3")
    assert paragraph_of(voted[0]["heading"]) == "§ 437" and voted[0]["label"].endswith("„§ 437 Rechte des Käufers bei Mängeln“")
    # Ohne Fach oder mit fremdem Embedding-Modell: normale Suche, das Paket wird ignoriert
    assert search(store, state.index, state.embed, QUESTION, module, 1, fach="jura", embed_model="nomic-embed-text") == plain
    assert fach.votes("jura", fake_embed([QUESTION])[0], "bge-m3")[0] == "§ 437"
    assert "§ 9999 DROP TABLE" not in fach.paket("jura")["paragraphs"][0]  # nur „§ 123a“-Form gelangt ins SQL


def test_fach_model_is_used_only_when_installed(monkeypatch):
    settings = {"provider": "ollama", "ollama_url": "http://127.0.0.1:11434"}
    monkeypatch.setattr(fach.Ollama, "list_models", lambda self: ["qwen2.5:7b", "felix-jura:7b"])
    assert fach.model("jura", settings) == "felix-jura:7b"
    monkeypatch.setattr(fach.Ollama, "list_models", lambda self: ["qwen2.5:7b"])
    assert fach.model("jura", settings) is None and fach.model(None, settings) is None
    assert fach.model("jura", {**settings, "provider": "openai"}) is None


def test_system_prompt_names_the_subject_of_the_module():
    """Fachmodelle werden mit genau diesem Prompt trainiert; ohne Fach bleibt er neutral."""
    from studirag.chat import NOTHING_FOUND, build_messages

    jura = build_messages("Frage?", [{"n": 1, "label": "Kaufrecht.md", "text": "§ 433"}], [], fach_name="Jura")[0]["content"]
    plain = build_messages("Frage?", [{"n": 1, "label": "x", "text": "y"}], [])[0]["content"]
    assert jura.startswith("Du bist ein Lernassistent für eine Jura-Studentin.") and NOTHING_FOUND in jura
    assert plain.startswith("Du bist ein Lernassistent für eine Studentin.") and "Psychologie" not in plain


def test_learning_prompts_name_the_subject(client, package):
    from studirag import cards, glossary, quiz, summaries

    client.post("/api/folders", json={"name": "Zivilrecht"})
    client.post("/api/folders", json={"name": "Statistik"})
    module = folder(client, "Zivilrecht")
    client.patch(f"/api/folders/{module}", json={"fach": "jura"})
    store = Store(connect(client.app.state.db_path), client.app.state.modules_dir)
    assert fach.studentin(store, module) == "Jura-Studentin"
    assert fach.studentin(store, folder(client, "Gesetze")) == "Jura-Studentin"  # Unterordner: Fach des Moduls
    assert fach.studentin(store, folder(client, "Statistik")) == fach.studentin(store, None) == "Studentin"
    for prompt in (cards.PROMPT, glossary.PROMPT, quiz.QUESTION_PROMPT, quiz.CHOICE_PROMPT, summaries.PROMPT):
        text = prompt.format(n=3, studentin="Jura-Studentin")  # kein vergessener Platzhalter
        assert "Jura-Studentin" in text and "Psychologie-Studentin" not in text
