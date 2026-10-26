"""Chat: Ablauf, Prompt, Quellen, Verlauf, Fehler. Das Sprachmodell ist eine Attrappe."""

import json

import pytest

from conftest import folder, upload
from studirag import chat, providers, search
from studirag.providers import ProviderError

pytestmark = pytest.mark.usefixtures("paragraphs_as_pages")


class FakeModel:
    """Ersetzt get_provider(): merkt sich jede Anfrage und streamt eine feste Antwort."""

    def __init__(self):
        self.calls: list[tuple[str, list[dict]]] = []
        self.reply = ["Objektpermanenz entsteht ", "mit etwa acht Monaten [1]."]
        self.first_replies: list[list[str]] = []  # Antworten für die ersten Aufrufe, danach self.reply
        self.fail_before: Exception | None = None
        self.fail_midway = False

    def __call__(self, settings):
        return self

    def chat_stream(self, model, messages):
        if self.fail_before:
            raise self.fail_before
        self.calls.append((model, messages))
        reply = self.first_replies.pop(0) if self.first_replies else self.reply

        def tokens():
            for i, text in enumerate(reply):
                if self.fail_midway and i == 1:
                    raise ProviderError("Ollama meldet einen Fehler: zu wenig Arbeitsspeicher")
                yield text

        return tokens()


@pytest.fixture
def llm(monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr(chat, "get_provider", fake)
    return fake


@pytest.fixture
def c(client, llm):
    upload(
        client,
        {
            "Entwicklungspsychologie/Skript/piaget.txt": "Einleitung\n\nObjektpermanenz entwickelt sich ab etwa acht Monaten",
            "Entwicklungspsychologie/Folien/bindung.pptx": "Titel\n\nFremde Situation mit acht Episoden",
            "Sozialpsychologie/Notizen/milgram.txt": "Milgram: 65 Prozent gingen bis 450 Volt",
        },
    )
    client.put("/api/settings", json={"chat_model": "qwen2.5:7b"})
    return client


def new_chat(c, folder_id=None):
    r = c.post("/api/chats", json={"folder_id": folder_id})
    assert r.status_code == 200, r.text
    return r.json()


def ask(c, chat_id, question):
    r = c.post(f"/api/chats/{chat_id}/messages", json={"content": question})
    assert r.status_code == 200, r.text
    return [json.loads(line) for line in r.text.splitlines()]


def test_answer_streams_sources_then_tokens_and_is_saved(c):
    chat_id = new_chat(c)["id"]
    events = ask(c, chat_id, "Ab wann gibt es Objektpermanenz?")

    assert [e["type"] for e in events] == ["sources", "token", "token", "done"]
    first = events[0]["sources"][0]
    assert (first["n"], first["label"], first["module"], first["folder"]) == (1, "piaget.txt, S. 2", "Entwicklungspsychologie", "Skript")
    assert "".join(e["text"] for e in events if e["type"] == "token") == "Objektpermanenz entsteht mit etwa acht Monaten [1]."

    saved = c.get(f"/api/chats/{chat_id}").json()
    assert saved["title"] == "Ab wann gibt es Objektpermanenz?"
    assert [(m["role"], m["content"]) for m in saved["messages"]] == [
        ("user", "Ab wann gibt es Objektpermanenz?"),
        ("assistant", "Objektpermanenz entsteht mit etwa acht Monaten [1]."),
    ]
    assert saved["messages"][1]["sources"][0]["label"] == "piaget.txt, S. 2"
    assert events[-1]["message_id"] == saved["messages"][1]["id"]


def test_prompt_has_rules_numbered_sources_and_question(c, llm):
    ask(c, new_chat(c)["id"], "Ab wann gibt es Objektpermanenz?")
    model, messages = llm.calls[0]
    assert model == "qwen2.5:7b"
    assert messages[0]["role"] == "system"
    for rule in ("auf Deutsch", "[2]", "Dazu habe ich in deinen Unterlagen nichts gefunden.", "Rate nicht", "Rückfragen"):
        assert rule in messages[0]["content"]
    assert "[1] piaget.txt, S. 2\n" in messages[-1]["content"]
    assert messages[-1]["content"].endswith("Frage: Ab wann gibt es Objektpermanenz?\n\nAntworte auf Deutsch.")


def test_fast_mode_uses_fewer_sources_and_short_answers(c, llm):
    upload(c, {f"Entwicklungspsychologie/Mehr/{n}.txt": f"Objektpermanenz Beispiel {n}" for n in range(6)})
    ask(c, new_chat(c)["id"], "Objektpermanenz?")
    c.put("/api/settings", json={"fast_mode": True})
    events = ask(c, new_chat(c)["id"], "Objektpermanenz?")
    assert len(events[0]["sources"]) == 3
    assert "[4]" not in llm.calls[1][1][-1]["content"]
    assert "höchstens 3 Sätzen" in llm.calls[1][1][0]["content"]
    assert "höchstens 3 Sätzen" not in llm.calls[0][1][0]["content"] and "[5]" in llm.calls[0][1][-1]["content"]


def test_follow_up_question_sees_the_previous_question_but_not_the_answer(c, llm):
    """Frühere Antworten im Prompt schrieb qwen2.5:7b bei neuen Fragen einfach ab (Pilot 25.10.2026)."""
    chat_id = new_chat(c)["id"]
    ask(c, chat_id, "Ab wann gibt es Objektpermanenz?")
    ask(c, chat_id, "Und wer hat das kritisiert?")
    _, messages = llm.calls[1]
    assert [m["role"] for m in messages] == ["system", "user"]
    assert "mit etwa acht Monaten" not in messages[-1]["content"]  # die vorige Antwort der Attrappe
    assert "Vorige Frage: Ab wann gibt es Objektpermanenz?\nFrage: Und wer hat das kritisiert?" in messages[-1]["content"]


def test_labels_name_the_unit_of_each_format():
    assert search.label("Skript.pdf", 4, "") == "Skript.pdf, S. 4"
    assert search.label("VL.pptx", 7, "") == "VL.pptx, Folie 7"
    assert search.label("Daten.xlsx", 2, "") == "Daten.xlsx, Blatt 2"
    assert search.label("Lernzettel.docx", None, "Effektstärken › Teststärke (Power)") == "Lernzettel.docx, Abschnitt „Teststärke (Power)“"
    assert search.label("notiz.txt", None, "") == "notiz.txt"


def test_scope_limits_sources_and_chat_belongs_to_module(c):
    skript = folder(c, "Skript")
    created = new_chat(c, skript)
    assert (created["module_id"], created["folder_id"]) == (folder(c, "Entwicklungspsychologie"), skript)
    sources = ask(c, created["id"], "Milgram Volt Episoden")[0]["sources"]
    assert {s["file"] for s in sources} == {"piaget.txt"}

    module_chat = new_chat(c, folder(c, "Sozialpsychologie"))
    assert module_chat["folder_id"] is None  # ganzes Modul
    assert {s["module"] for s in ask(c, module_chat["id"], "Piaget Objektpermanenz")[0]["sources"]} == {"Sozialpsychologie"}


def test_module_can_have_its_own_chat_model(c, llm):
    module = folder(c, "Sozialpsychologie")
    assert c.patch(f"/api/folders/{module}", json={"chat_model": "llama3.2:3b"}).status_code == 200
    ask(c, new_chat(c, module)["id"], "Milgram?")
    ask(c, new_chat(c)["id"], "Milgram?")  # modulübergreifend: Standardmodell
    assert [model for model, _ in llm.calls] == ["llama3.2:3b", "qwen2.5:7b"]
    assert c.patch(f"/api/folders/{folder(c, 'Notizen')}", json={"chat_model": "x"}).status_code == 400


def test_no_searchable_files_in_scope_answers_without_the_model(c, llm):
    empty = c.post("/api/folders", json={"name": "Leer", "parent_id": folder(c, "Sozialpsychologie")}).json()["id"]
    events = ask(c, new_chat(c, empty)["id"], "Was ist Konformität?")
    assert events[0]["sources"] == []
    assert events[1]["text"].startswith("Dazu habe ich in deinen Unterlagen nichts gefunden.")
    assert llm.calls == []


def test_without_chat_model_setting_explains_what_to_do(client, llm):
    client.put("/api/settings", json={"chat_model": ""})  # Standardmodell abgewählt
    chat_id = new_chat(client)["id"]
    r = client.post(f"/api/chats/{chat_id}/messages", json={"content": "Hallo?"})
    assert r.status_code == 400 and "Chat-Modell" in r.json()["detail"]


def test_model_unreachable_still_shows_sources_and_saves_nothing(c, llm):
    """Die Stellen kommen vor dem Modell (sie kann lesen, während es rechnet); scheitert es, bleibt der Chat leer."""
    llm.fail_before = ProviderError("Ollama ist nicht erreichbar. Bitte die Ollama-App starten.")
    chat_id = new_chat(c)["id"]
    events = ask(c, chat_id, "Objektpermanenz?")
    assert [e["type"] for e in events] == ["sources", "error"]
    assert events[0]["sources"] and "Ollama" in events[1]["detail"]
    saved = c.get(f"/api/chats/{chat_id}").json()
    assert (saved["messages"], saved["title"]) == ([], "Neuer Chat")


def test_answer_slipping_into_chinese_starts_over_once(c, llm):
    """qwen2.5 schrieb im Test mitten in der deutschen Antwort Chinesisch: verwerfen und einmal neu anfangen."""
    llm.first_replies = [["Power ist die Wahrscheinlichkeit, einen", "真的很好，但是"]]
    chat_id = new_chat(c)["id"]
    events = ask(c, chat_id, "Was ist Power?")
    assert [e["type"] for e in events] == ["sources", "token", "restart", "token", "token", "done"]
    assert len(llm.calls) == 2
    saved = c.get(f"/api/chats/{chat_id}").json()["messages"]
    assert [(m["role"], m["content"]) for m in saved] == [
        ("user", "Was ist Power?"),  # nur einmal, obwohl schon ein Wort der ersten Antwort kam
        ("assistant", "Objektpermanenz entsteht mit etwa acht Monaten [1]."),
    ]


def test_error_during_answer_keeps_the_partial_answer(c, llm):
    llm.fail_midway = True
    chat_id = new_chat(c)["id"]
    events = ask(c, chat_id, "Objektpermanenz?")
    assert [e["type"] for e in events] == ["sources", "token", "error"]
    assert "Arbeitsspeicher" in events[-1]["detail"]
    answer = c.get(f"/api/chats/{chat_id}").json()["messages"][1]["content"]
    assert answer.startswith("Objektpermanenz entsteht") and "(Antwort abgebrochen" in answer


def test_warmup_loads_the_model_of_the_area_in_the_background(c, monkeypatch):
    class Now:  # führt den Hintergrund-Thread sofort aus
        def __init__(self, target, args, daemon):
            self.run = lambda: target(*args)

        def start(self):
            self.run()

    loaded = []
    monkeypatch.setattr(chat, "Thread", Now)
    monkeypatch.setattr(chat, "warm_up", lambda settings, model: loaded.append(model))
    c.put("/api/settings", json={"cards_model": "qwen2.5:3b"})
    c.patch(f"/api/folders/{folder(c, 'Sozialpsychologie')}", json={"chat_model": "llama3.2:3b"})

    for body in ({}, {"folder_id": folder(c, "Notizen")}, {"learn": True}):
        assert c.post("/api/warmup", json=body).status_code == 200
    assert loaded == ["qwen2.5:7b", "llama3.2:3b", "qwen2.5:3b"]


def test_warm_up_asks_ollama_with_the_same_context_length(monkeypatch):
    """Andere Kontextlänge als die echte Anfrage = Ollama lädt das Modell noch einmal (gemessen)."""
    sent = []
    monkeypatch.setattr(providers.httpx, "post", lambda url, json, timeout: sent.append((url, json)))
    settings = {"ollama_url": "http://127.0.0.1:11434/", "embed_model": "bge-m3", "provider": "ollama", "num_ctx": 8192}
    providers.warm_up(settings, "qwen2.5:7b")
    assert sent == [
        ("http://127.0.0.1:11434/api/chat", {"model": "qwen2.5:7b", "messages": [], "keep_alive": "30m", "options": {"num_ctx": 8192}}),
        ("http://127.0.0.1:11434/api/embed", {"model": "bge-m3", "input": "x", "keep_alive": "30m"}),
    ]
    sent.clear()
    providers.warm_up({**settings, "provider": "openai"}, "gpt")  # externer Chat-Server: nur das lokale Suchmodell
    assert [url for url, _ in sent] == ["http://127.0.0.1:11434/api/embed"]


def test_chats_can_be_listed_renamed_rescoped_and_deleted(c):
    module = folder(c, "Entwicklungspsychologie")
    chat_id = new_chat(c, module)["id"]
    assert c.patch(f"/api/chats/{chat_id}", json={"title": "Piaget lernen"}).json()["title"] == "Piaget lernen"
    moved = c.patch(f"/api/chats/{chat_id}", json={"folder_id": None}).json()
    assert (moved["module_id"], moved["folder_id"], moved["title"]) == (None, None, "Piaget lernen")
    assert [ch["id"] for ch in c.get("/api/chats").json()] == [chat_id]
    assert c.delete(f"/api/chats/{chat_id}").status_code == 200
    assert c.get(f"/api/chats/{chat_id}").status_code == 404


def test_deleting_a_module_deletes_its_chats(c):
    module = folder(c, "Sozialpsychologie")
    chat_id = new_chat(c, module)["id"]
    ask(c, chat_id, "Milgram?")
    c.delete(f"/api/folders/{module}")
    assert c.get(f"/api/chats/{chat_id}").status_code == 404


@pytest.mark.usefixtures("telemetry_on")
def test_every_answer_is_counted_without_its_text(c, llm):
    """Nutzungsdaten: Wartezeit, Belege, Neustart, Fehler; Frage und Antwort bleiben draußen."""
    chat_id = new_chat(c)["id"]
    llm.first_replies = [["Das ist 中文"]]
    ask(c, chat_id, "Ab wann gibt es Objektpermanenz?")
    llm.fail_before = ProviderError("Ollama ist nicht erreichbar. Bitte die Ollama-App starten.")
    ask(c, chat_id, "Und Milgram?")

    events = c.get("/api/events").json()
    answers = [e["props"] for e in events if e["name"] == "chat_answer"]
    assert answers[1]["neustart"] and answers[1]["belege"] == 1 and answers[1]["quellen"] > 0
    assert answers[1]["erstes_wort_ms"] >= 0 and not answers[1]["abgebrochen"] and not answers[1]["fehler"]
    assert answers[0]["fehler"] and "erstes_wort_ms" not in answers[0]
    assert {"code": "modell_nicht_erreichbar", "ort": "chat"} in [e["props"] for e in events if e["name"] == "error"]
    assert "Objektpermanenz" not in json.dumps(events, ensure_ascii=False)
