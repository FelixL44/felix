---
license: cc-by-sa-4.0
language:
- de
pretty_name: Vivi German Study-Assistant RAG (grounded answers with citations)
size_categories:
- 1K<n<10K
task_categories:
- question-answering
- text-generation
tags:
- rag
- retrieval-augmented-generation
- citations
- grounded-generation
- german
- psychology
- education
- synthetic
- distillation
configs:
- config_name: default
  data_files:
  - split: train
    path: train.jsonl
  - split: test
    path: test.jsonl
---

# Vivi German Study-Assistant RAG

**{N_TOTAL} German chat examples** that teach a small language model to answer study questions **from numbered sources only**: explaining like a good tutor, citing every statement as `[n]`, marking its own inferences as `(Interpretation: …)`, and saying *„Dazu habe ich in deinen Unterlagen nichts gefunden.“* when the sources do not contain the answer.

It was built to fine-tune the local model behind [Vivi](https://felixlick.me), a study assistant that runs entirely on a student's laptop. Each example uses the exact prompt format Vivi sends at runtime.

> **Kurzfassung (Deutsch):** {N_TOTAL} deutsche Chat-Beispiele für einen lokalen Lernassistenten. Das Modell bekommt nummerierte Textstellen und eine Frage und antwortet in ganzen Sätzen wie eine gute Tutorin: jede Aussage mit Beleg `[n]`, eigene Schlussfolgerungen als „(Interpretation: …)“ markiert, und „Dazu habe ich in deinen Unterlagen nichts gefunden.“, wenn die Quellen die Frage nicht beantworten. Psychologie-Themen aus der deutschen Wikipedia, dazu allgemeine Fragen aus *germanrag*. Lizenz CC BY-SA 4.0.

## What's in an example

Each line of `train.jsonl` / `test.jsonl` is one conversation in the common chat format:

```json
{
  "messages": [
    {"role": "system", "content": "Du bist ein Lernassistent für eine Studentin. … Regeln: …"},
    {"role": "user", "content": "Quellen:\n\n[1] Prokrastination.md, Abschnitt „Abgrenzung zum Trödeln“\n…\n\nFrage: …\n\nAntworte auf Deutsch."},
    {"role": "assistant", "content": "Erfolgreiches Arbeiten kurz vor der Frist zählt nicht als Prokrastination, weil … [5]. …"}
  ],
  "meta": {"art": "wiki", "frage": "…", "lehrer": "deepseek/deepseek-v4.1-flash"}
}
```

| `meta.art` | Meaning | Share |
|---|---|---|
| `rag` | general German question (germanrag), answer is in the sources, with distractor passages | {P_RAG} |
| `wiki` | psychology study question (German Wikipedia), answer in the sources, distractors from the same and other articles | {P_WIKI} |
| `wiki_follow` | follow-up question; the prompt contains „Vorige Frage: …“ | {P_FOLLOW} |
| `rag_none`, `wiki_none` | the sources do **not** answer the question → the answer is exactly the "nothing found" sentence | {P_NONE} |

Answers have a median of {W_MEDIAN} words ({W_LOW}–{W_HIGH} for 80% of them; simple factual questions are shorter). {P_CITED} of their sentences carry a citation `[n]` or are a marked interpretation; {P_INTERP} of the answers contain one `(Interpretation: …)`.

## How it was made

1. **Questions and sources**
   - *General:* question and passages from [DiscoResearch/germanrag](https://huggingface.co/datasets/DiscoResearch/germanrag) (CC BY 4.0), including its unanswerable cases.
   - *Psychology:* 70 articles of the German Wikipedia (CC BY-SA 4.0, retrieved December 2026), split into sections of up to ~1,800 characters. The teacher model wrote a student-style question and a follow-up per section; 4 further sections serve as distractors. Topics that appear in Vivi's evaluation questions were excluded (see below).
2. **Model answers** were written by **DeepSeek V4.1 Flash** (MIT-licensed weights; DeepSeek's terms explicitly allow using outputs to train other models), served by DeepInfra via OpenRouter, under Vivi's system prompt plus extra style rules.
3. **Two quality gates.** Automatic checks (valid citation numbers, no meta-talk like "laut Quelle 2", no foreign script, length, exact "nothing found" sentence) and a second model pass that checked sentence by sentence whether the cited source supports each statement and whether each interpretation follows from the sources. About {P_REJECTED} of all generated answers were discarded.
4. **Leakage filter:** examples mentioning topics of Vivi's evaluation set (e.g. Piaget, Milgram, Asch, Ebbinghaus, Maslow, Kohlberg) were removed, so the fine-tune can be measured fairly.
5. **Split:** {N_TRAIN} train / {N_TEST} test, split by question (no question in both).

No personal data and no private documents were used at any point. The generation script is `training/trainingsdaten_stil.py` in the Vivi repository.

## Intended use

- Supervised fine-tuning (e.g. LoRA) of small instruction models for **German grounded answering with citations**.
- Evaluating whether a model stays within its sources, cites correctly, and refuses when the sources are silent.

## Limitations

- **Synthetic answers.** All answers come from one teacher model. They inherit its style and occasional errors; the second check was done by the same model and is not a substitute for human review. No human read all examples.
- **Wikipedia as source.** Psychology content reflects German Wikipedia as of December 2026, not textbooks or peer-reviewed literature.
- **Format-specific.** The system prompt and the "nothing found" sentence are Vivi's. Other applications should adapt them or retrain.
- **Interpretations are inferences.** They are restricted to conclusions drawn from the sources, but a fine-tuned model may produce plausible-sounding interpretations that are wrong. Measure before deploying.

## License and attribution

The dataset is licensed **CC BY-SA 4.0**, because it contains text from the German Wikipedia (share-alike).

- German Wikipedia, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The authors are listed in each article's version history (`https://de.wikipedia.org/w/index.php?title=<Titel>&action=history`). Articles used: Achtsamkeit, Ankereffekt, Arbeitsgedächtnis, Attributionsfehler, Attributionstheorien, Aufmerksamkeit, Bestätigungsfehler, Big Five (Psychologie), Burn-out, Circadiane Rhythmik, Depression, Differentielle und Persönlichkeitspsychologie, Dunning-Kruger-Effekt, Einsamkeit, Emotion, Emotionsregulation, Empathie, Episodisches Gedächtnis, Erlernte Hilflosigkeit, Exekutive Funktionen, Flow (Psychologie), Framing-Effekt, Gedächtnis, Generalisierte Angststörung, Glück, Grundgefühl, Gruppendenken, Gruppenpolarisierung, Halo-Effekt, Infantile Amnesie, Kognitive Verhaltenstherapie, Kognitive Verzerrung, Kontakthypothese, Kontrollüberzeugung, Kreativität, Leistungsmotivation, Lernstrategie, Mere-Exposure-Effekt, Metakognition, Motivation, Narzissmus, Neuronale Plastizität, Optimismus, Panikstörung, Placebo, Posttraumatische Belastungsstörung, Priming (Psychologie), Problemlösen, Prokrastination, Prosoziales Verhalten, Psychopathie, Repräsentativitätsheuristik, Resilienz (Psychologie), Rosenthal-Effekt, Rückschaufehler, Schlaf, Selbstbestimmungstheorie, Selbsterfüllende Prophezeiung, Selbstkonzept, Selbstwert, Selbstwirksamkeitserwartung, Spiegelneuron, Spracherwerb, Stress, Temperament, Theorie der sozialen Identität, Theory of Mind, Verfügbarkeitsheuristik, Vorurteil, Zwangsstörung.
- [DiscoResearch/germanrag](https://huggingface.co/datasets/DiscoResearch/germanrag), CC BY 4.0.
- Model answers generated with DeepSeek V4.1 Flash ([deepseek-ai](https://huggingface.co/deepseek-ai), MIT).

## Citation

```bibtex
@misc{vivi_rag_de_2026,
  title  = {Vivi German Study-Assistant RAG},
  author = {Lick, Félix},
  year   = {2026},
  url    = {https://huggingface.co/datasets/ElFeliz/vivi-rag-de}
}
```
