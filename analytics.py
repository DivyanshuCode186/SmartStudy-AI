"""Weak-topic analysis. EVERY function takes user_id and only reads that student's attempts."""
import config
import database
import quiz_database


def level_for(accuracy, attempts):
    """Weak / Needs Improvement / Good / Strong, or 'Insufficient data' for too few attempts."""
    if attempts < config.MIN_TOPIC_ATTEMPTS:
        return "Insufficient data"
    for minimum, name in config.LEVELS:
        if accuracy >= minimum:
            return name
    return "Weak"


def topic_stats(user_id):
    """One row per (subject, chapter, topic) this student has attempted."""
    with database.connect() as db:
        rows = db.execute(
            "SELECT t.subject, t.chapter, t.topic, COUNT(*) AS attempts, SUM(a.is_correct) AS correct,"
            " COUNT(DISTINCT a.question_id) AS questions FROM user_attempts a"
            " JOIN question_topics t ON t.question_id = a.question_id WHERE a.user_id = ?"
            " GROUP BY t.subject, t.chapter, t.topic", (user_id,)).fetchall()
        mastered = {(r["subject"], r["chapter"], r["topic"]): r["n"] for r in db.execute(
            "SELECT t.subject, t.chapter, t.topic, COUNT(*) AS n FROM user_schedules s"
            " JOIN question_topics t ON t.question_id = s.question_id"
            " WHERE s.user_id = ? AND s.mastery_status = 'mastered'"
            " GROUP BY t.subject, t.chapter, t.topic", (user_id,))}
    result = []
    for r in rows:
        key = (r["subject"], r["chapter"], r["topic"])
        accuracy = round(100 * r["correct"] / r["attempts"], 1)
        result.append({
            "subject": r["subject"], "chapter": r["chapter"], "topic": r["topic"],
            "attempts": r["attempts"], "correct": r["correct"], "incorrect": r["attempts"] - r["correct"],
            "questions": r["questions"], "accuracy": accuracy,
            "average_attempts": round(r["attempts"] / r["questions"], 1),
            "mastery_percent": round(100 * mastered.get(key, 0) / r["questions"]),
            "level": level_for(accuracy, r["attempts"]),
        })
    return sorted(result, key=lambda x: (x["accuracy"], -x["attempts"]))


def question_stats(user_id, subject=None, chapter=None, topic=None):
    """Per-question results for this student, weakest first."""
    sql = ("SELECT a.question_id, COUNT(*) AS attempts, SUM(a.is_correct) AS correct,"
           " MAX(a.attempted_at) AS last_attempt,"
           " (SELECT is_correct FROM user_attempts x WHERE x.user_id = a.user_id"
           "  AND x.question_id = a.question_id ORDER BY x.id DESC LIMIT 1) AS last_correct,"
           " t.subject, t.chapter, t.topic FROM user_attempts a"
           " JOIN question_topics t ON t.question_id = a.question_id WHERE a.user_id = ?")
    params = [user_id]
    if topic is not None:
        sql += " AND t.subject = ? AND t.chapter = ? AND t.topic = ?"
        params += [subject, chapter, topic]
    sql += " GROUP BY a.question_id ORDER BY (1.0 * SUM(a.is_correct) / COUNT(*)), last_attempt DESC"
    with database.connect() as db:
        rows = [dict(r) for r in db.execute(sql, params)]
    for r in rows:
        r["accuracy"] = round(100 * r["correct"] / r["attempts"], 1)
    return rows


def recommended_questions(user_id, limit=10):
    """Questions worth revising: the last answer was wrong, or accuracy is below 70%."""
    weak = [r for r in question_stats(user_id) if r["last_correct"] == 0 or r["accuracy"] < 70]
    return weak[:limit]


def topic_question_ids(user_id, subject, chapter, topic):
    """Questions of a topic this student attempted, weakest first (for a topic revision session)."""
    return [r["question_id"] for r in question_stats(user_id, subject, chapter, topic)]


def mistakes(user_id, question_id):
    """This student's wrong answers to one question."""
    with database.connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT chosen, attempted_at FROM user_attempts WHERE user_id = ? AND question_id = ?"
            " AND is_correct = 0 ORDER BY id DESC", (user_id, question_id))]


def incorrect_history(user_id, limit=30):
    with database.connect() as db:
        rows = db.execute(
            "SELECT a.question_id, a.chosen, a.attempted_at, q.question_text, t.topic"
            " FROM user_attempts a JOIN questions q ON q.id = a.question_id"
            " LEFT JOIN question_topics t ON t.question_id = a.question_id"
            " WHERE a.user_id = ? AND a.is_correct = 0 ORDER BY a.id DESC LIMIT ?",
            (user_id, limit)).fetchall()
    return [dict(r) for r in rows]


def question_detail(user_id, question_id):
    """Everything the topic page shows about one question for this student."""
    question = quiz_database.get_question(question_id)
    if question is None:
        return None
    return {"question": question, "mistakes": mistakes(user_id, question_id)}
