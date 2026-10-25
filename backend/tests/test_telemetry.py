"""Nutzungsdaten: nur Ereignisse und Werte aus der Positivliste, nie Inhalte."""

import json

import pytest
from conftest import upload

from studirag import telemetry
from studirag.db import connect
from studirag.telemetry import EVENTS, clean

SECRET = "Lea Geheim VL05_Trauma.pdf /Users/lea/Uni"


def stored(c) -> list[dict]:
    return c.get("/api/events?limit=500").json()


def test_unknown_events_fields_and_values_are_dropped():
    assert clean("datei_geoeffnet", {"name": SECRET}) is None
    assert clean("search", {"treffer": 3, "frage": SECRET}) == {"treffer": 3}
    assert clean("search", {"treffer": "3"}) == {}  # Zahl als Text: weg
    assert clean("search", {"treffer": True}) == {}  # bool ist in Python auch ein int
    assert clean("files_added", {"endungen": ["PDF", "docx", "exe", SECRET], "ziel": SECRET}) == {"endungen": ["andere", "docx", "pdf"]}
    assert clean("app_start", {"chat_modell": "qwen2.5:7b", "such_modell": "bge-m3:latest", "lern_modell": SECRET}) == {
        "chat_modell": "qwen2.5:7b", "such_modell": "bge-m3", "lern_modell": "andere",
    }  # fmt: skip
    assert clean("app_start", {"os_version": "15.6.1", "version": "1.0 beta"}) == {"os_version": "15.6.1"}


@pytest.mark.parametrize("name,field", [(n, f) for n, fields in EVENTS.items() for f in fields])
def test_no_field_can_hold_free_text(name, field):
    """Jedes Feld: beliebiger Text wird verworfen oder auf einen festen Wert abgebildet, nie übernommen."""
    spec = EVENTS[name][field]
    fixed = getattr(spec, "values", None) or getattr(getattr(spec, "item", None), "values", set())  # Liste: ihre Einträge
    for value in (SECRET, [SECRET], "x" * 300, {"text": SECRET}):
        out = clean(name, {field: value}).get(field)
        assert all(v in fixed for v in (out if isinstance(out, list) else [] if out is None else [out]))


@pytest.mark.usefixtures("paragraphs_as_pages")
def test_real_use_stores_no_content(client):
    upload(client, {"Geheim Modul/Notizen/Lea Trauma.txt": "Absatz eins über Bindung.\n\nAbsatz zwei."})
    client.post("/api/search", json={"query": SECRET})
    client.post("/api/events", json={"name": "files_added", "props": {"anzahl": 1, "endungen": ["txt"], "ziel": SECRET}})
    assert client.post("/api/events", json={"name": "spion", "props": {}}).json() == {"ok": False}

    events = stored(client)
    names = {e["name"] for e in events}
    assert {"app_start", "indexing_done", "search", "files_added"} <= names
    done = next(e for e in events if e["name"] == "indexing_done")["props"]
    assert done["dateien"] == 1 and done["seiten"] == 2 and done["fehler"] == 0
    start = next(e for e in events if e["name"] == "app_start")["props"]
    assert start["os"] in ("mac", "windows", "linux") and start["ram_gb"] > 0 and start["sitzung_nr"] == 1
    text = json.dumps(events, ensure_ascii=False)
    for word in ("Lea", "Geheim", "Trauma", "Bindung", "Users", "VL05"):
        assert word not in text


def test_open_sessions_get_an_end_at_next_start(client, data_dir):
    client.post("/api/events", json={"name": "view_opened", "props": {"bereich": "chat"}})
    db = data_dir / ".studirag/studirag.db"
    conn = connect(db)
    try:  # wie nach hartem Beenden: ohne session_end
        telemetry.close_open_sessions(conn)
        row = conn.execute("SELECT props FROM events WHERE name = 'session_end'").fetchone()
    finally:
        conn.close()
    assert json.loads(row["props"])["bereiche"] == ["chat"]


def test_session_end_on_shutdown(client):
    client.post("/api/events", json={"name": "view_opened", "props": {"bereich": "karten"}})
    client.app.state.track.end_session()
    end = next(e for e in stored(client) if e["name"] == "session_end")["props"]
    assert end["bereiche"] == ["karten"] and end["dauer_min"] >= 0


def test_system_info_has_ram_and_os():
    info = telemetry.system_info()
    assert clean("app_start", info) == info  # alles davon passt durch die Positivliste
