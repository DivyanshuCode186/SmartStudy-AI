"""Everything that reads or writes the SQLite database."""
import hashlib
import sqlite3
from contextlib import contextmanager
from datetime import datetime

import config
from pdf_processor import numbered_lines

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    filename          TEXT    NOT NULL,
    file_hash         TEXT    NOT NULL UNIQUE,   -- includes the owner, so two students can upload the same PDF
    stored_path       TEXT    NOT NULL,
    file_size         INTEGER NOT NULL,
    upload_date       TEXT    NOT NULL,
    page_count        INTEGER NOT NULL,
    extraction_status TEXT    NOT NULL,
    full_text         TEXT    NOT NULL,
    owner_id          INTEGER REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS pages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    text        TEXT    NOT NULL,
    method      TEXT    NOT NULL,
    confidence  REAL,
    status      TEXT    NOT NULL,
    warning     TEXT    NOT NULL,
    UNIQUE (document_id, page_number)
);

CREATE TABLE IF NOT EXISTS lines (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    line_number INTEGER NOT NULL,
    text        TEXT    NOT NULL,
    UNIQUE (document_id, page_number, line_number)
);
"""


@contextmanager
def connect():
    """Open the database, save changes (or undo them on error), then close."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(config.DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init_db():
    with connect() as db:
        db.executescript(SCHEMA)


def file_hash(pdf_bytes, owner_id=None):
    """A fingerprint of the file AND its owner, used to detect duplicate uploads by the same student."""
    prefix = f"{owner_id}:".encode() if owner_id is not None else b""
    return hashlib.sha256(prefix + pdf_bytes).hexdigest()


def find_by_hash(digest):
    with connect() as db:
        return db.execute("SELECT * FROM documents WHERE file_hash = ?", (digest,)).fetchone()


def save_document(filename, pdf_bytes, pages, owner_id=None):
    """Save the PDF, its pages and its lines. Returns the new document ID."""
    if not any(numbered_lines(page["lines"]) for page in pages):
        raise ValueError("No text was extracted, so there is nothing to save.")

    digest = file_hash(pdf_bytes, owner_id)
    if find_by_hash(digest):
        raise ValueError("This PDF is already saved.")

    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored_name = f"{digest}.pdf"  # never use the student's filename as a path
    (config.UPLOAD_DIR / stored_name).write_bytes(pdf_bytes)

    status = "complete" if all(p["status"] == "ok" for p in pages) else "needs review"
    full_text = "\n\n".join(
        f"[Page {p['page_number']}]\n" + "\n".join(p["lines"]) for p in pages)

    with connect() as db:  # all or nothing
        document_id = db.execute(
            "INSERT INTO documents (filename, file_hash, stored_path, file_size, upload_date,"
            " page_count, extraction_status, full_text, owner_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (filename, digest, stored_name, len(pdf_bytes),
             datetime.now().strftime("%Y-%m-%d %H:%M"), len(pages), status, full_text, owner_id),
        ).lastrowid

        for page in pages:
            db.execute(
                "INSERT INTO pages (document_id, page_number, text, method, confidence,"
                " status, warning) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (document_id, page["page_number"], "\n".join(page["lines"]), page["method"],
                 page["confidence"], page["status"], page["warning"]),
            )
            db.executemany(
                "INSERT INTO lines (document_id, page_number, line_number, text)"
                " VALUES (?, ?, ?, ?)",
                [(document_id, page["page_number"], number, text)
                 for number, text in numbered_lines(page["lines"])],
            )
    return document_id


def list_documents(owner_id):
    """Only the documents of ONE student."""
    with connect() as db:
        return db.execute("SELECT * FROM documents WHERE owner_id = ? ORDER BY id DESC",
                          (owner_id,)).fetchall()


def get_document(document_id):
    with connect() as db:
        return db.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()


def get_document_for(owner_id, document_id):
    """The document, but only if it belongs to this student (otherwise None)."""
    with connect() as db:
        return db.execute("SELECT * FROM documents WHERE id = ? AND owner_id = ?",
                          (document_id, owner_id)).fetchone()


def get_pages(document_id):
    with connect() as db:
        return db.execute(
            "SELECT * FROM pages WHERE document_id = ? ORDER BY page_number",
            (document_id,)).fetchall()


def get_lines(document_id, page_number):
    with connect() as db:
        return db.execute(
            "SELECT * FROM lines WHERE document_id = ? AND page_number = ? ORDER BY line_number",
            (document_id, page_number)).fetchall()


def delete_document(document_id):
    document = get_document(document_id)
    if not document:
        return
    with connect() as db:
        db.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    (config.UPLOAD_DIR / document["stored_path"]).unlink(missing_ok=True)
