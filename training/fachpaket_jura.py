"""Baut das Fachpaket Jura (Kauf- und Mietrecht) nach backend/studirag/fach/jura/.

Aufruf (aus backend/, Ollama mit bge-m3 muss laufen):  uv run python ../training/fachpaket_jura.py
Inhalt:
- gesetze/Kaufrecht.md, gesetze/Mietrecht.md: dieselben Texte wie die Testdaten (testdata/make_jura.py, BGB-XML)
- fragen.npz: Vektoren der GerLayQA-Trainingsfragen zu diesen Paragraphen (bge-m3, float16) und ihre Paragraphen
- paket.json: Embedding-Modell, Stand, Quellen
Nur der Trainingsteil (bgb_train.json); Fragen, die wortgleich im Evaluationsteil stehen, fliegen raus.
GerLayQA ist nur für nichtkommerzielle Forschung freigegeben: das Paket wird nicht eingecheckt.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "testdata"))
import make_jura  # noqa: E402

from studirag.fach import PAKETE  # noqa: E402
from studirag.providers import ollama_embed  # noqa: E402

TRAIN = make_jura.GERLAYQA.replace("bgb_eval.json", "bgb_train.json")
EMBED_MODEL = "bge-m3"  # wie in den Einstellungen; passt es nicht, ignoriert Félix das Paket (fach.votes)
MAX_CHARS = 2000  # sehr lange Schilderungen kürzen; der Anfang trägt den Sachverhalt


def main() -> None:
    all_norms, stand = make_jura.norms()
    target = PAKETE / "jura"
    (target / "gesetze").mkdir(parents=True, exist_ok=True)
    numbers: set[str] = set()
    for name, (first, last) in make_jura.AREAS.items():
        part = make_jura.section(all_norms, first, last)
        (target / "gesetze" / f"{name}.md").write_text(make_jura.markdown(name, part, stand))
        numbers |= {n for n, _, _ in part}

    evals = {q["Question_text"] for q in json.loads(make_jura.fetch(make_jura.GERLAYQA, "bgb_eval.json"))}
    train = [
        q for q in json.loads(make_jura.fetch(TRAIN, "bgb_train.json"))
        if set(q["Paragraphs"]) & numbers and q["Question_text"] not in evals
    ]  # fmt: skip
    print(f"{len(train)} Trainingsfragen zu Kauf- und Mietrecht, bette ein …")
    began, vectors = time.monotonic(), []
    for i in range(0, len(train), 32):
        vectors += ollama_embed([q["Question_text"][:MAX_CHARS] for q in train[i : i + 32]], "http://127.0.0.1:11434", EMBED_MODEL)
    paragraphs = [[p for p in q["Paragraphs"] if p in numbers] for q in train]
    np.savez_compressed(target / "fragen.npz", vectors=np.asarray(vectors, dtype=np.float16), paragraphs=json.dumps(paragraphs, ensure_ascii=False))
    (target / "paket.json").write_text(json.dumps({
        "fach": "jura", "embed_model": EMBED_MODEL, "fragen": len(train), "bgb_stand": stand,
        "quellen": ["BGB: gesetze-im-internet.de", "Fragen: GerLayQA, Büttner & Habernal (EACL 2024), bgb_train.json, Commit cbc4659"],
    }, ensure_ascii=False, indent=1) + "\n")  # fmt: skip
    print(f"Fertig in {time.monotonic() - began:.0f} s: {target}")


if __name__ == "__main__":
    main()
