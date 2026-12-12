"""Step 3 database: users, attempts, revision schedules and review history.

EVERY function here takes a user_id and filters by it, so one student can never read or
change another student's progress.  Times are saved as text 'YYYY-MM-DD HH:MM:SS'
(your computer's local time), which sorts correctly.
"""
from datetime import datetime, timedelta

import database
import srs

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    username      TEXT NOT NULL UNIQUE,
    email         TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'student',
    created_at    TEXT NOT NULL,
    failed_logins INTEGER NOT NULL DEFAULT 0,
    locked_until  TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(email) WHERE email <> '';

CREATE TABLE IF NOT EXISTS user_attempts (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id            INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question_id        INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    chosen             TEXT    NOT NULL,
    is_correct         INTEGER NOT NULL,
    confidence         TEXT,              -- filled in after the student rates it
    attempted_at       TEXT    NOT NULL,
    time_taken_seconds REAL    NOT NULL,
    previous_attempts  INTEGER NOT NULL,  -- this student's earlier attempts at this question
    context            TEXT    NOT NULL,  -- 'quiz' or 'revision'
    reviewed           INTEGER NOT NULL DEFAULT 0   -- 1 once the schedule was updated
);
CREATE INDEX IF NOT EXISTS idx_attempts_user_time ON user_attempts(user_id, attempted_at);
CREATE INDEX IF NOT EXISTS idx_attempts_user_question ON user_attempts(user_id, question_id);

CREATE TABLE IF NOT EXISTS user_schedules (
    user_id            INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question_id        INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    last_reviewed      TEXT    NOT NULL,
    next_review        TEXT    NOT NULL,
    interval_minutes   INTEGER NOT NULL,
    confident_streak   INTEGER NOT NULL,
    successful_reviews INTEGER NOT NULL,
    failed_reviews     INTEGER NOT NULL,
    mastery_status     TEXT    NOT NULL,  -- 'learning' or 'mastered'
    PRIMARY KEY (user_id, question_id)
);
CREATE INDEX IF NOT EXISTS idx_schedules_due ON user_schedules(user_id, next_review);

CREATE TABLE IF NOT EXISTS review_history (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question_id      INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    attempt_id       INTEGER NOT NULL REFERENCES user_attempts(id) ON DELETE CASCADE,
    reviewed_at      TEXT    NOT NULL,
    was_correct      INTEGER NOT NULL,
    confidence       TEXT,
    interval_before  INTEGER NOT NULL,
    interval_after   INTEGER NOT NULL,
    next_review      TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_user_time ON review_history(user_id, reviewed_at);
"""


def init_db():
    """Safe to run on every start: it only creates what is missing and never deletes data."""
    with database.connect() as db:
        db.executescript(SCHEMA)


def _stamp(moment):
    return moment.strftime(srs.FORMAT)


# ------------------------------------------------------------------ attempts
def submit_answer(user_id, question_id, chosen, is_correct, time_taken, context="quiz", now=None):
    """Save one attempt. A WRONG answer is scheduled at once (10 minutes).
    A correct answer waits for apply_review() (the confidence rating).
    Returns (attempt_id, schedule_or_None)."""
    now = now or datetime.now()
    with database.connect() as db:
        if not db.execute("SELECT 1 FROM questions WHERE id = ? AND validation_status = 'verified'",
                          (question_id,)).fetchone():
            raise ValueError("That question does not exist.")
        previous = db.execute(
            "SELECT COUNT(*) FROM user_attempts WHERE user_id = ? AND question_id = ?",
            (user_id, question_id)).fetchone()[0]
        attempt_id = db.execute(
            "INSERT INTO user_attempts (user_id, question_id, chosen, is_correct, attempted_at,"
            " time_taken_seconds, previous_attempts, context) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, question_id, str(chosen)[:2000], int(is_correct), _stamp(now),
             round(max(float(time_taken), 0), 1), previous, context)).lastrowid
    schedule = None if is_correct else apply_review(user_id, attempt_id, None, now)
    return attempt_id, schedule


def apply_review(user_id, attempt_id, confidence, now=None):
    """Update this student's schedule for the attempt's question. Returns the new schedule."""
    now = now or datetime.now()
    with database.connect() as db:
        attempt = db.execute("SELECT * FROM user_attempts WHERE id = ? AND user_id = ?",
                             (attempt_id, user_id)).fetchone()
        if attempt is None:
            raise ValueError("Attempt not found.")
        if attempt["reviewed"]:
            raise ValueError("This attempt was already scheduled.")
        current = db.execute(
            "SELECT * FROM user_schedules WHERE user_id = ? AND question_id = ?",
            (user_id, attempt["question_id"])).fetchone()
        new = srs.next_state(dict(current) if current else None, bool(attempt["is_correct"]),
                             confidence, now)
        db.execute(
            "INSERT INTO user_schedules (user_id, question_id, last_reviewed, next_review,"
            " interval_minutes, confident_streak, successful_reviews, failed_reviews,"
            " mastery_status) VALUES (:u, :q, :last_reviewed, :next_review, :interval_minutes,"
            " :confident_streak, :successful_reviews, :failed_reviews, :mastery_status)"
            " ON CONFLICT(user_id, question_id) DO UPDATE SET"
            " last_reviewed = excluded.last_reviewed, next_review = excluded.next_review,"
            " interval_minutes = excluded.interval_minutes,"
            " confident_streak = excluded.confident_streak,"
            " successful_reviews = excluded.successful_reviews,"
            " failed_reviews = excluded.failed_reviews, mastery_status = excluded.mastery_status",
            {**new, "u": user_id, "q": attempt["question_id"]})
        db.execute(
            "INSERT INTO review_history (user_id, question_id, attempt_id, reviewed_at, was_correct,"
            " confidence, interval_before, interval_after, next_review)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, attempt["question_id"], attempt_id, _stamp(now), attempt["is_correct"],
             confidence if attempt["is_correct"] else None,
             current["interval_minutes"] if current else 0, new["interval_minutes"],
             new["next_review"]))
        db.execute("UPDATE user_attempts SET reviewed = 1, confidence = ? WHERE id = ?",
                   (confidence if attempt["is_correct"] else None, attempt_id))
    return new


# ----------------------------------------------------------------- schedules
def get_schedule(user_id, question_id):
    with database.connect() as db:
        row = db.execute("SELECT * FROM user_schedules WHERE user_id = ? AND question_id = ?",
                         (user_id, question_id)).fetchone()
    return dict(row) if row else None


def day_bounds(now):
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return _stamp(start), _stamp(start + timedelta(days=1))


def due_summary(user_id, now=None):
    """Counts for reminders.
    due_now     next review time has arrived (includes overdue)
    overdue     was due before today began
    later_today due later today
    upcoming    due tomorrow or later
    total_today = due_now + later_today (everything to review today)"""
    now = now or datetime.now()
    start, end = day_bounds(now)
    with database.connect() as db:
        row = db.execute(
            "SELECT"
            " COALESCE(SUM(next_review <= :now), 0) AS due_now,"
            " COALESCE(SUM(next_review < :start), 0) AS overdue,"
            " COALESCE(SUM(next_review > :now AND next_review < :end), 0) AS later_today,"
            " COALESCE(SUM(next_review >= :end), 0) AS upcoming"
            " FROM user_schedules WHERE user_id = :u",
            {"now": _stamp(now), "start": start, "end": end, "u": user_id}).fetchone()
    summary = dict(row)
    summary["total_today"] = summary["due_now"] + summary["later_today"]
    return summary


def due_question_ids(user_id, now=None, limit=50):
    """Questions to revise right now.
    Questions this student gets wrong more often than right (accuracy below 50%) come FIRST;
    inside each group the most overdue comes first. Nothing is removed or rescheduled here:
    this only decides the ORDER, the review schedule itself is untouched."""
    now = now or datetime.now()
    with database.connect() as db:
        rows = db.execute(
            "SELECT s.question_id, (SELECT AVG(a.is_correct) FROM user_attempts a"
            "  WHERE a.user_id = s.user_id AND a.question_id = s.question_id) AS accuracy"
            " FROM user_schedules s WHERE s.user_id = ? AND s.next_review <= ?"
            " ORDER BY (accuracy >= 0.5), s.next_review LIMIT ?",
            (user_id, _stamp(now), limit)).fetchall()
    return [row["question_id"] for row in rows]


def list_schedule(user_id, kind, now=None, limit=30):
    """Rows for the Revision page. kind: 'due', 'later_today' or 'upcoming'."""
    now = now or datetime.now()
    _, end = day_bounds(now)
    where = {"due": "s.next_review <= :now",
             "later_today": "s.next_review > :now AND s.next_review < :end",
             "upcoming": "s.next_review >= :end"}[kind]
    with database.connect() as db:
        rows = db.execute(
            "SELECT s.question_id, s.next_review, s.interval_minutes, s.mastery_status,"
            " q.question_text, d.filename FROM user_schedules s"
            " JOIN questions q ON q.id = s.question_id JOIN documents d ON d.id = q.document_id"
            f" WHERE s.user_id = :u AND {where} ORDER BY s.next_review LIMIT :limit",
            {"u": user_id, "now": _stamp(now), "end": end, "limit": limit}).fetchall()
    return [dict(row) for row in rows]


# ----------------------------------------------------------------- dashboard
def user_stats(user_id, now=None, days=14):
    now = now or datetime.now()
    with database.connect() as db:
        totals = db.execute(
            "SELECT COUNT(*) AS attempts, COALESCE(SUM(is_correct), 0) AS correct,"
            " COUNT(DISTINCT question_id) AS questions FROM user_attempts WHERE user_id = ?",
            (user_id,)).fetchone()
        mastered = db.execute(
            "SELECT COUNT(*) FROM user_schedules WHERE user_id = ? AND mastery_status = 'mastered'",
            (user_id,)).fetchone()[0]
        first_day = (now - timedelta(days=days - 1)).strftime("%Y-%m-%d")
        rows = db.execute(
            "SELECT substr(attempted_at, 1, 10) AS day, COUNT(*) AS total, SUM(is_correct) AS correct"
            " FROM user_attempts WHERE user_id = ? AND substr(attempted_at, 1, 10) >= ?"
            " GROUP BY day", (user_id, first_day)).fetchall()
    per_day = {row["day"]: row for row in rows}
    daily = []
    for offset in range(days - 1, -1, -1):
        day = (now - timedelta(days=offset)).strftime("%Y-%m-%d")
        row = per_day.get(day)
        correct = int(row["correct"]) if row else 0
        total = row["total"] if row else 0
        daily.append({"day": day, "correct": correct, "incorrect": total - correct})
    attempts, correct = totals["attempts"], totals["correct"]
    return {
        "attempts": attempts, "questions": totals["questions"], "correct": correct,
        "incorrect": attempts - correct,
        "accuracy": round(100 * correct / attempts, 1) if attempts else 0.0,
        "mastered": mastered, "pending": due_summary(user_id, now)["due_now"], "daily": daily,
    }
