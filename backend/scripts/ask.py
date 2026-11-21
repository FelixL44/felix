"""Chat im Terminal, solange es noch keine Oberfläche gibt. Spricht mit der laufenden App wie später das Frontend.

Aufruf: App starten (uv run studirag), dann in einem zweiten Terminal (aus backend/):
    uv run python scripts/ask.py [--modell qwen2.5:7b] [--modul "Statistik II"]
"""

import argparse
import json
import os
from pathlib import Path

from studirag.session import session_file

import httpx

API = f"http://127.0.0.1:{os.environ.get('STUDIRAG_PORT', 8765)}/api"
HEADERS = {"X-Studirag": "1"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--modell", help="Chat-Modell in den Einstellungen setzen, z. B. qwen2.5:7b")
    parser.add_argument("--modul", help="nur in diesem Modul suchen")
    args = parser.parse_args()

    data_dir = Path(os.environ.get("STUDIRAG_DATA") or Path.home() / "StudiRAG")
    HEADERS["X-Felix-Token"] = session_file(data_dir, int(os.environ.get("STUDIRAG_PORT", 8765))).read_text()
    if args.modell:
        httpx.put(f"{API}/settings", json={"chat_model": args.modell}, headers=HEADERS).raise_for_status()
    folder_id = None
    if args.modul:
        modules = [f for f in httpx.get(f"{API}/tree", headers=HEADERS).json()["folders"] if f["parent_id"] is None]
        folder_id = next((m["id"] for m in modules if m["name"] == args.modul), None)
        if folder_id is None:
            raise SystemExit(f"Modul „{args.modul}“ gibt es nicht. Vorhanden: {', '.join(m['name'] for m in modules)}")
    chat = httpx.post(f"{API}/chats", json={"folder_id": folder_id}, headers=HEADERS).json()

    print("Frage eingeben, Enter drücken. Leere Zeile beendet.")
    while question := input("\n> ").strip():
        sources = []
        with httpx.stream("POST", f"{API}/chats/{chat['id']}/messages", json={"content": question}, headers=HEADERS, timeout=None) as r:
            if r.status_code != 200:
                print(json.loads(r.read())["detail"])
                continue
            for line in r.iter_lines():
                event = json.loads(line)
                if event["type"] == "sources":
                    sources = event["sources"]
                elif event["type"] == "token":
                    print(event["text"], end="", flush=True)
                elif event["type"] == "error":
                    print(f"\n(Fehler: {event['detail']})")
        print("\n" + "\n".join(f"  [{s['n']}] {s['label']}" for s in sources))


if __name__ == "__main__":
    try:
        main()
    except httpx.ConnectError:
        raise SystemExit(f"Die App läuft nicht. Bitte zuerst in einem anderen Terminal starten: uv run studirag\n({API})")
    except KeyboardInterrupt:
        pass
