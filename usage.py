"""Saves and reports every AI request (who, which model, tokens, ESTIMATED cost)."""
from datetime import datetime

import config
import database


def _stamp(now=None):
    return (now or datetime.now()).strftime("%Y-%m-%d %H:%M")


def record(user_id, model, purpose, usage, from_cache=False, now=None):
    """usage = {'input_tokens', 'output_tokens', 'cost'} ; cost is None when prices are unknown."""
    with database.connect() as db:
        db.execute(
            "INSERT INTO api_usage (user_id, provider, model, purpose, input_tokens, output_tokens,"
            " cost, from_cache, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, config.AI_PROVIDER, model, purpose, usage.get("input_tokens", 0),
             usage.get("output_tokens", 0), usage.get("cost"), int(from_cache), _stamp(now)))


def requests_today(user_id, now=None):
    """Real API calls (cache hits do not count) made by this user today."""
    with database.connect() as db:
        return db.execute(
            "SELECT COUNT(*) FROM api_usage WHERE user_id IS ? AND from_cache = 0"
            " AND substr(created_at, 1, 10) = ?", (user_id, _stamp(now)[:10])).fetchone()[0]


def month_totals(now=None):
    """Tokens and estimated cost this month (all students together)."""
    with database.connect() as db:
        row = db.execute(
            "SELECT COALESCE(SUM(input_tokens + output_tokens), 0) AS tokens, SUM(cost) AS cost,"
            " COALESCE(SUM(cost IS NULL AND input_tokens + output_tokens > 0), 0) AS unpriced"
            " FROM api_usage WHERE substr(created_at, 1, 7) = ?", (_stamp(now)[:7],)).fetchone()
    return {"tokens": row["tokens"], "cost": row["cost"] or 0.0, "unpriced_calls": row["unpriced"]}


def overall(now=None):
    with database.connect() as db:
        row = db.execute(
            "SELECT COUNT(*) AS calls, COALESCE(SUM(from_cache), 0) AS cache_hits,"
            " COALESCE(SUM(input_tokens), 0) AS input_tokens,"
            " COALESCE(SUM(output_tokens), 0) AS output_tokens, SUM(cost) AS cost,"
            " COALESCE(SUM(cost IS NULL AND input_tokens + output_tokens > 0), 0) AS unpriced"
            " FROM api_usage").fetchone()
    return dict(row)


def per_user():
    with database.connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT COALESCE(u.username, '(system)') AS username, COUNT(*) AS calls,"
            " COALESCE(SUM(a.input_tokens), 0) AS input_tokens,"
            " COALESCE(SUM(a.output_tokens), 0) AS output_tokens, SUM(a.cost) AS cost"
            " FROM api_usage a LEFT JOIN users u ON u.id = a.user_id"
            " GROUP BY a.user_id ORDER BY calls DESC")]


def per_model():
    with database.connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT provider, model, purpose, COUNT(*) AS calls,"
            " COALESCE(SUM(input_tokens), 0) AS input_tokens,"
            " COALESCE(SUM(output_tokens), 0) AS output_tokens, SUM(cost) AS cost"
            " FROM api_usage GROUP BY provider, model, purpose ORDER BY calls DESC")]


def per_day(days=14, now=None):
    now = now or datetime.now()
    with database.connect() as db:
        rows = db.execute(
            "SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS calls,"
            " COALESCE(SUM(input_tokens + output_tokens), 0) AS tokens FROM api_usage"
            " GROUP BY day ORDER BY day DESC LIMIT ?", (days,)).fetchall()
    return [dict(r) for r in reversed(rows)]


def recent(limit=30):
    with database.connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT a.created_at, COALESCE(u.username, '(system)') AS username, a.provider, a.model,"
            " a.purpose, a.input_tokens, a.output_tokens, a.cost, a.from_cache"
            " FROM api_usage a LEFT JOIN users u ON u.id = a.user_id ORDER BY a.id DESC LIMIT ?",
            (limit,))]


def today_by_user(now=None):
    """Real AI requests made today, per student (cache hits are free and not counted)."""
    with database.connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT COALESCE(u.username, '(system)') AS username, COUNT(*) AS calls FROM api_usage a"
            " LEFT JOIN users u ON u.id = a.user_id WHERE a.from_cache = 0 AND substr(a.created_at, 1, 10) = ?"
            " GROUP BY a.user_id ORDER BY calls DESC", (_stamp(now)[:10],))]
