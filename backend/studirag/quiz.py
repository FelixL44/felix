"""„Frag mich ab“: Félix stellt eine Frage zu einem zufälligen Abschnitt und bewertet die Antwort.

Ohne Zustand auf dem Server: Die App schickt Frage und erwartete Antwort zum Bewerten wieder mit.
"""

import random

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from . import jobs
from .api import store
from .providers import get_provider
from .search import label
from .settings import load
from .storage import Store, UserError

router = APIRouter(prefix="/api")

MIN_CHARS = 300  # Titelfolien und Zwischenüberschriften geben keine sinnvolle Frage her
TRIES = 3
VERDICTS = ("richtig", "teilweise", "falsch")
QUESTION_SCHEMA = {
    "type": "object",
    "properties": {"frage": {"type": "string"}, "antwort": {"type": "string"}},
    "required": ["frage", "antwort"],
}
QUESTION_PROMPT = """Du fragst eine Psychologie-Studentin zu einem Abschnitt ihrer Unterlagen ab.

Regeln:
- Stelle genau eine kurze, offene Prüfungsfrage auf Deutsch zu einem wichtigen Begriff, Befund oder Zusammenhang.
- Frage nach genau einer Sache. Die Frage muss ohne den Text verständlich sein wie in einer Klausur:
  nicht „in diesem Abschnitt“, „im Text“ oder „laut Autor“.
- „antwort“: die erwartete Antwort in ein bis zwei Sätzen, nur aus dem Abschnitt.
- Verwende die üblichen deutschen Fachbegriffe der Psychologie.
- Enthält der Abschnitt nichts Lernbares (z. B. Literaturverzeichnis, Inhaltsverzeichnis, Formalien), lass „frage“ leer."""
GRADE_SCHEMA = {
    "type": "object",
    "properties": {"bewertung": {"type": "string", "enum": list(VERDICTS)}, "rueckmeldung": {"type": "string"}},
    "required": ["bewertung", "rueckmeldung"],
}
GRADE_PROMPT = """Du bewertest die Antwort einer Psychologie-Studentin auf eine Prüfungsfrage.

Regeln:
- Vergleiche den Inhalt mit der erwarteten Antwort; andere Worte oder Englisch sind in Ordnung.
- Sagt ihre Antwort inhaltlich dasselbe wie die erwartete Antwort, ist sie immer „richtig“.
- „bewertung“: „richtig“, wenn das Wesentliche stimmt; „teilweise“, wenn Wichtiges fehlt oder ungenau ist;
  „falsch“, wenn es nicht stimmt.
- Verlange nichts, was nicht in der erwarteten Antwort steht.
- „rueckmeldung“: ein bis zwei freundliche Sätze auf Deutsch, was gut war und was fehlt. Sprich sie mit „du“ an."""


class QuestionIn(BaseModel):
    folder_id: int | None = None  # Modul oder Ordner; None = alle Module


class GradeIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    expected: str = Field(min_length=1, max_length=5000)
    answer: str = Field(min_length=1, max_length=5000)


@router.post("/quiz/question")
def question(body: QuestionIn, request: Request, s: Store = Depends(store)):
    settings = load(s.conn)
    model = jobs.learning_model(settings)
    in_scope = set(s.file_ids_under(body.folder_id)) if body.folder_id is not None else None
    files = [r for r in s.conn.execute("SELECT id, name FROM files WHERE status = 'done'") if in_scope is None or r["id"] in in_scope]
    if not files:
        raise UserError("Hier gibt es noch keine eingelesenen Dateien zum Abfragen.")
    provider = get_provider(settings)
    for _ in range(TRIES):
        file = random.choice(files)
        chunks = request.app.state.index.file_chunks(file["id"])
        chunks = [c for c in chunks if len(c["text"]) >= MIN_CHARS] or chunks
        if not chunks:
            continue
        chunk = random.choice(chunks)
        messages = [{"role": "system", "content": QUESTION_PROMPT}, {"role": "user", "content": jobs.sections(file["name"], [chunk])}]
        reply = provider.complete_json(model, messages, QUESTION_SCHEMA)
        asked, expected = str(reply.get("frage", "")).strip(), str(reply.get("antwort", "")).strip()
        if asked and expected:
            source = {"file_id": file["id"], "file": file["name"], "page": chunk["page"], "label": label(file["name"], chunk["page"], chunk["heading"])}
            return {"question": asked, "expected": expected, "source": source}
    raise UserError("Félix hat gerade keinen Abschnitt mit Lernstoff erwischt. Bitte noch einmal versuchen.")


@router.post("/quiz/grade")
def grade(body: GradeIn, s: Store = Depends(store)):
    settings = load(s.conn)
    answer = f"Frage: {body.question}\n\nErwartete Antwort: {body.expected}\n\nAntwort der Studentin: {body.answer}"
    messages = [{"role": "system", "content": GRADE_PROMPT}, {"role": "user", "content": answer}]
    reply = get_provider(settings).complete_json(jobs.learning_model(settings), messages, GRADE_SCHEMA)
    verdict = reply.get("bewertung")
    return {"verdict": verdict if verdict in VERDICTS else "teilweise", "feedback": str(reply.get("rueckmeldung", "")).strip()}
