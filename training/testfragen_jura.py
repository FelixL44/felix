# /// script
# requires-python = ">=3.12"
# dependencies = ["anthropic>=2.12,<3", "pydantic>=2"]
# ///
"""Testfragen im Lehrbuchstil für Jura (FEL-136), geschrieben von Claude Haiku über die Claude-API.

Aufruf (aus dem Projektordner, Schlüssel in training/.env):
    uv run --env-file training/.env training/testfragen_jura.py

Je ausgewähltem Paragraphen aus testdata/Jura/Gesetze/ eine Frage, wie eine Studentin sie beim Lernen stellt,
dazu Fragen außerhalb von Kauf- und Mietrecht (dort soll Félix „nichts gefunden“ sagen). Ergebnis:
    testdata/questions_jura_lehrbuch.json       (Format wie questions_jura.json: question, file, pages, paragraphs)
    testdata/questions_jura_lehrbuch_none.json  (Format wie questions_none.json: Liste von Fragen)
Messen: eval_answers.py --modul Jura --fach jura --fragen … --ohne …
An die API gehen nur öffentliche BGB-Texte, nie Unterlagen der Nutzerin. Danach alle Fragen von Hand durchsehen.
"""

import json
import re
import sys
from pathlib import Path

import anthropic
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
LAWS = ROOT / "testdata" / "Jura" / "Gesetze"
OUT = ROOT / "testdata" / "questions_jura_lehrbuch.json"
OUT_NONE = ROOT / "testdata" / "questions_jura_lehrbuch_none.json"
MODEL = "claude-haiku-5-5"
PER_FILE = 20  # je Gesetz; zusammen 40 Fragen
NONE_COUNT = 8

SYSTEM = """Du schreibst Testfragen für eine Lern-App für Jura-Studentinnen im Grundstudium.
Du bekommst den Text eines Paragraphen aus dem BGB. Schreibe genau eine Frage, wie eine Studentin sie beim Lernen \
für die Klausur oder beim Lesen eines Lehrbuchs stellt und die genau dieser Paragraph beantwortet.
Regeln:
- Ein Satz auf Deutsch, ohne Paragraphennummer und ohne „laut BGB“.
- Nicht aus dem Normtext abschreiben: Nimm die Begriffe, die eine Studentin verwenden würde (Lehrbuchsprache), \
nicht die auffälligen Wörter des Gesetzes.
- Keine Fallschilderung, keine Ja/Nein-Frage über einen Einzelfall; eher „Wann …“, „Unter welchen Voraussetzungen …“, \
„Was gilt, wenn …“, „Welche Rechte hat …“.
- Die Frage muss ohne den Normtext verständlich sein."""

SYSTEM_NONE = f"""Du schreibst Testfragen für eine Lern-App für Jura-Studentinnen. Schreibe {NONE_COUNT} kurze Fragen im \
Lehrbuchstil zu Rechtsgebieten außerhalb von Kauf- und Mietrecht (z. B. Erbrecht, Familienrecht, Arbeitsrecht, \
Strafrecht, Verwaltungsrecht, Deliktsrecht), je ein Satz auf Deutsch, ohne Paragraphennummern. \
Keine Frage darf etwas mit Kauf, Miete, Pacht oder Leasing zu tun haben."""


class Frage(BaseModel):
    frage: str


class Fragen(BaseModel):
    fragen: list[str]


def paragraphs(path: Path) -> list[tuple[str, str]]:
    """[(„§ 573“, Überschrift + Text)] aus den Abschnitten „## § 573 …“; weggefallene und sehr kurze ausgelassen."""
    text = path.read_text()
    parts = re.split(r"^## ", text, flags=re.M)[1:]
    assert len(parts) == text.count("\n## "), path  # jede Überschrift ergibt genau einen Abschnitt
    out = []
    for part in parts:
        m = re.match(r"(§ \d+[a-z]?) ", part)
        if m and "(weggefallen)" not in part and len(part) >= 200:
            out.append((m.group(1), part.strip()))
    return out


def pick_evenly(items: list, k: int) -> list:
    return items if len(items) <= k else [items[round(i * (len(items) - 1) / (k - 1))] for i in range(k)]


def ask(client: anthropic.Anthropic, system: str, content: str, schema: type[BaseModel]) -> BaseModel | None:
    response = client.messages.parse(
        model=MODEL, max_tokens=4000, system=system, output_format=schema,
        messages=[{"role": "user", "content": content}],
    )
    if response.stop_reason != "end_turn" or response.parsed_output is None:
        print(f"  übersprungen ({response.stop_reason})", file=sys.stderr)
        return None
    return response.parsed_output


def main() -> None:
    client = anthropic.Anthropic()  # liest ANTHROPIC_API_KEY aus der Umgebung (training/.env)
    questions = []
    for path in sorted(LAWS.glob("*.md")):
        for para, text in pick_evenly(paragraphs(path), PER_FILE):
            result = ask(client, SYSTEM, text, Frage)
            if result:
                questions.append({"question": result.frage.strip(), "file": path.name, "pages": None, "paragraphs": [para]})
                print(f"{para:>8}  {result.frage.strip()}")
    OUT.write_text(json.dumps(questions, ensure_ascii=False, indent=1) + "\n")

    none = ask(client, SYSTEM_NONE, "Bitte die Fragen schreiben.", Fragen)
    OUT_NONE.write_text(json.dumps([q.strip() for q in none.fragen] if none else [], ensure_ascii=False, indent=1) + "\n")
    print(f"\n{len(questions)} Fragen → {OUT.relative_to(ROOT)}, {len(none.fragen) if none else 0} ohne Antwort → "
          f"{OUT_NONE.relative_to(ROOT)}. Jetzt von Hand durchsehen.")


if __name__ == "__main__":
    main()
