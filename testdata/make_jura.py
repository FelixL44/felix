"""Erzeugt Jura-Testdaten: BGB-Abschnitte als Markdown (Modul „Jura“) und Testfragen mit erwarteten Paragraphen.

Aufruf (aus dem Projektordner):  python3 testdata/make_jura.py
Lädt (nur beim ersten Lauf, danach aus testdata/.jura/):
- das BGB als XML von gesetze-im-internet.de (amtliches Werk, frei nutzbar; Stand siehe Kopf der Markdown-Dateien)
- den Evaluationsteil von GerLayQA (Büttner & Habernal, EACL 2024) vom GitHub-Repo der Autoren, fester Commit.
  Daten laut README nur für nichtkommerzielle Forschung → questions_jura.json wird erzeugt, nicht eingecheckt.
Die Fragen stammen aus dem eval-Teil; trainiert wird später nur mit bgb_train.json (sonst misst man Auswendiglernen).
"""

import hashlib
import io
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE / ".jura"
BGB_URL = "https://www.gesetze-im-internet.de/bgb/xml.zip"
GERLAYQA = "https://raw.githubusercontent.com/trusthlt/eacl24-german-legal-questions/cbc465942f0c1eab25ec8864bc358466e4d88e0e/data/bgb_eval.json"
AREAS = {  # Datei → (erster, letzter Paragraph), im BGB „Kauf, Tausch“ und „Mietvertrag“
    "Kaufrecht": ("§ 433", "§ 480"),
    "Mietrecht": ("§ 535", "§ 580a"),
}
PER_AREA = 15
MIN_LEN, MAX_LEN = 200, 1200  # Zeichen; sehr kurze Fragen sind oft unverständlich, sehr lange sprengen den Prompt


def fetch(url: str, name: str) -> bytes:
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(exist_ok=True)
        print(f"Lade {url}")
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        path.write_bytes(urllib.request.urlopen(request, timeout=60).read())
    return path.read_bytes()


def render(el: ET.Element) -> str:
    """Text eines Absatzes; Aufzählungen (DL/DT/DD) als eigene Zeilen „1. …“."""
    parts = [el.text or ""]
    for child in el:
        parts.append("\n" + "".join(child.itertext()).strip() + " " if child.tag == "DT" else render(child))
        parts.append(child.tail or "")
    return "".join(parts)


def clean(text: str) -> str:
    return "\n".join(re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if line.strip())


def norms() -> tuple[list[tuple[str, str, list[str]]], str]:
    """Alle Paragraphen des BGB in Reihenfolge: (Nummer, Titel, Absätze) und der Stand der Daten."""
    with zipfile.ZipFile(io.BytesIO(fetch(BGB_URL, "bgb-xml.zip"))) as z:
        root = ET.fromstring(z.read(next(n for n in z.namelist() if n.endswith(".xml"))))
    out, stand = [], ""
    for norm in root.findall("norm"):
        stand = stand or norm.get("builddate", "")[:8]
        number = norm.findtext("metadaten/enbez") or ""
        if not number.startswith("§"):
            continue
        paragraphs = [clean(render(p)) for p in norm.findall("textdaten/text/Content/P")]
        out.append((number, clean(norm.findtext("metadaten/titel") or ""), [p for p in paragraphs if p]))
    return out, f"{stand[6:8]}.{stand[4:6]}.{stand[:4]}"


def section(all_norms: list, first: str, last: str) -> list:
    numbers = [n for n, _, _ in all_norms]
    return all_norms[numbers.index(first) : numbers.index(last) + 1]


def markdown(name: str, norms_: list, stand: str) -> str:
    first, last = norms_[0][0], norms_[-1][0]
    head = f"# {name} (BGB {first} bis {last.removeprefix('§ ')})\n\nQuelle: gesetze-im-internet.de, Stand {stand}. Nicht die amtliche Fassung.\n"
    body = [f"## {number} {title}\n\n" + "\n\n".join(paragraphs) for number, title, paragraphs in norms_ if paragraphs]
    return head + "\n" + "\n\n".join(body) + "\n"


def questions(eval_items: list, numbers: set[str], file: str) -> list[dict]:
    """Fragen, deren Paragraphen alle im Abschnitt liegen; feste Auswahl über einen Hash statt Zufall."""
    fitting = [
        q for q in eval_items
        if q["Paragraphs"] and set(q["Paragraphs"]) <= numbers and MIN_LEN <= len(q["Question_text"]) <= MAX_LEN
    ]  # fmt: skip
    fitting.sort(key=lambda q: hashlib.sha1(q["Question_text"].encode()).hexdigest())
    return [
        {"question": re.sub(r"\s+", " ", q["Question_text"]).strip(), "file": file, "pages": None, "paragraphs": q["Paragraphs"]}
        for q in fitting[:PER_AREA]
    ]


def main() -> None:
    all_norms, stand = norms()
    eval_items = json.loads(fetch(GERLAYQA, "bgb_eval.json"))
    folder = HERE / "Jura" / "Gesetze"
    folder.mkdir(parents=True, exist_ok=True)
    picked = []
    for name, (first, last) in AREAS.items():
        part = section(all_norms, first, last)
        (folder / f"{name}.md").write_text(markdown(name, part, stand))
        picked += questions(eval_items, {n for n, _, _ in part}, f"{name}.md")
        print(f"{name}.md: {len(part)} Paragraphen")
    (HERE / "questions_jura.json").write_text(json.dumps(picked, ensure_ascii=False, indent=1) + "\n")
    print(f"questions_jura.json: {len(picked)} Fragen (Stand BGB {stand})")


if __name__ == "__main__":
    main()
