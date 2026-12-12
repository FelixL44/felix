"""Internetsuche über Exa: httpx.MockTransport statt Netz (die Netzsperre aus conftest bleibt)."""

import json

import httpx
import pytest

from studirag import chat, exa
from studirag.storage import UserError
from test_chat import ask, c, llm, new_chat  # noqa: F401 (Fixtures)

pytestmark = pytest.mark.usefixtures("paragraphs_as_pages")

RESULTS = {"results": [
    {"title": "Bindung – Wikipedia", "url": "https://de.wikipedia.org/wiki/Bindung", "highlights": ["Bindung ist ", "eine enge Beziehung."]},
    {"title": "Böse", "url": "javascript:alert(1)", "highlights": ["x"]},  # keine Webadresse: fliegt raus
    {"title": "", "url": "https://www.example.org/leer", "highlights": []},  # ohne Ausschnitt: fliegt raus
    {"title": None, "url": "https://www.example.org/a", "highlights": ["Fremde Situation"]},
]}


def fake(status=200, body=RESULTS):
    seen = []

    def handle(request):
        seen.append(request)
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handle)), seen


def test_only_the_query_goes_to_exa_and_results_become_sources():
    http, seen = fake()
    found = exa.search("exa_k", "Was ist Bindung?", 5, http=http)

    assert [str(r.url) for r in seen] == [exa.URL] and seen[0].headers["x-api-key"] == "exa_k"
    assert json.loads(seen[0].content) == {"query": "Was ist Bindung?", "type": "auto", "numResults": 5,
                                           "contents": {"highlights": {"maxCharacters": exa.CHARS}}}
    assert found == [
        {"url": "https://de.wikipedia.org/wiki/Bindung", "label": "Bindung – Wikipedia (de.wikipedia.org)", "text": "Bindung ist \neine enge Beziehung."},
        {"url": "https://www.example.org/a", "label": "www.example.org (example.org)", "text": "Fremde Situation"},
    ]


@pytest.mark.parametrize(("status", "message"), [(401, "Schlüssel"), (402, "Guthaben"), (429, "Zu viele"), (500, "Fehler 500")])
def test_exa_errors_become_understandable_messages(status, message):
    http, _ = fake(status, {"error": "/Users/geheim"})
    with pytest.raises(UserError, match=message) as err:
        exa.search("k", "Frage", 5, http=http)
    assert "geheim" not in str(err.value)


def test_no_network_and_missing_key_are_clear_errors():
    def offline(request):
        raise httpx.ConnectError("kein Netz")

    with pytest.raises(UserError, match="nicht erreichbar"):
        exa.search("k", "Frage", 5, http=httpx.Client(transport=httpx.MockTransport(offline)))
    with pytest.raises(UserError, match="Schlüssel"):
        exa.search("", "Frage", 5)


def test_key_is_never_returned_and_removing_it_switches_search_off(c):  # noqa: F811
    s = c.put("/api/settings", json={"exa_api_key": "exa_geheim", "web_search": True}).json()
    assert s["exa_api_key_set"] is True and s["web_search"] is True and "exa_geheim" not in json.dumps(s)
    s = c.put("/api/settings", json={"exa_api_key": ""}).json()
    assert s["exa_api_key_set"] is False and s["web_search"] is False


def test_chat_with_web_search_answers_from_exa_not_from_her_files(c, llm, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(exa, "search", lambda key, query, count: asked.append((key, query, count)) or exa_found())
    monkeypatch.setattr(chat, "search", lambda *a, **k: pytest.fail("Mit Internetsuche wird nicht lokal gesucht."))
    c.put("/api/settings", json={"exa_api_key": "exa_k", "web_search": True})

    chat_id = new_chat(c)["id"]
    events = ask(c, chat_id, "Was ist Bindung?")

    assert asked == [("exa_k", "Was ist Bindung?", chat.SOURCES)]
    assert events[0]["sources"] == [{"n": 1, **exa_found()[0]}]
    system, user = llm.calls[0][1][0]["content"], llm.calls[0][1][-1]["content"]
    assert "aus einer Internetsuche" in system and chat.WEB_NOTHING_FOUND in system and chat.NOTHING_FOUND not in system
    assert "[1] Bindung (de.wikipedia.org)\nBindung ist eine enge Beziehung." in user
    assert c.get(f"/api/chats/{chat_id}").json()["messages"][1]["sources"][0]["url"] == "https://de.wikipedia.org/wiki/Bindung"


def test_web_search_without_results_answers_without_the_model(c, llm, monkeypatch):  # noqa: F811
    monkeypatch.setattr(exa, "search", lambda key, query, count: [])
    c.put("/api/settings", json={"exa_api_key": "exa_k", "web_search": True})
    events = ask(c, new_chat(c)["id"], "xyz")
    assert "".join(e.get("text", "") for e in events).startswith(chat.WEB_NOTHING_FOUND) and llm.calls == []


def exa_found():
    return [{"url": "https://de.wikipedia.org/wiki/Bindung", "label": "Bindung (de.wikipedia.org)", "text": "Bindung ist eine enge Beziehung."}]
