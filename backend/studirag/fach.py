"""Fachpakete: Gesetzestexte und vorberechnete Beispielfragen je Fach (zuerst Jura, Kauf- und Mietrecht).

Ein Modul mit „Fach: Jura“ bekommt die Gesetze als normale Dateien in seinen Ordner „Gesetze“ (eingelesen wie alles
andere, also anklickbar). Die Suche nimmt zusätzlich Laienfragen mit bekannten Paragraphen (GerLayQA-Trainingsteil):
die ähnlichsten stimmen für ihre Paragraphen ab. Gemessen auf 30 Testfragen: richtiger Paragraph in den Top 5
12 → 19 von 30, ohne zusätzlichen Modellaufruf (die Frage wird für die Suche ohnehin eingebettet).

Pakete baut training/fachpaket_jura.py nach studirag/fach/<fach>/ (nicht eingecheckt: aus GerLayQA abgeleitet,
nur nichtkommerziell). Fehlt das Paket oder passt das Embedding-Modell nicht, sucht Félix wie ohne Fach.
"""

import json
import re
from functools import cache
from pathlib import Path

import numpy as np

from .providers import Ollama, ProviderError, short

PAKETE = Path(__file__).parent / "fach"
FAECHER = {"jura": {"name": "Jura", "model": "felix-jura:7b"}}
LAWS = "Gesetze"  # Ordner im Modul, in den die Gesetzestexte kommen
NEIGHBOURS = 30  # so viele ähnliche Beispielfragen stimmen ab (gemessen: 30 gut, mehr verwässert)
PARAGRAPH = re.compile(r"^§ \d+[a-z]*$")


@cache
def paket(fach: str) -> dict | None:
    """Metadaten, normierte Fragevektoren und ihre Paragraphen; None, wenn das Paket nicht gebaut ist."""
    folder = PAKETE / fach
    if fach not in FAECHER or not (folder / "paket.json").exists():
        return None
    meta = json.loads((folder / "paket.json").read_text())
    data = np.load(folder / "fragen.npz")
    vectors = data["vectors"].astype(np.float32)
    paragraphs = [[p for p in ps if PARAGRAPH.match(p)] for ps in json.loads(str(data["paragraphs"]))]
    return {**meta, "folder": folder, "vectors": vectors / np.linalg.norm(vectors, axis=1, keepdims=True), "paragraphs": paragraphs}


def available() -> dict[str, str]:
    """Fächer mit gebautem Paket (für die Oberfläche): {"jura": "Jura"}."""
    return {f: v["name"] for f, v in FAECHER.items() if paket(f)}


def votes(fach: str | None, vector: list[float], embed_model: str) -> list[str]:
    """Paragraphen, nach Stimmen der ähnlichsten Beispielfragen sortiert; [] ohne passendes Paket."""
    p = paket(fach) if fach else None
    if p is None or short(p["embed_model"]) != short(embed_model) or len(vector) != p["vectors"].shape[1]:
        return []
    v = np.asarray(vector, dtype=np.float32)
    sims = p["vectors"] @ (v / np.linalg.norm(v))
    score: dict[str, float] = {}
    for i in np.argsort(-sims)[:NEIGHBOURS]:
        for paragraph in p["paragraphs"][i]:
            score[paragraph] = score.get(paragraph, 0.0) + float(sims[i])
    return sorted(score, key=score.get, reverse=True)


def studentin(store, folder_id: int | None) -> str:
    """„Jura-Studentin“ in einem Modul mit Fach, sonst neutral „Studentin“ (für die Prompts ans Modell)."""
    name = FAECHER.get(store.folder(store.module_of(folder_id))["fach"] or "", {}).get("name") if folder_id else None
    return f"{name}-Studentin" if name else "Studentin"


def law_files(fach: str) -> list[Path]:
    p = paket(fach)
    return sorted((p["folder"] / "gesetze").glob("*.md")) if p else []


def model(fach: str | None, settings: dict) -> str | None:
    """Fachmodell, falls installiert (sonst None → Standard-Chatmodell)."""
    if not fach or settings["provider"] != "ollama":
        return None
    wanted = FAECHER[fach]["model"]
    try:
        return wanted if short(wanted) in {short(m) for m in Ollama(settings).list_models()} else None
    except ProviderError:
        return None
