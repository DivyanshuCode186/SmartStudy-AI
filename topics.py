"""Gives every question a Subject, Chapter and Topic using ONLY the uploaded notes.

Subject  = the name you gave the document (default: the file name).
Chapter  = the nearest earlier line that says Chapter / Unit / Module / Lesson.
Topic    = the nearest earlier heading line before the question's source lines.
If the notes have no headings we say "Pages 1-10" instead of inventing a topic.
"""
import re
from pathlib import Path

import database

CHAPTER_RE = re.compile(r"\b(chapter|unit|module|lesson)\s*([0-9]+|[ivx]+)\b", re.I)
NUMBERING_RE = re.compile(r"^\d+(\.\d+)*[.)]?\s+")


def looks_like_heading(text):
    t = text.strip()
    if not 3 <= len(t) <= 70 or t[-1] in ".,;:?!":
        return False
    words = t.split()
    if len(words) > 9:
        return False
    if CHAPTER_RE.search(t) or NUMBERING_RE.match(t):
        return True
    letters = [w for w in words if w[0].isalpha()]
    if not letters or len(words) > 7:
        return False
    capitals = sum(w[0].isupper() for w in letters)
    return t.isupper() or capitals / len(letters) >= 0.7


def clean(text):
    return NUMBERING_RE.sub("", text.strip()).strip()


def outline(document_id):
    """All heading lines of a document in reading order: [(page, line, text, is_chapter)]."""
    with database.connect() as db:
        rows = db.execute("SELECT page_number, line_number, text FROM lines WHERE document_id = ?"
                          " ORDER BY page_number, line_number", (document_id,)).fetchall()
    return [(r["page_number"], r["line_number"], r["text"], bool(CHAPTER_RE.search(r["text"])))
            for r in rows if looks_like_heading(r["text"])]


def classify(headings, page, line):
    """Returns (chapter, topic) for a source position."""
    chapter = topic = None
    for h_page, h_line, text, is_chapter in headings:
        if (h_page, h_line) > (page, line):
            break
        if is_chapter:
            chapter, topic = clean(text), None
        else:
            topic = clean(text)
    if chapter is None and topic is None:
        start = 10 * ((page - 1) // 10) + 1
        return "Whole document", f"Pages {start}-{start + 9}"
    return chapter or "Whole document", topic or chapter


def subject_for(document_id):
    with database.connect() as db:
        row = db.execute("SELECT subject FROM document_meta WHERE document_id = ?", (document_id,)).fetchone()
        if row:
            return row["subject"]
        doc = db.execute("SELECT filename FROM documents WHERE id = ?", (document_id,)).fetchone()
    return re.sub(r"[_\-]+", " ", Path(doc["filename"]).stem).strip() if doc else "Unknown"


def set_subject(document_id, subject):
    subject = " ".join(subject.split())[:80]
    with database.connect() as db:
        if subject:
            db.execute("INSERT OR REPLACE INTO document_meta (document_id, subject) VALUES (?, ?)",
                       (document_id, subject))
        else:
            db.execute("DELETE FROM document_meta WHERE document_id = ?", (document_id,))


def classify_question(question_id, headings=None):
    with database.connect() as db:
        row = db.execute("SELECT document_id, page_number, line_start FROM source_references"
                         " WHERE question_id = ?", (question_id,)).fetchone()
    if not row:
        return
    headings = headings if headings is not None else outline(row["document_id"])
    chapter, topic = classify(headings, row["page_number"], row["line_start"])
    with database.connect() as db:
        db.execute("INSERT OR REPLACE INTO question_topics (question_id, subject, chapter, topic)"
                   " VALUES (?, ?, ?, ?)", (question_id, subject_for(row["document_id"]), chapter, topic))


def backfill():
    """Classify verified questions that have no topic yet (e.g. made before Step 4)."""
    with database.connect() as db:
        ids = db.execute(
            "SELECT q.id, q.document_id FROM questions q WHERE q.validation_status = 'verified'"
            " AND q.id NOT IN (SELECT question_id FROM question_topics)").fetchall()
    cache = {}
    for row in ids:
        if row["document_id"] not in cache:
            cache[row["document_id"]] = outline(row["document_id"])
        classify_question(row["id"], cache[row["document_id"]])
    return len(ids)
