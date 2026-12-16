"""Stellt den Stil-Datensatz (FEL-161) aus den Läufen von trainingsdaten_stil.py zusammen: fürs Training und für Hugging Face.

Aufruf (aus dem Projektordner):  python3 training/datensatz_export.py
Liest training/.stil/stil-deepseek-*.jsonl, schreibt training/datensatz/{train,test}.jsonl und README.md (aus
training/datensatz_karte.md mit eingesetzten Zahlen). Schritte:
1. Doppelte raus (gleiche Nutzer-Nachricht = gleiche Frage mit gleichen Quellen, kam in beiden Läufen vor).
2. Leck-Filter: Beispiele, die Themen der Messfragen berühren (testdata/questions*.json), fliegen raus, sonst schönt
   das Training die Messung des Fine-Tunes. Über Weiterleitungen kamen Sammelartikel wie „Gedächtnis“ dazu.
3. „nichts gefunden“ auf ~15 %: diese Beispiele fallen nie durch die Prüfung und wären sonst überrepräsentiert
   (im Rohlauf 29 %), das Modell sagte dann zu oft „nichts gefunden“.
4. Aufteilung 90/10 nach Frage, fester Zufall.
"""

import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = sorted((ROOT / "training" / ".stil").glob("stil-deepseek-*.jsonl"))
OUT = ROOT / "training" / "datensatz"
CARD = ROOT / "training" / "datensatz_karte.md"
NONE_SHARE = 0.15
TEST_SHARE = 0.10
# Themen der Messfragen (testdata/questions.json, questions_jura*.json); Namen und Fachbegriffe, die dort vorkommen
LEAK = re.compile(
    r"Piaget|Objektpermanenz|Baillargeon|Wygotski|Vygotsk|Scaffolding|Fremde Situation|Ainsworth|Harlow|Grossmann|"
    r"Bielefeld|Eta-Quadrat|Cohens? d|ANOVA|Levene|Bonferroni|G\*Power|Stroop|Milgram|\bAsch\b|Moscovici|Festinger|"
    r"kognitive Dissonanz|Zimbardo|Gefängnisexperiment|Bystander|Zuschauereffekt|Genovese|Kobak|Sceery|Inhelder|"
    r"Pendelaufgabe|Le Texier|Phineas Gage|Yerkes|Dodson|Flynn|Holmes|\bRahe\b|Hawthorne|Bobo|\bGarcia\b|Kohlberg|"
    r"Ebbinghaus|Vergessenskurve|Little Albert|Kübler-Ross|Maslow|Bedürfnishierarchie|N170|p-Hacking|Teststärke|"
    r"Mietrecht|Mietvertrag|Vermieter|Kaufrecht|Kaufvertrag|Sachmangel|Nacherfüllung|Gewährleistung",
    re.I,
)


def main() -> None:
    # alle DeepSeek-Läufe, auch die Testläufe mit 50 und 20 Aufgaben (gleiche Prüfungen); Mistral bewusst nicht
    raw = [json.loads(line) for run in RUNS if not run.name.endswith("-abgelehnt.jsonl") for line in run.read_text().splitlines()]
    rejected = sum(len(run.read_text().splitlines()) for run in RUNS if run.name.endswith("-abgelehnt.jsonl"))
    seen, unique = set(), []
    for ex in raw:
        key = ex["messages"][1]["content"]
        if key not in seen:
            seen.add(key)
            unique.append(ex)
    clean = [ex for ex in unique if not LEAK.search(ex["messages"][1]["content"] + ex["messages"][2]["content"])]

    rng = random.Random(2026)
    answered = [ex for ex in clean if not ex["meta"]["art"].endswith("_none")]
    nothing = [ex for ex in clean if ex["meta"]["art"].endswith("_none")]
    nothing = rng.sample(nothing, min(len(nothing), round(len(answered) * NONE_SHARE / (1 - NONE_SHARE))))
    examples = answered + nothing
    rng.shuffle(examples)
    n_test = round(len(examples) * TEST_SHARE)
    test, train = examples[:n_test], examples[n_test:]  # nach Dedupe ist jede Nutzer-Nachricht einmalig

    OUT.mkdir(exist_ok=True)
    for name, rows in (("train", train), ("test", test)):
        with (OUT / f"{name}.jsonl").open("w") as f:
            for ex in rows:
                f.write(json.dumps({"messages": ex["messages"], "meta": {k: ex["meta"][k] for k in ("art", "lehrer")}},
                                   ensure_ascii=False) + "\n")

    kinds = Counter(ex["meta"]["art"] for ex in examples)
    pct = lambda n: f"{n / len(examples):.0%}"  # noqa: E731
    generated = len(raw) + rejected - sum(1 for ex in raw if ex["meta"]["art"].endswith("_none"))  # „nichts gefunden“ ohne Aufruf
    texts = [ex["messages"][2]["content"] for ex in answered if ex in examples]
    words = sorted(len(t.split()) for t in texts)
    sentences = [s for t in texts for s in re.split(r"(?<=[.!?])\s+", t) if len(s.split()) > 4]
    values = {
        "W_MEDIAN": str(words[len(words) // 2]), "W_LOW": str(words[len(words) // 10]),
        "W_HIGH": str(words[9 * len(words) // 10]),
        "P_CITED": f"{sum(bool(re.search(r'\[\d+\]|Interpretation', s)) for s in sentences) / len(sentences):.0%}",
        "P_INTERP": f"{sum('(Interpretation:' in t for t in texts) / len(texts):.0%}",
        "N_TOTAL": f"{len(examples):,}", "N_TRAIN": f"{len(train):,}", "N_TEST": f"{len(test):,}",
        "P_RAG": pct(kinds["rag"]), "P_WIKI": pct(kinds["wiki"]), "P_FOLLOW": pct(kinds["wiki_follow"]),
        "P_NONE": pct(kinds["rag_none"] + kinds["wiki_none"]), "P_REJECTED": f"{rejected / generated:.0%}",
    }
    card = CARD.read_text()
    for key, value in values.items():
        card = card.replace("{" + key + "}", value)
    assert not re.search(r"[{][NPW]_", card), "Platzhalter übrig"
    (OUT / "README.md").write_text(card)

    print(f"Rohbeispiele {len(raw)}, ohne Doppelte {len(unique)}, nach Leck-Filter {len(clean)} "
          f"({len(unique) - len(clean)} entfernt), nach Ausdünnen „nichts gefunden“ {len(examples)}")
    print(f"train {len(train)}, test {len(test)} → {OUT.relative_to(ROOT)}")
    print("Anteile:", {k: pct(v) for k, v in sorted(kinds.items())}, "| durch die Prüfung gefallen:", values["P_REJECTED"])


if __name__ == "__main__":
    main()
