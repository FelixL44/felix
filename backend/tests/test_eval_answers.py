"""Bewertung in scripts/eval_answers.py: was als richtig belegt, „nichts gefunden“ und Deutsch zählt."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from eval_answers import score  # noqa: E402

from studirag.chat import NOTHING_FOUND  # noqa: E402

SOURCES = [{"n": 1, "file": "Skript_Piaget.pdf", "page": 2}, {"n": 2, "file": "Andere.pdf", "page": 7}]


def test_correct_source_must_be_cited_not_only_found():
    good = score("Ab etwa acht Monaten [1].", SOURCES, "Skript_Piaget.pdf", [2])
    assert good["richtig_belegt"] and good["stelle_gefunden"] and good["belege"] == [1] and good["deutsch"]
    wrong = score("Ab etwa acht Monaten [2].", SOURCES, "Skript_Piaget.pdf", [2])
    assert wrong["stelle_gefunden"] and not wrong["richtig_belegt"]  # Stelle lag vor, Modell zitierte die falsche
    other_page = score("Ab etwa acht Monaten [1].", SOURCES, "Skript_Piaget.pdf", [5])
    assert not other_page["stelle_gefunden"] and not other_page["richtig_belegt"]


def test_law_questions_need_the_right_paragraph():
    laws = [{"n": 1, "file": "Mietrecht.md", "page": None, "label": "Mietrecht.md, Abschnitt „§ 573 Ordentliche Kündigung des Vermieters“"},
            {"n": 2, "file": "Mietrecht.md", "page": None, "label": "Mietrecht.md, Abschnitt „§ 573b Teilkündigung des Vermieters“"}]
    assert score("Eine Teilkündigung geht nur ausnahmsweise [2].", laws, "Mietrecht.md", None, ["§ 573b"])["richtig_belegt"]
    assert not score("Eigenbedarf [1].", laws, "Mietrecht.md", None, ["§ 573b"])["richtig_belegt"]  # § 573 ≠ § 573b
    assert score("Eigenbedarf [1].", laws, "Mietrecht.md", None)["richtig_belegt"]  # ohne Paragraphen zählt die Datei


def test_nothing_found_language_and_chinese():
    nothing = score(f"{NOTHING_FOUND} Die Quellen behandeln das nicht.", SOURCES, None, None)
    assert nothing["nichts_gefunden"] and not nothing["richtig_belegt"] and nothing["belege"] == []
    assert not score("The object permanence develops at the age of eight months [1].", SOURCES, None, None)["deutsch"]
    assert score("Das ist 客观 richtig [1].", SOURCES, None, None)["chinesisch"]
