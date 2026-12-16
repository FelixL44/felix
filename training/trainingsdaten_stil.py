"""Trainingsdaten für den Antwortstil (FEL-161): Musterantworten eines offenen Lehrer-Modells im Prompt-Format von Vivi.

Aufruf (aus backend/, OpenRouter-Schlüssel als LEHRER_API_KEY in training/.env):
    uv run --env-file ../training/.env python ../training/trainingsdaten_stil.py --anzahl 50 --lehrer deepseek

Lehrer nur mit Lizenz/Bedingungen, die das Trainieren mit den Ausgaben erlauben (Stand 12.12.2026):
- deepseek: DeepSeek V4.1 Flash, Gewichte MIT, über DeepInfra (FP8). DeepSeeks eigene API-Bedingungen nennen Distillation
  ausdrücklich als erlaubt.
- mistral: Mistral Large 3 (2512), Gewichte Apache 2.0, über Mistral (EU). Commercial Terms 3.1: Output gehört dem Kunden;
  ausdrückliches Trainingsverbot nur für Bild-Ausgaben (3.3), Verbot des Nachbaus der Mistral-Produkte (2.2 d/e).
Nicht erlaubt und darum nicht eingebaut: Claude, Gemini, OpenAI (Bedingungen verbieten Training konkurrierender Modelle).

Jedes Beispiel ist ein Chat wie im Alltag: Systemprompt und Nutzer-Nachricht aus chat.build_messages (nummerierte
Quellen, Frage, ggf. „Vorige Frage“), dazu die Musterantwort. Mischung:
- germanrag (DiscoResearch, CC BY 4.0): deutsche Wikipedia-Abschnitte mit Ablenkern; Fragen ohne Antwort → „nichts gefunden“.
- Psychologie aus der deutschen Wikipedia (CC BY-SA 4.0): Themen, die NICHT in den Messfragen vorkommen (sonst schönt
  das Training die Messwerte). Der Lehrer schreibt Lernfrage und Rückfrage; Ablenker aus anderen Abschnitten.
„nichts gefunden“ braucht keinen API-Aufruf: die Antwort ist der feste Satz. Jede Musterantwort wird zweimal geprüft:
im Code (gültige Belege, kein „laut Quelle“, Länge) und vom Lehrer Satz für Satz gegen die Quellen (trägt die Quelle die
Aussage, folgt jede Interpretation aus den Quellen). Durchgefallenes landet in einer eigenen Datei zum Ansehen.
An die API gehen nur öffentliche Texte, nie Unterlagen der Nutzerin.
Ergebnis: training/.stil/stil-<modell>-<anzahl>.jsonl ({"messages": [...], "meta": {...}}) und …-abgelehnt.jsonl
"""

import argparse
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx

from studirag.chat import NOTHING_FOUND, build_messages
from studirag.providers import FOREIGN_SCRIPT
from studirag.search import label

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "training" / ".stil"
CACHE = OUT / "cache"
HEADERS = {"User-Agent": "Vivi-Trainingsdaten/0.1 (privates Lernprojekt)"}  # Wikipedia verlangt einen Namen
URL = "https://openrouter.ai/api/v1/chat/completions"
# Modell, fest gewählter Anbieter (keine Ausweichanbieter mit anderen Bedingungen/gröberer Quantisierung),
# $ je Million Tokens (ein, aus) laut OpenRouter am 12.12.2026, nur für die Kostenanzeige
LEHRER = {
    "deepseek": ("deepseek/deepseek-v4.1-flash", "deepinfra/fp8", (0.14, 0.42)),
    "mistral": ("mistralai/mistral-large-2512", "mistral/eu", (0.55, 1.65)),
}
# Bewusst keine Themen der Messfragen (Piaget, Bindung, Milgram, Asch, Bystander, Zimbardo, Dissonanz, Konditionierung …)
TOPICS = [
    "Arbeitsgedächtnis", "Big Five (Psychologie)", "Selbstwirksamkeitserwartung", "Priming (Psychologie)", "Placebo",
    "Halo-Effekt", "Ankereffekt", "Gruppendenken", "Selbstbestimmungstheorie", "Flow (Psychologie)", "Resilienz (Psychologie)",
    "Prokrastination", "Emotionsregulation", "Mere-Exposure-Effekt", "Attributionstheorie", "Theory of Mind",
    "Kognitive Verzerrung", "Sozialer Vergleich", "Stereotype Threat", "Erlernte Hilflosigkeit",
    # Erweiterung für den vollen Lauf (~1.750 Aufgaben brauchen ~900 Abschnitte); fehlende Artikel werden übersprungen
    "Langzeitgedächtnis", "Episodisches Gedächtnis", "Prospektives Gedächtnis", "Aufmerksamkeit", "Exekutive Funktionen",
    "Metakognition", "Intrinsische Motivation", "Leistungsmotivation", "Kontrollüberzeugung", "Selbstkonzept",
    "Selbstwertgefühl", "Bestätigungsfehler", "Verfügbarkeitsheuristik", "Repräsentativitätsheuristik", "Framing-Effekt",
    "Rückschaufehler", "Dunning-Kruger-Effekt", "Fundamentaler Attributionsfehler", "Selbsterfüllende Prophezeiung",
    "Rosenthal-Effekt", "Vorurteil", "Kontakthypothese", "Theorie der sozialen Identität", "Gruppenpolarisierung",
    "Empathie", "Stress", "Coping (Psychologie)", "Burnout-Syndrom", "Depression", "Generalisierte Angststörung",
    "Panikstörung", "Zwangsstörung", "Posttraumatische Belastungsstörung", "Kognitive Verhaltenstherapie", "Achtsamkeit",
    "Schlaf", "Zirkadiane Rhythmik", "Emotion", "Basisemotion", "Spiegelneuron", "Neuronale Plastizität",
    "Spracherwerb", "Infantile Amnesie", "Lernstrategie", "Testeffekt", "Kreativität", "Problemlösen",
    "Persönlichkeitspsychologie", "Temperament", "Narzissmus", "Psychopathie", "Prosoziales Verhalten", "Einsamkeit",
    "Optimismus", "Glück",
]
SKIP = {"Literatur", "Weblinks", "Einzelnachweise", "Siehe auch", "Anmerkungen", "Quellen", "Filme", "Rezeption", "Verweise", "Werke"}
SOURCES = 5

TEACHER = """Du schreibst Musterantworten, mit denen ein kleines lokales Sprachmodell trainiert wird. Antworte genau so, \
wie das ideale Modell unter den Regeln unten antworten würde: wie eine sehr gute Tutorin, in klarem, natürlichem \
Deutsch, mit den Fachbegriffen des Fachs.
Zusätzlich für Musterantworten:
- Meist 80 bis 200 Wörter; einfache Faktenfragen kürzer. Kernaussage zuerst, dann Erklärung in Absätzen.
- Jeder Satz mit Inhalt aus den Quellen endet mit seiner Quellennummer, z. B. [2]. Schreib über den Inhalt, nie über \
die Quellen selbst („laut Quelle 2“, „die Quelle beschreibt“, „in deinen Unterlagen wird … genannt“).
- „(Interpretation: …)“ nur, wenn sie sich direkt aus den Quellen ergibt: zwei belegte Aussagen verbinden oder eine \
in einfachen Worten zusammenfassen. Höchstens eine pro Antwort, etwa in jeder vierten Antwort. Ohne runde Klammern \
im Inneren. Keine Zahlen, Namen, Studien oder Fakten, die nicht in den Quellen stehen, auch nicht in der Interpretation.
- Fett (**…**) höchstens für zwei, drei zentrale Fachbegriffe beim ersten Auftreten. Keine Überschriften, auch keine \
fett gesetzten Zwischenzeilen, keine Einleitung wie „Gute Frage“, kein Schlusssatz wie „Ich hoffe …“.
- Beantwortet keine Quelle die Frage, schreibe nur den einen Satz aus den Regeln und sonst nichts.

Regeln des Modells:
"""

CHECK = """Prüfe streng eine Musterantwort gegen die nummerierten Quellen, mit denen sie geschrieben wurde.
1. Jede Aussage mit [n] muss von Quelle n getragen werden (sinngemäß genügt, Umformulieren ist erlaubt).
2. Jede „(Interpretation: …)“ muss direkt aus den Quellen folgen: belegte Aussagen verbinden oder zusammenfassen. \
Kein neuer Fakt, keine Zahl, kein Name, kein Wissen von außen.
3. Sätze ohne [n] und ohne Interpretation dürfen nur Überleitungen sein, keine neuen Sachaussagen.
Antworte genau in zwei Zeilen:
URTEIL: ok   (oder: URTEIL: fehler)
GRUND: ein kurzer Satz (bei ok: -)"""

ASK = """Unten steht ein Abschnitt aus einem deutschen Lexikonartikel zur Psychologie. Schreibe eine Frage, wie eine \
Psychologie-Studentin sie beim Lernen stellen würde und die dieser Abschnitt beantwortet: verständlich ohne den \
Abschnitt, ohne „im Text“ oder „laut Artikel“, gern „Was versteht man unter …“, „Warum …“, „Wie …“, „Was ist der \
Unterschied …“. Dann eine kurze Rückfrage, die an die erste Frage anknüpft (z. B. „Und wie …?“, „Gilt das auch …?“) und \
die der Abschnitt ebenfalls beantwortet.
Antworte genau in zwei Zeilen:
FRAGE: …
RÜCKFRAGE: …

Abschnitt ({title}):
{text}"""


def get_json(url: str) -> dict:
    """Mit Geduld: bei 429 so lange warten, wie der Server sagt (Wikipedia drosselt unbekannte Programme)."""
    for attempt in range(1, 6):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60))
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 5:
                raise
            time.sleep(int(e.headers.get("Retry-After") or 10 * attempt))
    raise AssertionError("unerreichbar")


def cached(name: str, fetch) -> object:
    path = CACHE / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(fetch(), ensure_ascii=False))
    return json.loads(path.read_text())


def germanrag() -> list[dict]:
    """Alle 3.362 Zeilen von DiscoResearch/germanrag (contexts, question, answer, positive_ctx_idx)."""
    def fetch():
        rows, base = [], "https://datasets-server.huggingface.co/rows?dataset=DiscoResearch%2Fgermanrag&config=default&split=train"
        for offset in range(0, 3400, 100):
            rows += [r["row"] for r in get_json(f"{base}&offset={offset}&length=100")["rows"]]
        return rows
    return cached("germanrag.json", fetch)


def wikipedia() -> list[dict]:
    """Abschnitte der Psychologie-Artikel: [{title, heading, text}], je höchstens ~1.800 Zeichen."""
    def fetch(topic: str):
        q = urllib.parse.urlencode({"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1,
                                    "format": "json", "titles": topic})
        page = next(iter(get_json(f"https://de.wikipedia.org/w/api.php?{q}")["query"]["pages"].values()))
        time.sleep(1)  # höflich: eine Anfrage pro Sekunde
        return {"title": page["title"], "text": page["extract"]} if page.get("extract") else None
    # je Artikel zwischengespeichert: neue Themen laden nur sich selbst nach
    articles = [cached(f"wikipedia/{topic}.json", lambda topic=topic: fetch(topic)) for topic in TOPICS]
    chunks = []
    for article in filter(None, articles):
        heading = "Einleitung"
        for part in re.split(r"\n(?==+ )", article["text"]):
            m = re.match(r"=+ (.+?) =+\n?", part)
            if m:
                heading, part = m.group(1).strip(), part[m.end():]
            if heading in SKIP:
                continue
            piece = ""
            for para in [p.strip() for p in part.split("\n") if p.strip()] + [""]:
                if para and len(piece) + len(para) < 1800:
                    piece = f"{piece}\n{para}".strip()
                    continue
                if len(piece) >= 400:
                    chunks.append({"title": article["title"], "heading": heading, "text": piece})
                piece = para
    return chunks


def wiki_source(chunk: dict) -> dict:
    return {"label": label(f"{chunk['title']}.md", None, chunk["heading"]), "text": chunk["text"]}


def rag_source(context: str) -> dict:
    """germanrag-Kontext „Titel\\n[\\n=== Abschnitt ===\\n]Text“ (Titel teils mit _, Kursiv als '') → Quelle mit Vivi-Label."""
    title, _, rest = context.partition("\n")
    rest = rest.lstrip("\n")
    m = re.match(r"=+ (.+?) =+\n?", rest)
    heading, text = (m.group(1).strip(), rest[m.end():]) if m else ("", rest)
    return {"label": label(f"{title.strip().replace('_', ' ')}.md", None, heading), "text": text.replace("''", "").strip()}


def numbered(sources: list[dict]) -> list[dict]:
    return [{"n": n, **s} for n, s in enumerate(sources, 1)]


def plan(count: int, rng: random.Random) -> list[dict]:
    """Aufgaben ohne API: {kind, question?, sources, history?, chunk?}. Etwa 20 % „nichts gefunden“, 10 % Rückfragen."""
    rows = germanrag()
    answerable = [r for r in rows if r["positive_ctx_idx"] != -1]
    unanswerable = [r for r in rows if r["positive_ctx_idx"] == -1]
    chunks = wikipedia()
    n_rag, n_rag_none = round(count * 0.4), round(count * 0.1)
    n_wiki_none, n_follow = round(count * 0.1), round(count * 0.1)
    n_wiki = count - n_rag - n_rag_none - n_wiki_none - n_follow
    tasks = [{"kind": "rag", "question": r["question"], "sources": [rag_source(c) for c in r["contexts"]]}
             for r in rng.sample(answerable, n_rag)]
    tasks += [{"kind": "rag_none", "question": r["question"], "sources": [rag_source(c) for c in r["contexts"]]}
              for r in rng.sample(unanswerable, n_rag_none)]
    for kind, n in (("wiki", n_wiki), ("wiki_none", n_wiki_none), ("wiki_follow", n_follow)):
        for chunk in rng.sample(chunks, n):
            others = [c for c in chunks if c["title"] != chunk["title"]]
            near = [c for c in chunks if c["title"] == chunk["title"] and c is not chunk]
            if kind == "wiki_none":  # nur fremde Artikel: dort steht die Antwort sicher nicht
                pick = rng.sample(others, SOURCES)
            else:  # wie bei der echten Suche: ähnliche Stellen aus demselben Artikel als Ablenker
                pick = [chunk] + rng.sample(near, min(2, len(near)))
                pick += rng.sample(others, SOURCES - len(pick))
                rng.shuffle(pick)
            tasks.append({"kind": kind, "chunk": chunk, "sources": [wiki_source(c) for c in pick]})
    rng.shuffle(tasks)
    return tasks


class KeyRejected(Exception):
    pass


def call(http: httpx.Client, lehrer: str, system: str, user: str, usage: list) -> str | None:
    """Ein Aufruf über OpenRouter beim fest gewählten Anbieter; None bei Fehler oder abgeschnittener Antwort."""
    model, provider, _ = LEHRER[lehrer]
    body = {"model": model, "max_tokens": 16000, "provider": {"order": [provider], "allow_fallbacks": False},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    for attempt in range(3):
        try:
            r = http.post(URL, json=body)
        except httpx.HTTPError as e:
            print(f"  Netzfehler: {e}", file=sys.stderr)
            continue
        if r.status_code in (401, 403):
            raise KeyRejected
        if r.status_code in (429, 500, 502, 503) and attempt < 2:
            time.sleep(10 * (attempt + 1))
            continue
        if r.status_code != 200:
            print(f"  Fehler {r.status_code}: {r.text[:200]}", file=sys.stderr)
            return None
        data = r.json()
        usage.append((data["usage"]["prompt_tokens"], data["usage"]["completion_tokens"]))
        choice = data["choices"][0]
        if choice.get("finish_reason") != "stop":
            print(f"  übersprungen ({choice.get('finish_reason')})", file=sys.stderr)
            return None
        return (choice["message"].get("content") or "").strip()
    return None


def check(answer: str, task: dict, n_sources: int) -> str | None:
    """Grund, warum die Musterantwort nicht ins Training darf, sonst None."""
    if task["kind"].endswith("_none"):
        return None if answer == NOTHING_FOUND else "hätte nur „nichts gefunden“ sein dürfen"
    if answer.startswith(NOTHING_FOUND):
        return "„nichts gefunden“, obwohl die Antwort in den Quellen steht"
    cited = {int(n) for n in re.findall(r"\[(\d+)\]", answer)}
    if not cited or not cited <= set(range(1, n_sources + 1)):
        return f"Belege fehlen oder ungültig: {sorted(cited)}"
    meta = r"(laut|gemäß|in) (der )?Quelle|die Quelle(n)? (beschreib|zeig|nenn|erwähn)|in deinen Unterlagen (wird|werden|steht|stehen)"
    if re.search(meta, answer, re.I):
        return "spricht über die Quellen statt über den Inhalt"
    if FOREIGN_SCRIPT.search(answer):
        return "fremde Schrift"
    words = len(answer.split())
    if not 8 <= words <= 320:
        return f"Länge {words} Wörter"
    if re.search(r"\(Interpretation:[^)]*\(", answer):
        return "runde Klammern in der Interpretation (die Oberfläche setzt sie dann nicht ab)"
    return None


def make(task: dict, http: httpx.Client, lehrer: str, usage: list) -> dict:
    history: list[dict] = []
    model = LEHRER[lehrer][0]
    if task["kind"].startswith("wiki"):
        text = call(http, lehrer, "Du schreibst Lernfragen für eine Lern-App.", ASK.format(**task["chunk"]), usage)
        m = re.search(r"FRAGE:\s*(.+)\n+RÜCKFRAGE:\s*(.+)", text or "")
        if not m:
            return {"meta": {"art": task["kind"], "lehrer": model}, "error": "Frage nicht erzeugt"}
        question = m.group(1).strip()
        if task["kind"] == "wiki_follow":
            history = [{"role": "user", "content": question}, {"role": "assistant", "content": ""}]
            question = m.group(2).strip()
    else:
        question = task["question"]
    sources = numbered(task["sources"])
    messages = build_messages(question, sources, history)
    if task["kind"].endswith("_none"):
        answer = NOTHING_FOUND
    else:
        answer = call(http, lehrer, TEACHER + messages[0]["content"], messages[1]["content"], usage)
        if answer is None:
            return {"meta": {"art": task["kind"], "frage": question, "lehrer": model}, "error": "keine Antwort"}
    example = {"messages": [*messages, {"role": "assistant", "content": answer}],
               "meta": {"art": task["kind"], "frage": question, "lehrer": model}}
    if reason := check(answer, task, len(sources)):
        return {**example, "error": reason}
    if not task["kind"].endswith("_none"):  # zweite Prüfung: trägt jede Quelle ihre Aussage?
        verdict = call(http, lehrer, CHECK, f"{messages[1]['content']}\n\nMusterantwort:\n{answer}", usage) or ""
        plain = verdict.replace("*", "")  # Lehrer setzen „URTEIL“ gern fett
        m = re.search(r"URTEIL\s*:?\s*(ok|fehler)", plain, re.I)
        if not m or m.group(1).lower() != "ok":
            reason = re.search(r"GRUND\s*:?\s*(.+)", plain)
            return {**example, "error": f"Prüfung: {reason.group(1).strip() if reason else 'kein Urteil'}", "pruefung": verdict}
    return example


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--anzahl", type=int, default=50)
    parser.add_argument("--lehrer", default="deepseek", choices=sorted(LEHRER))
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    if not (key := os.environ.get("LEHRER_API_KEY")):
        raise SystemExit("LEHRER_API_KEY fehlt (OpenRouter-Schlüssel in training/.env).")

    tasks = plan(args.anzahl, random.Random(args.seed))
    usage: list[tuple[int, int]] = []
    OUT.mkdir(parents=True, exist_ok=True)
    stem = OUT / f"stil-{args.lehrer}-{args.anzahl}"
    good_file, bad_file = stem.with_suffix(".jsonl"), Path(f"{stem}-abgelehnt.jsonl")
    good_file.write_text("")
    bad_file.write_text("")
    good: list[dict] = []
    bad: list[dict] = []
    # nur openrouter.ai, ohne Umgebungs-Proxies und Weiterleitungen
    with httpx.Client(headers={"Authorization": f"Bearer {key}"}, timeout=300, trust_env=False, follow_redirects=False) as http:
        try:
            with ThreadPoolExecutor(16) as pool:
                futures = [pool.submit(make, t, http, args.lehrer, usage) for t in tasks]
                for done, future in enumerate(as_completed(futures), 1):
                    r = future.result()
                    (bad if "error" in r else good).append(r)
                    with (bad_file if "error" in r else good_file).open("a") as f:  # laufend: ein Abbruch verliert nichts
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")
                    if done % 50 == 0:
                        print(f"  {done}/{len(tasks)}: {len(good)} gut, {len(bad)} abgelehnt", flush=True)
        except KeyRejected:
            raise SystemExit("OpenRouter lehnt den Schlüssel ab (LEHRER_API_KEY in training/.env prüfen).") from None

    inp, out = sum(u[0] for u in usage), sum(u[1] for u in usage)
    price_in, price_out = LEHRER[args.lehrer][2]
    print(f"{len(good)} Beispiele gut, {len(bad)} abgelehnt → {stem.relative_to(ROOT)}.jsonl")
    for reason in sorted({r["error"] for r in bad}):
        print(f"  abgelehnt: {sum(r['error'] == reason for r in bad)}× {reason}")
    print(f"Tokens: {inp:,} ein, {out:,} aus → etwa {(inp * price_in + out * price_out) / 1e6:.2f} $")


if __name__ == "__main__":
    main()
