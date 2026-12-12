"""Sits between the app and the AI. Every AI request passes through here, so this is where we:
   1. enforce the limits,  2. reuse saved answers (no second API call for the same request),
   3. record usage and estimated cost for the student who asked."""
import hashlib
import json
from datetime import datetime

import config
import database
import pricing
import usage


class LimitError(Exception):
    """A limit was reached. The message is written for the student."""


def check_limits(user_id, model, now=None):
    now = now or datetime.now()
    used = usage.requests_today(user_id, now)
    if used >= config.MAX_AI_REQUESTS_PER_USER_PER_DAY:
        raise LimitError(f"You have used your {config.MAX_AI_REQUESTS_PER_USER_PER_DAY} AI requests "
                         "for today. The limit resets tomorrow. You can still revise and take saved quizzes.")
    month = usage.month_totals(now)
    if month["tokens"] >= config.MAX_MONTHLY_TOKENS:
        raise LimitError(f"The monthly AI limit of {config.MAX_MONTHLY_TOKENS:,} tokens has been reached. "
                         "Ask the app administrator to raise MAX_MONTHLY_TOKENS, or wait until next month.")
    if config.MONTHLY_BUDGET and pricing.prices_for(model) is not None \
            and month["cost"] >= config.MONTHLY_BUDGET:
        raise LimitError(f"The monthly estimated spending limit of {config.MONTHLY_BUDGET:,.2f} "
                         f"{pricing.currency()} has been reached (estimated spend so far "
                         f"{month['cost']:,.2f}). Ask the administrator to raise MONTHLY_BUDGET.")


def _cache_key(user_id, model, system, user):
    return hashlib.sha256(f"{user_id}|{model}|{system}|{user}".encode()).hexdigest()


class GuardedAI:
    def __init__(self, ai, user_id):
        self.ai, self.user_id = ai, user_id

    def ask_json(self, system, user, model, max_tokens, purpose="generate"):
        key = _cache_key(self.user_id, model, system, user)
        with database.connect() as db:
            hit = db.execute("SELECT response FROM ai_response_cache WHERE cache_key = ?", (key,)).fetchone()
        if hit:  # the exact same request was answered before: no API call, no cost
            empty = {"input_tokens": 0, "output_tokens": 0, "cost": None}
            usage.record(self.user_id, model, purpose, empty, from_cache=True)
            return json.loads(hit["response"]), empty

        check_limits(self.user_id, model)
        data, used = self.ai.ask_json(system, user, model, max_tokens)
        if used.get("cost") is None:
            used = {**used, "cost": pricing.cost_for(model, used.get("input_tokens", 0),
                                                     used.get("output_tokens", 0))}
        usage.record(self.user_id, model, purpose, used)
        with database.connect() as db:
            db.execute("INSERT OR REPLACE INTO ai_response_cache (cache_key, response, created_at)"
                       " VALUES (?, ?, ?)", (key, json.dumps(data), datetime.now().strftime("%Y-%m-%d %H:%M")))
        return data, used
