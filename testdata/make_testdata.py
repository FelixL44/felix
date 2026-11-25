"""Erzeugt Beispiel-Unterlagen (selbst geschrieben, keine echten Uni-Dokumente) in allen unterstützten Formaten.

Aufruf (aus dem Projektordner):  uv run --project backend python testdata/make_testdata.py
Die Ordner unter testdata/ lassen sich als ganze Module in die App ziehen. Jede Seite/Folie enthält
eindeutige Fakten, damit questions.json prüfen kann, ob die Suche die richtige Stelle findet.
"""

import subprocess
import sys
import textwrap
from pathlib import Path

from docx import Document
from fpdf import FPDF
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation

PIAGET = [
    ("Jean Piaget (1896-1980): Einführung", [
        "Piaget begründete die genetische Epistemologie. Kinder sind für ihn aktive Konstrukteure ihres Wissens, "
        "nicht passive Empfänger.",
        "Wissen ist in Schemata organisiert. Neue Erfahrungen werden entweder in bestehende Schemata eingefügt "
        "(Assimilation) oder die Schemata werden an die Erfahrung angepasst (Akkommodation).",
        "Das Streben nach einem Gleichgewicht zwischen Assimilation und Akkommodation nennt Piaget Äquilibration. "
        "Sie ist der Motor der kognitiven Entwicklung.",
    ]),
    ("Sensumotorische Stufe (0-2 Jahre)", [
        "In den ersten beiden Lebensjahren erschließt sich der Säugling die Welt über Wahrnehmung und Bewegung. "
        "Piaget beschreibt sechs Unterstufen, darunter primäre, sekundäre und tertiäre Kreisreaktionen.",
        "Objektpermanenz, also das Wissen, dass Gegenstände weiter existieren, wenn man sie nicht sieht, entwickelt "
        "sich nach Piaget ab etwa acht Monaten. Typisch ist zwischen 8 und 12 Monaten der A-nicht-B-Fehler: Das Kind "
        "sucht ein Spielzeug am ersten Versteck A, obwohl es gesehen hat, wie es nach B gelegt wurde.",
        "Gegen Ende der Stufe tritt die verzögerte Nachahmung auf, ein Hinweis auf erste innere Repräsentationen.",
    ]),
    ("Präoperationale (2-7) und konkret-operationale Stufe (7-11)", [
        "Das präoperationale Denken ist egozentrisch. Im Drei-Berge-Versuch können Kinder unter sieben Jahren nicht "
        "angeben, wie eine Puppe auf der anderen Tischseite die Berglandschaft sieht.",
        "Typisch ist die Zentrierung auf ein einziges auffälliges Merkmal. Beim Umschüttversuch meinen Kinder, in dem "
        "hohen, schmalen Glas sei mehr Flüssigkeit, obwohl nur umgegossen wurde: Die Erhaltung der Menge fehlt noch.",
        "Im konkret-operationalen Stadium ab etwa sieben Jahren lösen Kinder Erhaltungsaufgaben, weil sie Operationen "
        "gedanklich umkehren können (Reversibilität). Sie beherrschen Klasseninklusion und Seriation.",
    ]),
    ("Formal-operationale Stufe und Kritik", [
        "Ab etwa elf bis zwölf Jahren denken Jugendliche hypothetisch-deduktiv. In der Pendelaufgabe von Inhelder und "
        "Piaget (1958) prüfen sie systematisch, ob Länge, Gewicht oder Auslenkung die Schwingungsdauer bestimmen.",
        "Kritik: Piaget hat die Fähigkeiten von Säuglingen unterschätzt. Renée Baillargeon (1987) zeigte mit dem "
        "Zugbrücken-Experiment, dass schon 3,5 bis 4,5 Monate alte Säuglinge erwarten, dass ein verdecktes Objekt "
        "weiter existiert.",
        "Neo-Piagetianer wie Robbie Case erklären Entwicklung über wachsende Arbeitsgedächtniskapazität. Zudem verläuft "
        "Entwicklung oft bereichsspezifisch statt in globalen Stufen.",
    ]),
]

BINDUNG_SLIDES = [
    ("Bindungstheorie nach John Bowlby", [
        "Bindung ist ein evolutionär angelegtes Verhaltenssystem mit Schutzfunktion",
        "Aus Erfahrungen entsteht ein inneres Arbeitsmodell (internal working model)",
        "Phasen: Vorphase (0-6 Wochen), entstehende Bindung (6 Wochen bis 8 Monate)",
        "Ausgeprägte Bindung (8 Monate bis 2 Jahre), reziproke Beziehung (ab 2 Jahren)",
    ]),
    ("Harlows Rhesusaffen (1958)", [
        "Affenbabys konnten zwischen einer Drahtmutter mit Milchflasche und einer Stoffmutter wählen",
        "Sie verbrachten die meiste Zeit bei der Stoffmutter: Kontaktkomfort ist wichtiger als Nahrung",
        "Damit war die Sekundärtrieb-Theorie der Bindung widerlegt",
    ]),
    ("Die Fremde Situation (Ainsworth et al., 1978)", [
        "Standardisiertes Laborverfahren für 12 bis 18 Monate alte Kinder",
        "Acht Episoden von je etwa drei Minuten mit zwei Trennungen von der Bezugsperson",
        "Entscheidend ist das Verhalten bei der Wiedervereinigung",
    ]),
    ("Bindungstypen", [
        "Typ A: unsicher-vermeidend (ca. 20 %)",
        "Typ B: sicher gebunden (ca. 65 %)",
        "Typ C: unsicher-ambivalent (ca. 10 bis 15 %)",
        "Typ D: desorganisiert/desorientiert, ergänzt von Main und Solomon (1990)",
    ]),
    ("Kulturvergleich", [
        "Bielefelder Längsschnitt (Grossmann und Grossmann): ca. 49 % unsicher-vermeidende Kinder",
        "In Sapporo (Japan) fanden sich mehr unsicher-ambivalente Kinder",
        "Feinfühligkeit der Mutter sagt sichere Bindung vorher (Ainsworth-Skala)",
    ]),
]

WYGOTSKI_MD = """# Lew Wygotski (1896-1934)

## Zone der proximalen Entwicklung

Die Zone der proximalen Entwicklung ist der Abstand zwischen dem, was ein Kind allein schafft, und dem, was es mit
Unterstützung einer kompetenteren Person erreicht. Unterricht sollte genau in dieser Zone ansetzen.

## Scaffolding

Der Begriff stammt von Wood, Bruner und Ross (1976). Erwachsene geben eine gerüstartige Hilfe, die schrittweise
zurückgenommen wird, sobald das Kind die Aufgabe selbst beherrscht (Fading).

## Sprache und Denken

Die Privatsprache, bei der Kinder beim Spielen laut mit sich selbst reden, ist für Wygotski ein Werkzeug der
Selbststeuerung. Sie wird später zur inneren Sprache. Piaget sah darin dagegen nur einen Ausdruck des Egozentrismus.

## Vergleich mit Piaget

Für Piaget geht Entwicklung dem Lernen voraus. Für Wygotski treibt Lernen in sozialer Interaktion die Entwicklung an.
Seine Perspektive heißt deshalb soziokulturell.
"""

ANOVA_SCAN = [
    ["Einfaktorielle Varianzanalyse (ANOVA)",
     "Die ANOVA vergleicht die Mittelwerte von mehr als zwei Gruppen in einem einzigen Test.",
     "Die Gesamtvarianz wird zerlegt in die Quadratsumme zwischen den Gruppen und die Quadratsumme innerhalb der Gruppen.",
     "Prüfgröße ist F = MQ zwischen geteilt durch MQ innerhalb.",
     "Voraussetzungen: Normalverteilung, Varianzhomogenität (Levene-Test) und unabhängige Beobachtungen."],
    ["Post-hoc-Tests und Effektgröße",
     "Ist F signifikant, zeigen Post-hoc-Tests, welche Gruppen sich unterscheiden, zum Beispiel der Tukey-HSD-Test.",
     "Bei vielen Einzelvergleichen schützt die Bonferroni-Korrektur: Alpha wird durch die Anzahl der Tests geteilt.",
     "Effektgröße ist Eta-Quadrat: Quadratsumme zwischen geteilt durch Quadratsumme gesamt.",
     "Konvention nach Cohen für Eta-Quadrat: 0,01 klein, 0,06 mittel, 0,14 groß."],
]

EFFEKT_DOCX = [
    ("Cohens d", "Cohens d ist die Mittelwertsdifferenz zweier Gruppen geteilt durch die gepoolte Standardabweichung. "
     "Als Faustregel gilt: 0,2 ist ein kleiner, 0,5 ein mittlerer und 0,8 ein großer Effekt."),
    ("Korrelation r als Effektgröße", "Auch der Korrelationskoeffizient r ist eine Effektgröße. Nach Cohen gilt "
     "r = 0,1 als klein, 0,3 als mittel und 0,5 als groß."),
    ("Teststärke (Power)", "Die Teststärke 1 - Beta ist die Wahrscheinlichkeit, einen tatsächlich vorhandenen Effekt "
     "zu entdecken. Üblich ist eine Power von 0,80. Sie hängt von Alpha, der Effektgröße und der Stichprobengröße ab. "
     "Eine a-priori-Poweranalyse, etwa mit G*Power, bestimmt die nötige Stichprobengröße vor der Studie."),
    ("Warum p-Werte nicht reichen", "Statistische Signifikanz ist nicht praktische Bedeutsamkeit. In sehr großen "
     "Stichproben werden auch winzige Effekte signifikant, deshalb gehört zu jedem Test eine Effektgröße."),
]

CONFORMITY = [
    ("Asch's line judgement studies", [
        "In Solomon Asch's studies (1951, 1956) participants compared the length of lines while six to eight "
        "confederates gave unanimous wrong answers on 12 of 18 critical trials.",
        "About 75 percent of participants conformed at least once. Across all critical trials the conformity rate "
        "was about 37 percent.",
        "When a single confederate dissented from the majority, conformity dropped to about 5 percent, showing the "
        "power of social support.",
    ]),
    ("Milgram's obedience experiments", [
        "Stanley Milgram (1963) recruited 40 men in New Haven. As the teacher, each participant was told to give "
        "increasingly strong electric shocks to a learner, up to 450 volts.",
        "26 of the 40 participants, that is 65 percent, continued to the maximum shock level.",
        "Obedience fell when the learner was physically close; in the touch-proximity condition it was 30 percent. "
        "Jerry Burger (2009) ran a partial replication that stopped at 150 volts and found similar rates.",
    ]),
    ("Minority influence", [
        "Moscovici, Lage and Naffrechoux (1969) showed participants blue slides. Two confederates consistently "
        "called them green.",
        "A consistent minority produced green answers on about 8 percent of trials; an inconsistent minority "
        "on only about 1 percent.",
        "According to Moscovici's conversion theory, majorities produce public compliance, whereas minorities "
        "produce private acceptance.",
    ]),
]

FESTINGER_HTML = """<!doctype html>
<html lang="de"><head><meta charset="utf-8"><title>Kognitive Dissonanz</title></head>
<body>
<h1>Kognitive Dissonanz</h1>
<p>Leon Festinger (1957) beschreibt kognitive Dissonanz als unangenehmen Spannungszustand, der entsteht, wenn
Einstellungen und Verhalten nicht zusammenpassen.</p>
<h2>Festinger und Carlsmith (1959)</h2>
<p>Versuchspersonen erledigten eine langweilige Aufgabe (Spulen drehen) und sollten danach der nächsten Person
erzählen, sie sei spannend. Dafür erhielten sie entweder 1 Dollar oder 20 Dollar. Die 1-Dollar-Gruppe bewertete die
Aufgabe anschließend als interessanter, weil die geringe Bezahlung die Lüge nicht rechtfertigte
(unzureichende Rechtfertigung).</p>
<h2>Reduktion von Dissonanz</h2>
<p>Dissonanz lässt sich durch Einstellungsänderung, durch Hinzufügen konsonanter Kognitionen oder durch Abwertung
der dissonanten Information verringern.</p>
<h2>Kritik</h2>
<p>Daryl Bem (1967) erklärte die Befunde mit seiner Selbstwahrnehmungstheorie ohne inneren Spannungszustand.</p>
</body></html>
"""

ZIMBARDO_TXT = """Mitschrift Sozialpsychologie, Sitzung 7

Stanford-Prison-Experiment (Zimbardo, 1971)
24 männliche Studenten wurden zufällig als Wärter oder Gefangene eingeteilt. Geplant waren 14 Tage,
nach 6 Tagen wurde das Experiment abgebrochen. Christina Maslach überzeugte Zimbardo vom Abbruch.

Kritik
Thibault Le Texier (2019) zeigte anhand von Archivmaterial, dass die Wärter Anweisungen erhielten
(Demand-Effekte). Die BBC Prison Study von Reicher und Haslam (2006) kam zu anderen Ergebnissen.
"""

# Vorlesungsaufnahme: bewusst vor allem Dinge, die nicht auf den Folien (VL03_Bindung.pptx) stehen
AUFNAHME = """Guten Morgen zusammen. Heute geht es noch einmal um die Fremde Situation. Das steht nicht alles auf den Folien,
also schreiben Sie bitte mit.
In der Baltimore-Studie wurden sechsundzwanzig Familien das ganze erste Lebensjahr hindurch zu Hause beobachtet, insgesamt
etwa zweiundsiebzig Stunden pro Familie. Das ist prüfungsrelevant: Die Feinfühligkeit der Mutter im ersten Jahr sagte die
spätere Bindungsqualität in der Fremden Situation vorher.
Unsicher-vermeidende Kinder ignorieren die Mutter bei der Rückkehr. Interessant ist, dass ihr Cortisolspiegel trotzdem
steigt, und zwar oft stärker als bei sicher gebundenen Kindern. Sie sind also gestresst, zeigen es aber nicht.
Desorganisierte Kinder erstarren zum Beispiel mitten in der Bewegung oder laufen auf die Mutter zu und drehen dann ab.
Häufig findet man das bei Kindern, deren Eltern selbst ein unverarbeitetes Trauma haben.
Für die Klausur merken Sie sich bitte: Bindungsqualität ist kein Temperamentsmerkmal des Kindes. Dasselbe Kind kann zur
Mutter sicher und zum Vater unsicher gebunden sein.
Zum Schluss noch die Weitergabe über Generationen. Mit dem Adult Attachment Interview erfasst man die
Bindungsrepräsentation der Eltern. In der Metaanalyse von van IJzendoorn aus dem Jahr neunzehnhundertfünfundneunzig
stimmte sie in rund fünfundsiebzig Prozent der Fälle mit der Bindung des Kindes überein. Wie diese Weitergabe genau
funktioniert, ist bis heute nicht geklärt, man spricht von der Transmissionslücke.
Nächste Woche geht es um Bindung im Erwachsenenalter. Bis dann!
"""

TAFELBILD = [
    "Bystander-Effekt",
    "Darley & Latané (1968)",
    "Je mehr Zuschauer, desto seltener Hilfe",
    "Ursache: Verantwortungsdiffusion",
    "Fall Kitty Genovese, New York 1964",
]


def _latin1(text: str) -> str:
    """fpdf2-Standardschriften können nur Latin-1."""
    return text.translate(str.maketrans({"–": "-", "„": '"', "“": '"', "’": "'"})).encode("latin-1", "replace").decode("latin-1")


def text_pdf(path: Path, pages: list[tuple[str, list[str]]]) -> None:
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(False)
    for title, paragraphs in pages:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 16)
        pdf.multi_cell(0, 8, _latin1(title), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)
        pdf.set_font("Helvetica", size=11)
        for p in paragraphs:
            pdf.multi_cell(0, 6, _latin1(p), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)
    pdf.output(str(path))


def _font(size: int):
    # Pillows eingebaute Schrift hat keine Umlaute; Systemschrift von macOS bzw. Windows nehmen
    for path in ("/System/Library/Fonts/Supplemental/Arial.ttf", "C:/Windows/Fonts/arial.ttf"):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    sys.exit("Keine Schrift mit Umlauten gefunden (Arial).")


def text_image(lines: list[str], size=(1240, 1754), font_size=36, width=55) -> Image.Image:
    img = Image.new("L", size, 255)
    draw = ImageDraw.Draw(img)
    font = _font(font_size)
    y = 120
    for i, line in enumerate(lines):
        for wrapped in textwrap.wrap(line, width) or [""]:
            draw.text((100, y), wrapped, fill=0, font=font)
            y += int(font_size * 1.5)
        y += font_size if i == 0 else font_size // 2
    return img


def scan_pdf(path: Path, pages: list[list[str]]) -> None:
    """PDF ohne Textebene, wie ein eingescanntes Skript: nur per OCR durchsuchbar."""
    images = [text_image(p) for p in pages]
    images[0].save(path, save_all=True, append_images=images[1:], resolution=150)


def pptx(path: Path, title: str, subtitle: str, slides: list[tuple[str, list[str]]]) -> None:
    prs = Presentation()
    first = prs.slides.add_slide(prs.slide_layouts[0])
    first.shapes.title.text = title
    first.placeholders[1].text = subtitle
    for heading, bullets in slides:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = heading
        body = slide.placeholders[1].text_frame
        body.text = bullets[0]
        for b in bullets[1:]:
            body.add_paragraph().text = b
    prs.save(path)


def docx(path: Path, title: str, sections: list[tuple[str, str]]) -> None:
    doc = Document()
    doc.add_heading(title, level=1)
    for heading, text in sections:
        doc.add_heading(heading, level=2)
        doc.add_paragraph(text)
    doc.save(path)


def xlsx(path: Path) -> None:
    wb = Workbook()
    raw = wb.active
    raw.title = "Rohdaten"
    raw.append(["VP", "Gruppe", "Reaktionszeit_ms"])
    for vp, (group, rt) in enumerate([(1, 512), (2, 455), (3, 498), (1, 530), (2, 441), (3, 507)], start=1):
        raw.append([vp, group, rt])
    codes = wb.create_sheet("Codebuch")
    codes.append(["Variable", "Bedeutung"])
    codes.append(["VP", "Versuchspersonennummer"])
    codes.append(["Gruppe", "1 = Kontrollgruppe, 2 = Koffein, 3 = Placebo"])
    codes.append(["Reaktionszeit_ms", "Mittlere Reaktionszeit im Stroop-Test in Millisekunden"])
    wb.save(path)


def recording(path: Path, text: str) -> None:
    """Vorlesungsaufnahme per macOS-Sprachausgabe (Stimme Anna); anderswo wird die eingecheckte Datei behalten."""
    if sys.platform != "darwin":
        print(f"Übersprungen (nur macOS): {path.name}")
        return
    subprocess.run(["say", "-v", "Anna", "-r", "160", "-o", str(path), "--data-format=aac", " ".join(text.split())], check=True)


def build(out: Path) -> None:
    ent, stat, soz = out / "Entwicklungspsychologie", out / "Statistik II", out / "Sozialpsychologie"
    for d in [ent / "Vorlesungsfolien", ent / "Vorlesungsaufnahmen", ent / "Paper", ent / "Notizen", stat / "Vorlesungsfolien", stat / "Notizen",
              stat / "Paper", soz / "Paper", soz / "Notizen"]:
        d.mkdir(parents=True, exist_ok=True)

    pptx(ent / "Vorlesungsfolien/VL03_Bindung.pptx", "Vorlesung 3: Bindung", "Entwicklungspsychologie, WiSe 2026/27",
         BINDUNG_SLIDES)
    text_pdf(ent / "Paper/Skript_Piaget.pdf", PIAGET)
    (ent / "Notizen/Wygotski.md").write_text(WYGOTSKI_MD, encoding="utf-8")
    recording(ent / "Vorlesungsaufnahmen/VL04_Fremde_Situation.m4a", AUFNAHME)

    scan_pdf(stat / "Vorlesungsfolien/VL05_Varianzanalyse_Scan.pdf", ANOVA_SCAN)
    docx(stat / "Notizen/Effektstaerken.docx", "Effektstärken: Lernzettel", EFFEKT_DOCX)
    xlsx(stat / "Paper/Uebungsdaten.xlsx")
    (stat / "Paper/rohdaten.sav").write_bytes(b"$FL2@(#) SPSS DATA FILE (Testdatei, nicht durchsuchbar)")

    text_pdf(soz / "Paper/Conformity_Review.pdf", CONFORMITY)
    (soz / "Paper/Festinger_Dissonanz.html").write_text(FESTINGER_HTML, encoding="utf-8")
    # bewusst Windows-Kodierung: prüft, dass ältere Textdateien mit Umlauten lesbar bleiben
    (soz / "Notizen/Mitschrift_Zimbardo.txt").write_bytes(ZIMBARDO_TXT.encode("cp1252"))
    text_image(TAFELBILD, size=(1600, 900), font_size=56, width=40).save(soz / "Notizen/Tafelbild_Bystander.png")


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent
    build(target)
    print(f"Testdaten erzeugt in {target}")
