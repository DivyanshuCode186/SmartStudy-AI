"""Creates all tables and upgrades an older database (Step 1-3) to the final version.

Safe to run on every start. It only ADDS columns and tables and never deletes your data.
init_all() is the one function the app calls at start-up.
"""
import database
import quiz_database
import study_database

NEW_TABLES = """
CREATE TABLE IF NOT EXISTS schema_version (
    version    INTEGER NOT NULL,
    note       TEXT    NOT NULL,
    applied_at TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS document_meta (
    document_id INTEGER PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    subject     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS question_topics (
    question_id INTEGER PRIMARY KEY REFERENCES questions(id) ON DELETE CASCADE,
    subject     TEXT NOT NULL,
    chapter     TEXT NOT NULL,
    topic       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quiz_set_items (      -- questions REUSED in a newer quiz (no AI cost)
    quiz_set_id INTEGER NOT NULL REFERENCES quiz_sets(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    PRIMARY KEY (quiz_set_id, question_id)
);

CREATE TABLE IF NOT EXISTS ai_response_cache (   -- the same AI request is never paid for twice
    cache_key  TEXT PRIMARY KEY,
    response   TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

INDEXES = """
CREATE INDEX IF NOT EXISTS idx_documents_owner ON documents(owner_id);
CREATE INDEX IF NOT EXISTS idx_quiz_sets_document ON quiz_sets(document_id);
CREATE INDEX IF NOT EXISTS idx_quiz_sets_cache ON quiz_sets(cache_key);
CREATE INDEX IF NOT EXISTS idx_questions_set ON questions(quiz_set_id, validation_status);
CREATE INDEX IF NOT EXISTS idx_questions_doc ON questions(document_id, question_type, validation_status);
CREATE INDEX IF NOT EXISTS idx_options_question ON answer_options(question_id);
CREATE INDEX IF NOT EXISTS idx_sources_question ON source_references(question_id);
CREATE INDEX IF NOT EXISTS idx_feedback_question ON question_feedback(question_id);
CREATE INDEX IF NOT EXISTS idx_topics_topic ON question_topics(subject, chapter, topic);
CREATE INDEX IF NOT EXISTS idx_usage_user_time ON api_usage(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_usage_time ON api_usage(created_at);
"""


def _columns(db, table):
    return {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}


def _add_column(db, table, column, definition):
    if column not in _columns(db, table):
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def step_1(db):
    """Step 4 upgrade: owners, roles, per-user usage tracking, review verdicts."""
    _add_column(db, "api_usage", "user_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL")
    _add_column(db, "api_usage", "provider", "TEXT NOT NULL DEFAULT 'anthropic'")
    _add_column(db, "api_usage", "from_cache", "INTEGER NOT NULL DEFAULT 0")
    _add_column(db, "users", "role", "TEXT NOT NULL DEFAULT 'student'")
    _add_column(db, "documents", "owner_id", "INTEGER REFERENCES users(id) ON DELETE CASCADE")
    _add_column(db, "manual_reviews", "verdict", "TEXT")
    _add_column(db, "manual_reviews", "reviewer_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL")
    db.execute(
        "UPDATE manual_reviews SET verdict = CASE WHEN answer_correct = 1 AND source_ok = 1 THEN 'correct'"
        " WHEN answer_correct = 0 THEN 'incorrect_answer' ELSE 'incorrect_source' END WHERE verdict IS NULL")


STEPS = [(1, "owners, roles, usage tracking, review verdicts", step_1)]


def migrate():
    with database.connect() as db:
        done = db.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()[0]
        for version, note, step in STEPS:
            if version > done:
                step(db)
                db.execute("INSERT INTO schema_version (version, note, applied_at)"
                           " VALUES (?, ?, datetime('now', 'localtime'))", (version, note))
        # Every start: the first account is the administrator, and notes saved before accounts
        # existed belong to the administrator.
        db.execute("UPDATE users SET role = 'admin' WHERE id = (SELECT MIN(id) FROM users)"
                   " AND NOT EXISTS (SELECT 1 FROM users WHERE role = 'admin')")
        db.execute("UPDATE documents SET owner_id = (SELECT id FROM users WHERE role = 'admin'"
                   " ORDER BY id LIMIT 1) WHERE owner_id IS NULL")


def init_all():
    database.init_db()
    quiz_database.init_db()
    study_database.init_db()
    with database.connect() as db:
        db.executescript(NEW_TABLES)
    migrate()
    with database.connect() as db:
        db.executescript(INDEXES)
