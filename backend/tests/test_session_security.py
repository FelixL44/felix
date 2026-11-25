from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from studirag import ollama_peer


def test_browser_session_protects_api_and_raw_files(client):
    with TestClient(client.app, base_url="http://127.0.0.1") as browser:
        for path in ("/api/status", "/api/files/1/raw"):
            assert browser.get(path).status_code == 401
        assert browser.post("/api/session", headers={"X-Studirag": "1"}).status_code == 401
        headers = {"X-Felix-Token": client.app.state.session_token, "X-Studirag": "1"}
        response = browser.post("/api/session", headers=headers)
        assert response.status_code == 200
        prefix = "/api/" + response.json()["scope"]
        assert browser.get(prefix + "/status").status_code == 200
        assert browser.get("/api/status").status_code == 401
        browser.cookies.clear()
        assert browser.get(prefix + "/status").status_code == 401


def test_launch_code_works_once_and_expires(client, monkeypatch):
    from studirag import main

    with TestClient(client.app, base_url="http://127.0.0.1") as browser:
        code = client.app.state.issue_launch()
        launch = {"X-Felix-Launch": code, "X-Studirag": "1"}
        response = browser.post("/api/session", headers=launch)
        assert response.status_code == 200
        assert browser.get("/api/" + response.json()["scope"] + "/status").status_code == 200
        assert browser.post("/api/session", headers=launch).status_code == 401  # schon eingelöst
        assert browser.post("/api/launch", headers={"X-Studirag": "1"}).status_code == 401  # nur mit Sitzungs-Token
        second = client.post("/api/launch").json()["code"]  # client trägt das Sitzungs-Token (conftest)
        assert second != code
        monkeypatch.setattr(main.time, "monotonic", lambda: float("inf"))  # abgelaufen
        assert browser.post("/api/session", headers={"X-Felix-Launch": second, "X-Studirag": "1"}).status_code == 401


def test_document_body_requires_verified_socket(monkeypatch):
    class Stream:
        def get_extra_info(self, name):
            return ("127.0.0.1", 50000 if name == "client_addr" else 11434)

    def opts():
        return ollama_peer.request_options({"input": ["Nur Testdaten"]})

    with pytest.raises(httpx.ConnectError):
        list(opts()["content"])
    for accepted in [False, True]:
        def owns(local, remote):
            assert local == ("127.0.0.1", 50000) and remote == ("127.0.0.1", 11434)
            return accepted
        monkeypatch.setattr(ollama_peer, "owns_connection", owns)
        req = opts()
        trace = req["extensions"]["trace"]
        if accepted:
            trace("connection.connect_tcp.complete", {"return_value": Stream()})
            assert b"Nur Testdaten" in b"".join(req["content"])
        else:
            with pytest.raises(httpx.ConnectError):
                trace("connection.connect_tcp.complete", {"return_value": Stream()})
            with pytest.raises(httpx.ConnectError):
                list(req["content"])


def test_session_file_is_removed_on_shutdown(data_dir):
    from conftest import InlineExecutor, fake_embed
    from studirag import main, session

    app = main.create_app(data_dir, embed=fake_embed, executor=InlineExecutor(), start_worker=False)
    path = session.session_file(data_dir, main.PORT)
    with TestClient(app, base_url="http://127.0.0.1"):
        assert path.read_text() == app.state.session_token
    assert not path.exists()  # ein alter Token kann beim nächsten Start nichts mehr beweisen


def test_token_only_goes_to_a_listener_that_proves_it(tmp_path, monkeypatch):
    from studirag import session

    path = session.session_file(tmp_path, 8765)
    path.parent.mkdir()
    path.write_text("t" * 64)
    asked = []

    def fake_get(url, **kwargs):
        asked.append(url)
        challenge = url.rsplit("/", 1)[1]
        return Mock(json=lambda: answer(challenge))

    monkeypatch.setattr(session.httpx, "get", fake_get)
    answer = lambda challenge: "falsch"  # Hochstapler kennt den Token nicht
    assert session.running_token("http://127.0.0.1:8765", tmp_path, 8765) is None
    answer = lambda challenge: session.proof("t" * 64, challenge)  # echte Instanz
    assert session.running_token("http://127.0.0.1:8765", tmp_path, 8765) == "t" * 64
    assert all("t" * 64 not in url for url in asked)  # der Token selbst geht nie mit der Prüfung raus


def test_cloud_models_are_hidden_and_refused(monkeypatch):
    from studirag import providers
    from studirag.settings import DEFAULTS

    tags = {"models": [{"name": "qwen2.5:7b", "details": {"family": "qwen2"}},
                       {"name": "gpt-oss:120b-cloud", "details": {"family": "gptoss"}},
                       {"name": "andere:latest", "remote_host": "https://ollama.com:443", "details": {"family": "x"}}]}
    monkeypatch.setattr(providers.httpx, "get", lambda *a, **k: Mock(status_code=200, json=lambda: tags))
    ollama = providers.Ollama(DEFAULTS)
    assert ollama.list_models() == ["qwen2.5:7b"]

    sent = []
    monkeypatch.setattr(providers, "_ollama_post", lambda *a, **k: sent.append(a))
    for name, show in [("gpt-oss:120b-cloud", {}), ("tarnname", {"remote_model": "gpt-oss:120b", "remote_host": "https://ollama.com:443"})]:
        monkeypatch.setattr(providers.httpx, "post", lambda *a, show=show, **k: Mock(status_code=200, json=lambda: show))
        with pytest.raises(providers.ProviderError, match="Ollama-Cloud"):
            ollama.complete_json(name, [{"role": "user", "content": "Nur Testdaten"}], {})
    assert sent == []  # kein Inhalt verlässt Félix
    with pytest.raises(providers.EmbedderUnavailable, match="Ollama-Cloud"):
        providers.ollama_embed(["Nur Testdaten"], "http://127.0.0.1:11434", "embed:cloud")


def test_openai_provider_cannot_reach_ollama_cloud_models(monkeypatch):
    from studirag import providers
    from studirag.settings import DEFAULTS

    with pytest.raises(providers.ProviderError, match="Ollama auf diesem Rechner"):  # Ollamas /v1 nur über den Ollama-Provider
        providers.OpenAICompatible({**DEFAULTS, "provider": "openai", "openai_url": "http://localhost:11434/v1"})
    server = providers.OpenAICompatible({**DEFAULTS, "provider": "openai", "openai_url": "http://127.0.0.1:1234/v1"})
    listing = {"data": [{"id": "lokal"}, {"id": "gpt-oss:120b-CLOUD"}]}
    monkeypatch.setattr(providers.httpx, "get", lambda *a, **k: Mock(status_code=200, json=lambda: listing))
    assert server.list_models() == ["lokal"]
    sent = []
    monkeypatch.setattr(providers, "_open_stream", lambda *a: sent.append(a))
    monkeypatch.setattr(providers.httpx, "post", lambda *a, **k: sent.append(a))
    with pytest.raises(providers.ProviderError, match="Ollama-Cloud"):
        server.chat_stream("kimi-k2:1t-cloud", [{"role": "user", "content": "Nur Testdaten"}])
    with pytest.raises(providers.ProviderError, match="Ollama-Cloud"):
        server.complete_json("kimi-k2:1t-cloud", [{"role": "user", "content": "Nur Testdaten"}], {})
    assert sent == []
