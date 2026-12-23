"""Database tables and functions for quizzes (added in Step 2).

Step 1 tables (documents, pages, lines) are NOT changed. Every table here points to
documents with ON DELETE CASCADE, so deleting a document also deletes its quizzes.
"""
import hashlib
from datetime import datetime

import database

SCHEMA = """
CREATE TABLE IF NOT EXISTS quiz_sets (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id   INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    cache_key     TEXT    NOT NULL,
    page_start    INTEGER NOT NULL,
    page_end      INTEGER NOT NULL,
    focus         TEXT    NOT NULL,
    difficulty    TEXT    NOT NULL,
    question_type TEXT    NOT NULL,
    requested     INTEGER NOT NULL,
    status        TEXT    NOT NULL,
    created_at    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS questions (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    quiz_set_id       INTEGER NOT NULL REFERENCES quiz_sets(id) ON DELETE CASCADE,
    document_id       INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    question_type     TEXT    NOT NULL,
    difficulty        TEXT    NOT NULL,
    question_text     TEXT    NOT NULL,
    correct_label     TEXT    NOT NULL,
    correct_answer    TEXT    NOT NULL,
    explanation       TEXT    NOT NULL,
    validation_status TEXT    NOT NULL,   -- 'verified' or 'rejected'
    validation_notes  TEXT    NOT NULL,   -- 'category: detail' (why it was rejected)
    created_at        TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS answer_options (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    label       TEXT    NOT NULL,
    text        TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS source_references (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    line_start  INTEGER NOT NULL,
    line_end    INTEGER NOT NULL,
    source_text TEXT    NOT NULL      -- copied from the lines table, never from the AI
);

CREATE TABLE IF NOT EXISTS question_feedback (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    kind        TEXT    NOT NULL,     -- 'incorrect', 'bad_source' or 'other'
    comment     TEXT    NOT NULL,
    created_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS manual_reviews (
    question_id    INTEGER PRIMARY KEY REFERENCES questions(id) ON DELETE CASCADE,
    answer_correct INTEGER NOT NULL DEFAULT 0,   -- kept for old databases; reports use `verdict`
    source_ok      INTEGER NOT NULL DEFAULT 0,
    note           TEXT    NOT NULL,
    created_at     TEXT    NOT NULL,
    verdict        TEXT,   -- correct / incorrect_answer / incorrect_source / ambiguous / duplicate
    reviewer_id    INTEGER REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS api_usage (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    purpose       TEXT    NOT NULL,   -- request type: 'generate' or 'verify'
    model         TEXT    NOT NULL,
    input_tokens  INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cost          REAL,               -- ESTIMATE; NULL when prices are unknown
    created_at    TEXT    NOT NULL,
    user_id       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    provider      TEXT    NOT NULL DEFAULT 'anthropic',
    from_cache    INTEGER NOT NULL DEFAULT 0
);
"""


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def init_db():
    with database.connect() as db:
        db.executescript(SCHEMA)


def make_cache_key(*parts):
    """Same request -> same key, so a saved quiz can be reused."""
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()


# ------------------------------------------------------------------ quiz sets
def find_cached_set(cache_key):
    with database.connect() as db:
        return db.execute(
            "SELECT s.* FROM quiz_sets s WHERE s.cache_key = ? AND EXISTS ("
            " SELECT 1 FROM questions q WHERE (q.quiz_set_id = s.id OR q.id IN (SELECT question_id"
            " FROM quiz_set_items i WHERE i.quiz_set_id = s.id)) AND q.validation_status = 'verified')"
            " AND s.status IN ('complete', 'partial') ORDER BY s.id DESC LIMIT 1",
            (cache_key,)).fetchone()


def create_set(document_id, cache_key, page_start, page_end, focus, difficulty, qtype, requested):
    with database.connect() as db:
        return db.execute(
            "INSERT INTO quiz_sets (document_id, cache_key, page_start, page_end, focus,"
            " difficulty, question_type, requested, status, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'running', ?)",
            (document_id, cache_key, page_start, page_end, focus, difficulty, qtype,
             requested, now())).lastrowid


def finish_set(set_id, status):
    with database.connect() as db:
        db.execute("UPDATE quiz_sets SET status = ? WHERE id = ?", (status, set_id))


SET_QUESTIONS = ("(q.quiz_set_id = s.id OR q.id IN"
                 " (SELECT question_id FROM quiz_set_items i WHERE i.quiz_set_id = s.id))")


def list_sets(owner_id):
    """Quiz sets made from this student's own documents."""
    with database.connect() as db:
        return db.execute(
            "SELECT s.*, d.filename,"
            " (SELECT COUNT(*) FROM questions q WHERE " + SET_QUESTIONS +
            "  AND q.validation_status = 'verified') AS verified_count"
            " FROM quiz_sets s JOIN documents d ON d.id = s.document_id"
            " WHERE d.owner_id = ? ORDER BY s.id DESC", (owner_id,)).fetchall()


def get_set_for(owner_id, set_id):
    """The quiz set, but only if it belongs to this student's documents."""
    with database.connect() as db:
        return db.execute(
            "SELECT s.* FROM quiz_sets s JOIN documents d ON d.id = s.document_id"
            " WHERE s.id = ? AND d.owner_id = ?", (set_id, owner_id)).fetchone()


def add_items(set_id, question_ids):
    """Reuse existing verified questions in a new quiz set (no AI cost)."""
    with database.connect() as db:
        db.executemany("INSERT OR IGNORE INTO quiz_set_items (quiz_set_id, question_id) VALUES (?, ?)",
                       [(set_id, qid) for qid in question_ids])


def reusable_questions(document_id, qtype, difficulty, page_start, page_end, focus=""):
    """IDs of already verified questions that fit this request. Questions that students reported
    or a tester marked as anything but 'correct' are never reused."""
    sql = ("SELECT q.id FROM questions q JOIN source_references r ON r.question_id = q.id"
           " LEFT JOIN question_topics t ON t.question_id = q.id"
           " WHERE q.document_id = ? AND q.question_type = ? AND q.difficulty = ?"
           " AND q.validation_status = 'verified' AND r.page_number BETWEEN ? AND ?"
           " AND NOT EXISTS (SELECT 1 FROM question_feedback f WHERE f.question_id = q.id"
           "  AND f.kind IN ('incorrect', 'bad_source'))"
           " AND NOT EXISTS (SELECT 1 FROM manual_reviews m WHERE m.question_id = q.id"
           "  AND m.verdict IS NOT NULL AND m.verdict <> 'correct')")
    params = [document_id, qtype, difficulty, page_start, page_end]
    if focus:
        sql += (" AND (lower(q.question_text) LIKE ? OR lower(COALESCE(t.topic, '')) LIKE ?"
                " OR lower(COALESCE(t.chapter, '')) LIKE ?)")
        params += [f"%{focus.lower()}%"] * 3
    with database.connect() as db:
        return [row["id"] for row in db.execute(sql, params)]


def get_set(set_id):
    with database.connect() as db:
        return db.execute("SELECT * FROM quiz_sets WHERE id = ?", (set_id,)).fetchone()


def save_question(set_id, document_id, qtype, difficulty, q, status, notes):
    """Save one question. `q` is the dict built by quiz_generator (may be partial if rejected)."""
    with database.connect() as db:
        question_id = db.execute(
            "INSERT INTO questions (quiz_set_id, document_id, question_type, difficulty,"
            " question_text, correct_label, correct_answer, explanation, validation_status,"
            " validation_notes, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (set_id, document_id, qtype, difficulty, q.get("question", ""),
             q.get("correct_label", ""), q.get("correct_answer", ""), q.get("explanation", ""),
             status, notes, now())).lastrowid
        db.executemany(
            "INSERT INTO answer_options (question_id, label, text) VALUES (?, ?, ?)",
            [(question_id, label, text) for label, text in q.get("options", [])])
        if q.get("page") is not None and q.get("source_text"):
            db.execute(
                "INSERT INTO source_references (question_id, document_id, page_number,"
                " line_start, line_end, source_text) VALUES (?, ?, ?, ?, ?, ?)",
                (question_id, document_id, q["page"], q["line_start"], q["line_end"],
                 q["source_text"]))
    return question_id


def existing_questions(document_id, qtype, limit=60):
    """Texts of verified questions already saved for this document (to avoid repeats)."""
    with database.connect() as db:
        rows = db.execute(
            "SELECT question_text FROM questions WHERE document_id = ? AND question_type = ?"
            " AND validation_status = 'verified' ORDER BY id DESC LIMIT ?",
            (document_id, qtype, limit)).fetchall()
    return [row["question_text"] for row in rows]


def get_questions(set_id, status="verified"):
    """Questions of a quiz set with options and source reference, ready for the screen."""
    with database.connect() as db:
        rows = db.execute(
            "SELECT * FROM questions WHERE (quiz_set_id = ? OR id IN (SELECT question_id FROM quiz_set_items"
            " WHERE quiz_set_id = ?)) AND validation_status = ? ORDER BY id",
            (set_id, set_id, status)).fetchall()
        return [_assemble(db, row) for row in rows]


def get_question(question_id):
    with database.connect() as db:
        row = db.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
        return _assemble(db, row) if row else None


def _assemble(db, row):
    question = dict(row)
    question["options"] = [dict(o) for o in db.execute(
        "SELECT label, text FROM answer_options WHERE question_id = ? ORDER BY label",
        (row["id"],))]
    source = db.execute("SELECT * FROM source_references WHERE question_id = ?",
                        (row["id"],)).fetchone()
    question["source"] = dict(source) if source else None
    return question


def source_lines_from_database(source):
    """Fetch the cited lines straight from the Step 1 `lines` table: [(number, text)]."""
    with database.connect() as db:
        rows = db.execute(
            "SELECT line_number, text FROM lines WHERE document_id = ? AND page_number = ?"
            " AND line_number BETWEEN ? AND ? ORDER BY line_number",
            (source["document_id"], source["page_number"],
             source["line_start"], source["line_end"])).fetchall()
    return [(row["line_number"], row["text"]) for row in rows]


# ----------------------------------------------------- feedback, attempts, usage
def add_feedback(question_id, kind, comment):
    with database.connect() as db:
        db.execute("INSERT INTO question_feedback (question_id, kind, comment, created_at)"
                   " VALUES (?, ?, ?, ?)", (question_id, kind, comment.strip()[:1000], now()))


# ---------------------------------------------- manual review (administrator / tester)
VERDICTS = {
    "correct": "Correct, and the source lines support it",
    "incorrect_answer": "Incorrect answer",
    "incorrect_source": "Incorrect source reference",
    "ambiguous": "Ambiguous question",
    "duplicate": "Duplicate question",
}
TARGET_TOTAL, TARGET_PASS = 50, 45


def next_unreviewed():
    with database.connect() as db:
        row = db.execute(
            "SELECT id FROM questions WHERE validation_status = 'verified' AND id NOT IN"
            " (SELECT question_id FROM manual_reviews) ORDER BY id LIMIT 1").fetchone()
    return get_question(row["id"]) if row else None


def save_review(question_id, reviewer_id, verdict, note=""):
    if verdict not in VERDICTS:
        raise ValueError("Unknown verdict.")
    with database.connect() as db:
        db.execute(
            "INSERT OR REPLACE INTO manual_reviews (question_id, answer_correct, source_ok, note,"
            " created_at, verdict, reviewer_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (question_id, int(verdict == "correct"), int(verdict == "correct"), note.strip()[:500],
             now(), verdict, reviewer_id))


def export_reviews():
    """Rows for the CSV download of the manual verification."""
    with database.connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT q.id AS question_id, d.filename, q.question_type, q.difficulty, q.question_text,"
            " q.correct_answer, s.page_number, s.line_start, s.line_end, s.source_text,"
            " m.verdict, m.note, m.created_at FROM manual_reviews m JOIN questions q ON q.id = m.question_id"
            " JOIN documents d ON d.id = q.document_id LEFT JOIN source_references s ON s.question_id = q.id"
            " ORDER BY m.created_at, q.id")]


def target_status(report):
    """Honest wording for the 45-of-50 target. Never says 'achieved' without real checks."""
    reviewed, passed = report["reviewed"], report["review_correct"]
    if reviewed < TARGET_TOTAL:
        return ("not_tested", f"Not tested yet: only {reviewed} of the required {TARGET_TOTAL} questions "
                              "have been manually checked.")
    ok = passed * TARGET_TOTAL >= TARGET_PASS * reviewed   # same ratio as 45 of 50
    word = "MET" if ok else "NOT met"
    return ("met" if ok else "not_met",
            f"Target {word}: {passed} of {reviewed} manually checked questions are correct and properly "
            f"sourced ({100 * passed / reviewed:.1f}%). Required: at least {TARGET_PASS} of {TARGET_TOTAL} (90%).")


def quality_report():
    """All numbers for the administrator's quality page."""
    with database.connect() as db:
        def one(sql):
            return db.execute(sql).fetchone()[0] or 0

        verdict_counts = {r["verdict"]: r["n"] for r in db.execute(
            "SELECT verdict, COUNT(*) AS n FROM manual_reviews GROUP BY verdict")}
        reviewed = sum(verdict_counts.values())
        report = {
            "generated": one("SELECT COUNT(*) FROM questions"),
            "passed_validation": one("SELECT COUNT(*) FROM questions WHERE validation_status='verified'"),
            "rejected": one("SELECT COUNT(*) FROM questions WHERE validation_status='rejected'"),
            "flagged": one("SELECT COUNT(DISTINCT question_id) FROM question_feedback"),
            "reported_incorrect": one("SELECT COUNT(DISTINCT question_id) FROM question_feedback"
                                      " WHERE kind='incorrect'"),
            "reported_bad_source": one("SELECT COUNT(DISTINCT question_id) FROM question_feedback"
                                       " WHERE kind='bad_source'"),
            "reviewed": reviewed,
            "verdicts": {v: verdict_counts.get(v, 0) for v in VERDICTS},
            "review_correct": verdict_counts.get("correct", 0),
        }
        # Definitions: source accuracy = share of checked questions NOT marked "incorrect source";
        # answer accuracy = share NOT marked "incorrect answer".
        report["source_accuracy"] = (round(100 * (reviewed - verdict_counts.get("incorrect_source", 0)) / reviewed, 1)
                                     if reviewed else None)
        report["answer_accuracy"] = (round(100 * (reviewed - verdict_counts.get("incorrect_answer", 0)) / reviewed, 1)
                                     if reviewed else None)
        report["rejection_reasons"] = [dict(r) for r in db.execute(
            "SELECT CASE WHEN instr(validation_notes, ':') > 0"
            " THEN substr(validation_notes, 1, instr(validation_notes, ':') - 1)"
            " ELSE validation_notes END AS reason, COUNT(*) AS total"
            " FROM questions WHERE validation_status = 'rejected'"
            " GROUP BY reason ORDER BY total DESC")]
    report["target"] = target_status(report)
    return report


def problem_questions(limit=40):
    """Read-only lists for the Quality Report: questions rejected by validation, and questions students flagged."""
    with database.connect() as db:
        rejected = [dict(r) for r in db.execute(
            "SELECT q.id, q.question_text, q.question_type, q.validation_notes, q.created_at, d.filename"
            " FROM questions q LEFT JOIN documents d ON d.id = q.document_id"
            " WHERE q.validation_status = 'rejected' ORDER BY q.id DESC LIMIT ?", (limit,))]
        flagged = [dict(r) for r in db.execute(
            "SELECT f.question_id AS id, f.kind, f.comment, f.created_at, q.question_text, d.filename"
            " FROM question_feedback f JOIN questions q ON q.id = f.question_id"
            " LEFT JOIN documents d ON d.id = q.document_id ORDER BY f.rowid DESC LIMIT ?", (limit,))]
    return {"rejected": rejected, "flagged": flagged}
