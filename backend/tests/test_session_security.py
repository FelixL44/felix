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
