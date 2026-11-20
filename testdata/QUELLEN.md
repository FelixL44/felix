# Quellen der Testdaten

Alle Dateien außer den vier Papern unten erzeugt `make_testdata.py` (selbst geschriebene Beispieltexte).

Die vier Paper stammen aus PLOS ONE und stehen unter der Lizenz
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Sie wurden unverändert heruntergeladen
und nur umbenannt.

| Datei | Quelle |
|---|---|
| `Entwicklungspsychologie/Paper/Leyh_2016_Attachment_EEG.pdf` | Leyh, R., Heinisch, C., Behringer, J., Reiner, I., & Spangler, G. (2016). Maternal Attachment Representation and Neurophysiological Processing during the Perception of Infants' Emotional Expressions. *PLOS ONE*, 11(2), e0147294. https://doi.org/10.1371/journal.pone.0147294 |
| `Statistik II/Paper/Schneck_2023_Statistical_Power.pdf` | Schneck, A. (2023). Are most published research findings false? Trends in statistical power, publication selection bias, and the false discovery rate in psychology (1975–2017). *PLOS ONE*, 18(10), e0292717. https://doi.org/10.1371/journal.pone.0292717 |
| `Sozialpsychologie/Paper/Salti_2014_Dissonance_Memory.pdf` | Salti, M., El Karoui, I., Maillet, M., & Naccache, L. (2014). Cognitive Dissonance Resolution Is Related to Episodic Memory. *PLOS ONE*, 9(9), e108579. https://doi.org/10.1371/journal.pone.0108579 |
| `Sozialpsychologie/Paper/Mallinson_2018_Social_Conformity.pdf` | Mallinson, D. J., & Hatemi, P. K. (2018). The effects of information and social conformity on opinion change. *PLOS ONE*, 13(5), e0196600. https://doi.org/10.1371/journal.pone.0196600 |

Außerdem ein Lehrbuch zum Test mit realistischer Größe (755 Seiten). Laut Impressum der heruntergeladenen
Ausgabe (©2026 Rice University) steht es unter [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/),
nicht mehr unter CC BY. Für diesen nicht-kommerziellen, lokalen Test ist das erlaubt; es wird nicht mit der App ausgeliefert.

| Datei | Quelle |
|---|---|
| `Einführung Psychologie/Lehrbuch/OpenStax_Psychology_2e.pdf` | Spielman, R. M., Jenkins, W. J., & Lovett, M. D. *Psychology 2e*. OpenStax, Rice University. https://openstax.org/details/books/psychology-2e (PDF: assets.openstax.org/…/Psychology2e_WEB.pdf, unverändert) |

## Jura

`Jura/Gesetze/Kaufrecht.md` und `Jura/Gesetze/Mietrecht.md` erzeugt `make_jura.py` aus dem BGB als XML von
[gesetze-im-internet.de](https://www.gesetze-im-internet.de/bgb/) (Bundesministerium der Justiz). Laut
[Hinweisen](https://www.gesetze-im-internet.de/hinweise.html) frei nutzbar und weitergebbar; nicht die amtliche Fassung
(die steht im Bundesgesetzblatt). Der Stand steht im Kopf jeder Datei.

Die Jura-Testfragen (`questions_jura.json`, nicht eingecheckt) stammen aus dem Evaluationsteil von **GerLayQA**:
Büttner, M., & Habernal, I. (2024). Answering legal questions from laymen in German civil law system. *EACL 2024*.
https://aclanthology.org/2024.eacl-long.122 · Daten: https://github.com/trusthlt/eacl24-german-legal-questions
(Commit `cbc4659`). Code unter Apache-2.0, die Daten laut README nur für nichtkommerzielle, wissenschaftliche Zwecke;
deshalb erzeugt `make_jura.py` die Datei lokal, statt sie mitzuliefern.
