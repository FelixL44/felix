"""„Frag mich ab“: Frage aus einem Abschnitt im gewählten Bereich, Bewertung der Antwort."""

import pytest

from conftest import folder, upload
from studirag import quiz

pytestmark = pytest.mark.usefixtures("paragraphs_as_pages")
LONG = "Objektpermanenz entwickelt sich nach Piaget im sensomotorischen Stadium. " * 5


class Replies:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, settings):
        return self

    def complete_json(self, model, messages, schema):
        self.calls.append((model, messages))
        return self.replies.pop(0)


@pytest.fixture
def c(client):
    upload(client, {"Entwicklungspsychologie/Skript/piaget.txt": f"Kurz\n\n{LONG}", "Statistik/Skript/t-test.txt": "Kurz"})
    client.put("/api/settings", json={"chat_model": "qwen2.5:3b", "cards_model": "qwen2.5:7b"})
    return client


def test_question_comes_from_a_long_section_in_the_chosen_module(c, monkeypatch):
    model = Replies({"frage": "", "antwort": ""}, {"frage": "Wann entsteht Objektpermanenz?", "antwort": "Im sensomotorischen Stadium."})
    monkeypatch.setattr(quiz, "get_provider", model)
    r = c.post("/api/quiz/question", json={"folder_id": folder(c, "Entwicklungspsychologie")})
    assert r.status_code == 200, r.text
    assert r.json()["question"] == "Wann entsteht Objektpermanenz?"
    assert r.json()["source"]["label"] == "piaget.txt, S. 2"  # nicht der kurze Abschnitt auf S. 1
    assert len(model.calls) == 2  # erster Abschnitt ohne Lernstoff: neuer Versuch
    assert model.calls[0][0] == "qwen2.5:7b"


def test_question_needs_indexed_files(c):
    r = c.post("/api/quiz/question", json={"folder_id": c.post("/api/folders", json={"name": "Leer"}).json()["id"]})
    assert r.status_code == 400 and "keine eingelesenen Dateien" in r.json()["detail"]


def test_grading_returns_a_known_verdict(c, monkeypatch):
    monkeypatch.setattr(quiz, "get_provider", Replies({"bewertung": "richtig", "rueckmeldung": "Genau."}, {"bewertung": "??", "rueckmeldung": ""}))
    body = {"question": "Wann?", "expected": "Im sensomotorischen Stadium.", "answer": "Sensomotorisch"}
    assert c.post("/api/quiz/grade", json=body).json() == {"verdict": "richtig", "feedback": "Genau."}
    assert c.post("/api/quiz/grade", json=body).json()["verdict"] == "teilweise"
    assert c.post("/api/quiz/grade", json={**body, "answer": ""}).status_code == 422
