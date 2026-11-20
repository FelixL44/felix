"""„Frag mich ab“: Félix stellt eine Frage zu einem zufälligen Abschnitt und bewertet die Antwort.

Ohne Zustand auf dem Server: Die App schickt Frage und erwartete Antwort zum Bewerten wieder mit.
"""

import json
import random

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from . import fach, jobs
from .api import store
from .providers import FOREIGN_SCRIPT, get_provider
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
QUESTION_PROMPT = """Du fragst eine {studentin} zu einem Abschnitt ihrer Unterlagen ab.

Regeln:
- Stelle genau eine kurze, offene Prüfungsfrage auf Deutsch zu einem wichtigen Begriff, Befund oder Zusammenhang.
- Frage nach genau einer Sache. Die Frage muss ohne den Text verständlich sein wie in einer Klausur:
  nicht „in diesem Abschnitt“, „im Text“ oder „laut Autor“.
- „antwort“: die erwartete Antwort in ein bis zwei Sätzen, nur aus dem Abschnitt.
- Verwende die üblichen deutschen Fachbegriffe des Fachs.
- Enthält der Abschnitt nichts Lernbares (z. B. Literaturverzeichnis, Inhaltsverzeichnis, Formalien), lass „frage“ leer."""
# Multiple Choice: bewertet wird ohne zweiten Modellaufruf, auf älteren Laptops spart das eine Minute je Frage.
# „kernaussage“ steht vorn, weil das Modell in dieser Reihenfolge schreibt: erst das Wesentliche finden, dann danach
# fragen (ohne das fragte qwen2.5:7b oft nach Methodendetails, und Frage und Antwort passten nicht zusammen)
CHOICE_SCHEMA = {
    "type": "object",
    "properties": {
        "kernaussage": {"type": "string"},
        "frage": {"type": "string"},
        "richtig": {"type": "string"},
        "falsch": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 3},
    },
    "required": ["kernaussage", "frage", "richtig", "falsch"],
}
CHOICE_PROMPT = """Du fragst eine {studentin} mit einer Multiple-Choice-Frage zu einem Abschnitt ihrer Unterlagen ab.

So gehst du vor:
1. „kernaussage“: zuerst die wichtigste Aussage des Abschnitts in einem Satz, also das, was man für die Klausur lernt:
   ein Begriff, eine Theorie, ein zentraler Befund oder Zusammenhang. Keine Details der Methode (Anzahl von
   Durchgängen, Paaren, Gruppen, Stichprobengröße).
2. „frage“: eine kurze Prüfungsfrage genau zu dieser Kernaussage, verständlich ohne den Text wie in einer Klausur
   (nicht „in diesem Abschnitt“, „im Text“ oder „laut Autor“).
3. „richtig“: die richtige Antwort auf genau diese Frage, höchstens 12 Wörter. Fragt die Frage nach einem Begriff,
   ist die Antwort ein Begriff; fragt sie nach einer Person, eine Person.
4. „falsch“: genau drei falsche Antworten derselben Art und Länge, die plausibel klingen (verwandte Begriffe,
   vertauschte Befunde, andere Zahlen), laut Abschnitt aber eindeutig falsch sind, auch bei genauem Lesen.
   Keine Grenzfälle, keine Begründungen.

Immer: alles auf Deutsch, auch wenn der Abschnitt englisch ist, mit den üblichen deutschen Fachbegriffen des Fachs
(in der Psychologie z. B. „attachment“ = „Bindung“, „dismissing“ = „distanziert“, „sensorimotor“ = „sensomotorisch“).
Enthält der Abschnitt nichts Lernbares (Literaturverzeichnis, Inhaltsverzeichnis, nur Methodendetails, Formalien),
lass „frage“ leer."""
GRADE_SCHEMA = {
    "type": "object",
    "properties": {"bewertung": {"type": "string", "enum": list(VERDICTS)}, "rueckmeldung": {"type": "string"}},
    "required": ["bewertung", "rueckmeldung"],
}
GRADE_PROMPT = """Du bewertest die Antwort einer Studentin auf eine Prüfungsfrage.

Regeln:
- Vergleiche den Inhalt mit der erwarteten Antwort; andere Worte oder Englisch sind in Ordnung.
- Sagt ihre Antwort inhaltlich dasselbe wie die erwartete Antwort, ist sie immer „richtig“.
- „bewertung“: „richtig“, wenn das Wesentliche stimmt; „teilweise“, wenn Wichtiges fehlt oder ungenau ist;
  „falsch“, wenn es nicht stimmt.
- Verlange nichts, was nicht in der erwarteten Antwort steht.
- „rueckmeldung“: ein bis zwei freundliche Sätze auf Deutsch, was gut war und was fehlt. Sprich sie mit „du“ an."""


class QuestionIn(BaseModel):
    folder_id: int | None = None  # Modul oder Ordner; None = alle Module
    choice: bool = False  # Multiple Choice statt freier Antwort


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
        prompt, schema = (CHOICE_PROMPT, CHOICE_SCHEMA) if body.choice else (QUESTION_PROMPT, QUESTION_SCHEMA)
        who = fach.studentin(s, s.file(file["id"])[0]["folder_id"])
        messages = [{"role": "system", "content": prompt.format(studentin=who)}, {"role": "user", "content": jobs.sections(file["name"], [chunk])}]
        reply = provider.complete_json(model, messages, schema)
        asked, expected = str(reply.get("frage", "")).strip(), str(reply.get("richtig" if body.choice else "antwort", "")).strip()
        options = _options(expected, reply.get("falsch")) if body.choice else None
        foreign = FOREIGN_SCRIPT.search(json.dumps(reply, ensure_ascii=False))  # ins Chinesische gerutscht: neuer Versuch
        if asked and expected and (options or not body.choice) and not foreign:
            source = {"file_id": file["id"], "file": file["name"], "page": chunk["page"], "label": label(file["name"], chunk["page"], chunk["heading"])}
            found = {"question": asked, "expected": expected, "source": source}
            if options:
                found |= {"options": options, "correct": options.index(expected), "explanation": str(reply.get("kernaussage", "")).strip()}
            return found
    raise UserError("Félix hat gerade keinen Abschnitt mit Lernstoff erwischt. Bitte noch einmal versuchen.")


def _options(right: str, wrong) -> list[str] | None:
    """Richtige und drei falsche Antworten gemischt; None, wenn das Modell zu wenige oder doppelte geliefert hat."""
    options = [right, *(str(w).strip() for w in (wrong if isinstance(wrong, list) else [])[:3])]
    if len(options) != 4 or "" in options or len({o.casefold() for o in options}) != 4:
        return None
    random.shuffle(options)  # Modelle schreiben die richtige gern an dieselbe Stelle
    return options


@router.post("/quiz/grade")
def grade(body: GradeIn, s: Store = Depends(store)):
    settings = load(s.conn)
    answer = f"Frage: {body.question}\n\nErwartete Antwort: {body.expected}\n\nAntwort der Studentin: {body.answer}"
    messages = [{"role": "system", "content": GRADE_PROMPT}, {"role": "user", "content": answer}]
    reply = get_provider(settings).complete_json(jobs.learning_model(settings), messages, GRADE_SCHEMA)
    verdict, feedback = reply.get("bewertung"), str(reply.get("rueckmeldung", "")).strip()
    if FOREIGN_SCRIPT.search(feedback):
        feedback = ""  # ins Chinesische gerutscht: dann nur das Urteil zeigen
    return {"verdict": verdict if verdict in VERDICTS else "teilweise", "feedback": feedback}
