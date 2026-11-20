"""Notebooks bündeln vorhandene Dateien, Notizen und Chats innerhalb eines Moduls."""

import sqlite3
from io import BytesIO
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from pydantic import BaseModel, Field

from .api import store
from .storage import INBOX, Conflict, NotFound, Store, UserError, clean_name

router = APIRouter(prefix="/api/notebooks")
FileId = Annotated[int, Field(strict=True, gt=0)]


class NotebookIn(BaseModel):
    module_id: FileId
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)


class NotebookPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    archived: bool | None = None


class SourcesIn(BaseModel):
    file_ids: list[FileId] = Field(min_length=1, max_length=1000)


class SourcePatch(BaseModel):
    included: bool


class TextIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=2_000_000)


class NoteIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str | None = Field(default=None, max_length=2_000_000)


def notebook(s: Store, notebook_id: int, *, writable: bool = False) -> dict:
    row = s.conn.execute("SELECT * FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
    if row is None:
        raise NotFound("Notebook nicht gefunden.")
    if writable and row["archived"]:
        raise Conflict("Dieses Notebook ist archiviert. Bitte zuerst wiederherstellen.")
    return {**dict(row), "archived": bool(row["archived"])}


def source_ids(s: Store, notebook_id: int) -> list[int]:
    book = notebook(s, notebook_id)
    allowed = set(s.file_ids_under(book["module_id"]))
    # Neue Notizen haben status='done', vor ihrem ersten Einlesen aber noch keinen Index-Hash.
    return [r[0] for r in s.conn.execute(
        "SELECT n.file_id FROM notebook_files n JOIN files f ON f.id = n.file_id "
        "WHERE n.notebook_id = ? AND n.included = 1 AND f.status = 'done' AND f.sha256 IS NOT NULL ORDER BY n.file_id", (notebook_id,),
    ) if r[0] in allowed]


def link(s: Store, book: dict, file_id: int, role: str = "source") -> None:
    notebook(s, book["id"], writable=True)  # Der Abruf einer Quelle kann länger dauern als ein Archivieren/Löschen.
    file, _ = s.file(file_id)
    if s.module_of(file["folder_id"]) != book["module_id"]:
        raise UserError("Die Quelle muss im selben Modul wie das Notebook liegen.")
    s.conn.execute(
        "INSERT OR IGNORE INTO notebook_files (notebook_id, file_id, role) VALUES (?, ?, ?)", (book["id"], file_id, role),
    )


@router.get("")
def list_notebooks(module_id: int | None = None, s: Store = Depends(store)):
    return [{**dict(r), "archived": bool(r["archived"])} for r in s.conn.execute(
        "SELECT n.*, COUNT(CASE WHEN f.role = 'source' THEN 1 END) AS source_count, "
        "COUNT(CASE WHEN f.role = 'note' THEN 1 END) AS note_count FROM notebooks n "
        "LEFT JOIN notebook_files f ON f.notebook_id = n.id WHERE (? IS NULL OR n.module_id = ?) "
        "GROUP BY n.id ORDER BY n.archived, n.name COLLATE NOCASE, n.id", (module_id, module_id),
    )]


@router.post("")
def create(body: NotebookIn, s: Store = Depends(store)):
    module = s.folder(body.module_id)
    if module["parent_id"] is not None or module["name"].casefold() == INBOX.casefold():
        raise UserError("Bitte für das Notebook ein Modul wählen.")
    try:
        name = clean_name(body.name)
        with s.conn:
            notebook_id = s.conn.execute(
                "INSERT INTO notebooks (module_id, name, description, name_key) VALUES (?, ?, ?, ?)",
                (body.module_id, name, body.description.strip(), name.casefold()),
            ).lastrowid
    except sqlite3.IntegrityError:
        raise Conflict("In diesem Modul gibt es schon ein Notebook mit diesem Namen.") from None
    return notebook(s, notebook_id)


@router.get("/{notebook_id}")
def detail(notebook_id: int, s: Store = Depends(store)):
    book = notebook(s, notebook_id)
    allowed = set(s.file_ids_under(book["module_id"]))
    files = [
        {**dict(r), "in_module": r["id"] in allowed, "included": bool(r["included"])}
        for r in s.conn.execute(
            "SELECT f.*, n.role, n.included FROM notebook_files n JOIN files f ON f.id = n.file_id "
            "WHERE n.notebook_id = ? ORDER BY n.role, f.name COLLATE NOCASE, f.id", (notebook_id,),
        )
    ]
    return {**book, "files": files}


@router.patch("/{notebook_id}")
def update(notebook_id: int, body: NotebookPatch, s: Store = Depends(store)):
    book = notebook(s, notebook_id)
    try:
        name = clean_name(body.name) if body.name is not None else book["name"]
        with s.conn:
            s.conn.execute(
                "UPDATE notebooks SET name = ?, name_key = ?, description = ?, archived = ? WHERE id = ?",
                (name, name.casefold(),
                 body.description.strip() if body.description is not None else book["description"],
                 body.archived if body.archived is not None else book["archived"], notebook_id),
            )
    except sqlite3.IntegrityError:
        raise Conflict("In diesem Modul gibt es schon ein Notebook mit diesem Namen.") from None
    return notebook(s, notebook_id)


@router.delete("/{notebook_id}")
def remove(notebook_id: int, s: Store = Depends(store)):
    notebook(s, notebook_id)
    with s.conn:
        s.conn.execute("DELETE FROM notebooks WHERE id = ?", (notebook_id,))
    return {"ok": True}


@router.post("/{notebook_id}/sources")
def add_sources(notebook_id: int, body: SourcesIn, s: Store = Depends(store)):
    book = notebook(s, notebook_id, writable=True)
    with s.conn:
        for file_id in set(body.file_ids):
            link(s, book, file_id)
    return detail(notebook_id, s)


@router.patch("/{notebook_id}/sources/{file_id}")
def update_source(notebook_id: int, file_id: int, body: SourcePatch, s: Store = Depends(store)):
    notebook(s, notebook_id, writable=True)
    with s.conn:
        if not s.conn.execute(
            "UPDATE notebook_files SET included = ? WHERE notebook_id = ? AND file_id = ?", (body.included, notebook_id, file_id),
        ).rowcount:
            raise NotFound("Diese Quelle gehört nicht zum Notebook.")
    return {"ok": True}


@router.delete("/{notebook_id}/sources/{file_id}")
def unlink_source(notebook_id: int, file_id: int, s: Store = Depends(store)):
    notebook(s, notebook_id, writable=True)
    with s.conn:
        if not s.conn.execute(
            "DELETE FROM notebook_files WHERE notebook_id = ? AND file_id = ?", (notebook_id, file_id),
        ).rowcount:
            raise NotFound("Diese Quelle gehört nicht zum Notebook.")
    return {"ok": True}


@router.post("/{notebook_id}/files")
def upload(notebook_id: int, request: Request, files: list[UploadFile] = File(), paths: list[str] = Form(default=[]), s: Store = Depends(store)):
    book = notebook(s, notebook_id, writable=True)
    if paths and len(paths) != len(files):
        raise UserError("Anzahl der Pfade passt nicht zur Anzahl der Dateien.")
    try:
        ids = [s.save_upload(
            book["module_id"], paths[i] if paths else f.filename or "", f.file,
            on_create=lambda file_id: link(s, book, file_id),
        ) for i, f in enumerate(files)]
    finally:
        request.app.state.indexer.wake()
    return {"ids": [i for i in ids if i is not None]}


@router.post("/{notebook_id}/text")
def add_text(notebook_id: int, body: TextIn, request: Request, s: Store = Depends(store)):
    book = notebook(s, notebook_id, writable=True)
    if not body.text.strip():
        raise UserError("Bitte einen Quellentext eingeben.")
    title = clean_name(body.title)
    file_id = s.save_upload(
        book["module_id"], f"{title}.md", BytesIO(body.text.encode("utf-8")),
        on_create=lambda file_id: link(s, book, file_id),
    )
    request.app.state.indexer.wake()
    return {"id": file_id, "name": s.file(file_id)[0]["name"]}


@router.post("/{notebook_id}/notes")
def add_note(notebook_id: int, body: NoteIn, s: Store = Depends(store)):
    book = notebook(s, notebook_id, writable=True)
    file_id = s.create_note(
        book["module_id"], body.title, body.text, on_create=lambda file_id: link(s, book, file_id, "note"), deduplicate=False,
    )
    return {"id": file_id, "name": s.file(file_id)[0]["name"]}
