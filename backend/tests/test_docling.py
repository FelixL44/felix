"""Echte Indexierung der Testdaten mit Docling (langsam: lädt die Lesemodelle).

Schnelllauf ohne diese Tests: uv run pytest -m "not slow"
"""

import sys
from pathlib import Path

import pytest
from PIL import Image

import make_testdata
from studirag.indexing import WHISPER, models_dir


def _whisper_ready() -> bool:
    from faster_whisper import download_model

    try:
        download_model(WHISPER, local_files_only=True)
        return True
    except Exception:
        return False


pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(not models_dir().exists() or not _whisper_ready(), reason="Lese-/Sprachmodelle fehlen: uv run studirag --setup"),
]


@pytest.fixture
def indexed(client, tmp_path):
    """Lädt alle Testdaten als Module hoch (wie ein Ordner-Drop) und indexiert sie."""
    src = tmp_path / "testdata"
    make_testdata.build(src)
    paths = [p for p in sorted(src.rglob("*")) if p.is_file()]
    r = client.post(
        "/api/files",
        data={"paths": [str(p.relative_to(src)) for p in paths]},
        files=[("files", ("x", p.read_bytes())) for p in paths],
    )
    assert r.status_code == 200, r.text
    client.app.state.indexer.drain()
    files = {f["name"]: f for f in client.get("/api/tree").json()["files"]}
    rows = client.app.state.index._table().to_arrow().to_pylist()
    return client, files, rows


def chunk_with(rows, files, name, phrase):
    """(Seite, Überschrift) des Chunks, der phrase enthält."""
    hits = [(r["page"], r["heading"]) for r in rows if r["file_id"] == files[name]["id"] and phrase in r["text"]]
    assert hits, f"„{phrase}“ nicht in {name} gefunden"
    return hits[0]


def test_all_formats_are_indexed_with_pages(indexed):
    client, files, rows = indexed
    assert {n: f["status"] for n, f in files.items() if f["status"] != "done"} == {"rohdaten.sav": "unsupported"}

    # (Datei, Textstelle, erwartete Seite/Folie; None = Format ohne Seiten)
    expected = [
        ("Skript_Piaget.pdf", "A-nicht-B-Fehler", 2),
        ("Skript_Piaget.pdf", "Baillargeon", 4),
        ("VL03_Bindung.pptx", "Acht Episoden", 4),
        ("VL03_Bindung.pptx", "Sapporo", 6),
        ("VL05_Varianzanalyse_Scan.pdf", "Tukey", 2),  # nur per OCR lesbar
        ("VL05_Varianzanalyse_Scan.pdf", "Levene", 1),
        ("Tafelbild_Bystander.png", "Verantwortungsdiffusion", 1),
        ("Conformity_Review.pdf", "65 percent", 2),
        ("Uebungsdaten.xlsx", "Koffein", 2),  # zweites Tabellenblatt
        ("Effektstaerken.docx", "0,80", None),
        ("Wygotski.md", "Wood, Bruner und Ross", None),
        ("Festinger_Dissonanz.html", "1 Dollar", None),
        ("Mitschrift_Zimbardo.txt", "Maslach", None),
    ]
    if sys.platform == "darwin":  # Aufnahme erzeugt make_testdata nur mit der macOS-Sprachausgabe; „Seite“ = Minute + 1
        expected += [("VL04_Fremde_Situation.m4a", "26 Familien", 1), ("VL04_Fremde_Situation.m4a", "Transmissionslücke", 2)]
    for name, phrase, page in expected:
        assert chunk_with(rows, files, name, phrase)[0] == page, (name, phrase)

    assert chunk_with(rows, files, "Effektstaerken.docx", "G*Power")[1] == "Effektstärken: Lernzettel › Teststärke (Power)"
    assert chunk_with(rows, files, "Mitschrift_Zimbardo.txt", "männliche")  # Windows-Kodierung richtig gelesen
    assert chunk_with(rows, files, "Tafelbild_Bystander.png", "Latané")  # OCR mit Akzent


def test_pages_endpoint_shows_text_per_slide(indexed):
    client, files, _ = indexed
    pages = client.get(f"/api/files/{files['VL03_Bindung.pptx']['id']}/pages").json()
    assert [p["page"] for p in pages] == [1, 2, 3, 4, 5, 6]
    assert "Fremde Situation" in pages[3]["text"]
    whole = client.get(f"/api/files/{files['Effektstaerken.docx']['id']}/pages").json()
    assert len(whole) == 1 and whole[0]["page"] is None and "Cohens d" in whole[0]["text"]


def test_identical_content_is_parsed_only_once(indexed, monkeypatch):
    client, files, _ = indexed
    from studirag import indexing

    cache_files = set(client.app.state.cache_dir.iterdir())
    module = next(f for f in client.get("/api/tree").json()["folders"] if f["name"] == "Statistik II")
    src = next(Path(client.app.state.modules_dir).rglob("Effektstaerken.docx"))
    client.post("/api/files", data={"folder_id": module["id"], "paths": ["Kopie.docx"]}, files=[("files", ("x", src.read_bytes()))])
    monkeypatch.setattr(indexing, "_convert", lambda *a: pytest.fail("Kopie hätte aus dem Cache kommen sollen"))
    client.app.state.indexer.drain()
    assert set(client.app.state.cache_dir.iterdir()) == cache_files


def upload_one(client, name, data):
    mid = client.post("/api/folders", json={"name": "Extra"}).json()["id"]
    client.post("/api/files", data={"folder_id": mid, "paths": [name]}, files=[("files", ("x", data))])
    client.app.state.indexer.drain()
    return next(f for f in client.get("/api/tree").json()["files"] if f["name"] == name)


def test_image_without_text_reports_it(client, tmp_path):
    blank = tmp_path / "leer.png"
    Image.new("L", (400, 300), 255).save(blank)
    f = upload_one(client, "leer.png", blank.read_bytes())
    assert f["status"] == "error" and "Kein Text" in f["error"]


def test_old_word_file_without_libreoffice_gives_hint(client, monkeypatch):
    import docling.backend.docx.drawingml.utils as lo

    monkeypatch.setattr(lo, "get_libreoffice_cmd", lambda *a, **k: None)
    f = upload_one(client, "alt.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(512))
    assert f["status"] == "error" and "LibreOffice" in f["error"]


def test_old_word_file_is_converted_with_libreoffice(client, tmp_path, monkeypatch):
    """LibreOffice ist auf dem Entwicklungsrechner nicht installiert: ein Ersatz-soffice liefert eine fertige .docx."""
    make_testdata.docx(tmp_path / "ergebnis.docx", "Umgewandelt", [("Abschnitt", "Text aus einer alten Word-Datei")])
    fake = tmp_path / "soffice"
    fake.write_text(
        f"#!{sys.executable}\n"
        "import pathlib, shutil, sys\n"
        "args = sys.argv[1:]\n"
        "out = pathlib.Path(args[args.index('--outdir') + 1])\n"
        f"shutil.copy({str(tmp_path / 'ergebnis.docx')!r}, out / (pathlib.Path(args[-1]).stem + '.docx'))\n"
    )
    fake.chmod(0o755)
    monkeypatch.setenv("DOCLING_LIBREOFFICE_CMD", str(fake))
    f = upload_one(client, "alt.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(512))
    assert f["status"] == "done", f["error"]
    rows = client.app.state.index._table().to_arrow().to_pylist()
    assert any("alten Word-Datei" in r["text"] for r in rows if r["file_id"] == f["id"])


@pytest.fixture
def without_docling_parse(monkeypatch):
    """Wie auf dem Intel-Mac: docling-parse fehlt (pyproject, override-dependencies), Docling liest PDFs mit pypdfium2."""
    import importlib.util

    from studirag import indexing

    find_spec = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a, **kw: None if name == "docling_parse" else find_spec(name, *a, **kw))
    monkeypatch.setattr(indexing, "_tools", None)
    yield
    indexing._tools = None  # nächster Test baut den Konverter wieder mit docling-parse


def test_pdfs_without_docling_parse_like_on_intel(without_docling_parse, client, tmp_path):
    from docling.backend.pypdfium2_backend import PyPdfiumDocumentBackend
    from docling.datamodel.base_models import InputFormat

    from studirag import indexing

    src = tmp_path / "testdata"
    make_testdata.build(src)
    paths = [p for p in sorted(src.rglob("*")) if p.suffix in (".pdf", ".png")]
    r = client.post("/api/files", data={"paths": [str(p.relative_to(src)) for p in paths]},
                    files=[("files", ("x", p.read_bytes())) for p in paths])
    assert r.status_code == 200, r.text
    client.app.state.indexer.drain()
    assert indexing._load_tools()[0].format_to_options[InputFormat.PDF].backend is PyPdfiumDocumentBackend
    files = {f["name"]: f for f in client.get("/api/tree").json()["files"]}
    assert {f["status"] for f in files.values()} == {"done"}
    rows = client.app.state.index._table().to_arrow().to_pylist()
    for name, phrase, page in [("Skript_Piaget.pdf", "A-nicht-B-Fehler", 2), ("Skript_Piaget.pdf", "Baillargeon", 4),
                               ("VL05_Varianzanalyse_Scan.pdf", "Tukey", 2), ("Conformity_Review.pdf", "65 percent", 2),
                               ("Tafelbild_Bystander.png", "Verantwortungsdiffusion", 1)]:
        assert chunk_with(rows, files, name, phrase)[0] == page, (name, phrase)
