"""Misst, wie oft die erwartete Stelle (Datei + Seite) unter den Top-k-Treffern der Suche ist.

Aufruf (aus backend/):  uv run python scripts/eval_search.py [--fresh] [-k 5] [-v]
Braucht Ollama mit bge-m3. Indexiert testdata/ beim ersten Lauf nach testdata/.eval/ und nutzt das danach weiter;
--fresh baut den Index neu (z. B. nach Änderungen am Chunking), der Docling-Cache bleibt dabei erhalten.

Mit eigenen Unterlagen (App vorher beenden):
    uv run python scripts/eval_search.py --data ~/StudiRAG --questions ~/meine_fragen.json
Nutzt den vorhandenen Index, ändert nichts. Weitergeben nur die Zahlen, nicht die Fragen oder Treffer.
"""

import argparse
import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from studirag.main import create_app

TESTDATA = Path(__file__).resolve().parents[2] / "testdata"
WORK = TESTDATA / ".eval"
SKIP = {"questions.json", "questions_none.json", "questions_jura.json", "QUELLEN.md", "make_testdata.py", "make_jura.py"}


def index_testdata(client: TestClient) -> None:
    paths = [
        p
        for p in sorted(TESTDATA.rglob("*"))
        if p.is_file() and ".eval" not in p.parts and "__pycache__" not in p.parts and p.name not in SKIP
        and not p.name.startswith("questions")  # Fragenlisten (auch neue) gehören nicht in den Index
    ]
    for i in range(0, len(paths), 10):  # oberster Ordner wird Modul, wie beim Reinziehen in die App
        batch = paths[i : i + 10]
        r = client.post(
            "/api/files",
            data={"paths": [str(p.relative_to(TESTDATA)) for p in batch]},
            files=[("files", ("x", p.read_bytes())) for p in batch],
        )
        r.raise_for_status()
    print(f"Indexiere {len(paths)} Dateien …")
    client.app.state.indexer.drain()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh", action="store_true", help="Index neu aufbauen")
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument("-v", "--verbose", action="store_true", help="Treffer jeder Frage zeigen")
    parser.add_argument("--data", type=Path, help="vorhandenes Datenverzeichnis messen statt der Testdaten")
    parser.add_argument("--questions", type=Path, default=TESTDATA / "questions.json", help="Fragenliste (JSON)")
    args = parser.parse_args()
    if args.data:
        evaluate_existing(args.data.expanduser(), args.questions.expanduser(), args.k, args.verbose)
        return

    if args.fresh and WORK.exists():
        for child in WORK.iterdir():
            if child.is_dir() and child.name != ".studirag":  # Dateien daneben sind Ergebnisse von eval_answers.py
                shutil.rmtree(child)
        for child in (WORK / ".studirag").iterdir():
            if child.name != "cache":
                shutil.rmtree(child) if child.is_dir() else child.unlink()

    app = create_app(WORK, start_worker=False)  # echte Ollama-Embeddings, Docling im Kindprozess
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Studirag": "1", "X-Felix-Token": app.state.session_token}) as client:
        if not client.get("/api/tree").json()["files"]:
            index_testdata(client)
        status = client.get("/api/status").json()
        if status["problem"]:
            raise SystemExit(status["problem"])
        print(f"Index: {status['counts']}, {app.state.index.count()} Chunks")

        report(client, args.questions, args.k, args.verbose)


def evaluate_existing(data: Path, questions: Path, k: int, verbose: bool) -> None:
    if not (data / ".studirag" / "studirag.db").exists():
        raise SystemExit(f"In {data} gibt es keine Daten von Félix.")
    app = create_app(data, start_worker=False)
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Studirag": "1", "X-Felix-Token": app.state.session_token}) as client:
        counts = client.get("/api/status").json()["counts"]
        if counts.get("pending") or counts.get("processing"):
            print(f"Achtung: {counts.get('pending', 0) + counts.get('processing', 0)} Dateien sind noch nicht indexiert.")
        report(client, questions, k, verbose)


def report(client: TestClient, questions: Path, k: int, verbose: bool) -> None:
    hits, mrr, misses = evaluate(client, k, verbose, questions)
    n = hits + len(misses)
    print(f"\nTreffer in den Top {k}: {hits}/{n} = {hits / n:.0%}   MRR: {mrr:.2f}")
    for q, results in misses:
        found = ", ".join(f"{r['file']} S.{r['page']}" for r in results[:3])
        print(f"  ✗ {q['question']}\n      erwartet {q['file']} S.{q['pages']}, gefunden: {found}")


def evaluate(
    client: TestClient, k: int = 5, verbose: bool = False, questions_file: Path = TESTDATA / "questions.json"
) -> tuple[int, float, list]:
    """Gibt Treffer, mittleren reziproken Rang und die verfehlten Fragen (mit ihren Ergebnissen) zurück."""
    questions = json.loads(questions_file.read_text())
    hits, reciprocal, misses = 0, 0.0, []
    for q in questions:
        results = client.post("/api/search", json={"query": q["question"], "k": k}).json()
        rank = next(
            (
                i
                for i, r in enumerate(results, 1)
                if r["file"] == q["file"] and (q["pages"] is None or r["page"] in q["pages"])
            ),
            None,
        )
        if rank:
            hits += 1
            reciprocal += 1 / rank
        else:
            misses.append((q, results))
        if verbose:
            print(f"{'✓' if rank else '✗'} {rank or '-'}  {q['question']}")
            for r in results:
                print(f"      {r['file']} S.{r['page']}")
    return hits, reciprocal / len(questions), misses


if __name__ == "__main__":
    main()
