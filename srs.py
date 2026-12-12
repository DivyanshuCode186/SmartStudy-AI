"""The spaced repetition algorithm. Pure Python: no database and no screen, so it is easy to test.

Your default intervals:
    wrong answer ................ 10 minutes
    correct, difficult .......... 1 day
    correct, some hesitation .... 3 days
    correct, confident .......... 7 days   (1st confident answer in a row)
    repeatedly correct .......... 14 days  (2nd and 3rd confident answers in a row)
    consistently mastered ....... 30 days  (4th confident answer in a row -> "mastered")

"Streak" = how many CONFIDENT correct answers in a row.
    confident -> streak + 1      hesitant -> streak halved (rounded down)
    difficult -> streak 0        wrong     -> streak 0
"""
from datetime import datetime, timedelta

FORMAT = "%Y-%m-%d %H:%M:%S"
MINUTE, DAY = 1, 24 * 60

INTERVALS = {                      # in minutes
    "incorrect": 10,
    "difficult": 1 * DAY,
    "hesitant": 3 * DAY,
    "confident": 7 * DAY,
    "repeated": 14 * DAY,
    "mastered": 30 * DAY,
}
MASTERED_STREAK = 4
CONFIDENCE_LEVELS = ("difficult", "hesitant", "confident")


def next_state(state, is_correct, confidence, now):
    """Work out the new schedule after one answer.

    state       -> the current schedule (a dict) or None if the question is new for this student
    is_correct  -> True / False
    confidence  -> "difficult", "hesitant" or "confident" (ignored when the answer is wrong)
    now         -> a datetime
    Returns a dict ready to save.
    """
    streak = state["confident_streak"] if state else 0
    successes = state["successful_reviews"] if state else 0
    failures = state["failed_reviews"] if state else 0

    if not is_correct:
        failures += 1
        streak = 0
        minutes = INTERVALS["incorrect"]
    else:
        if confidence not in CONFIDENCE_LEVELS:
            raise ValueError("A correct answer needs a confidence level.")
        successes += 1
        if confidence == "difficult":
            streak, minutes = 0, INTERVALS["difficult"]
        elif confidence == "hesitant":
            streak, minutes = streak // 2, INTERVALS["hesitant"]
        else:
            streak += 1
            if streak >= MASTERED_STREAK:
                minutes = INTERVALS["mastered"]
            elif streak >= 2:
                minutes = INTERVALS["repeated"]
            else:
                minutes = INTERVALS["confident"]

    return {
        "last_reviewed": now.strftime(FORMAT),
        "next_review": (now + timedelta(minutes=minutes)).strftime(FORMAT),
        "interval_minutes": minutes,
        "confident_streak": streak,
        "successful_reviews": successes,
        "failed_reviews": failures,
        "mastery_status": "mastered" if streak >= MASTERED_STREAK else "learning",
    }


def describe_interval(minutes):
    """10 -> '10 minutes', 1440 -> '1 day'."""
    if minutes < 60:
        value, unit = minutes, "minute"
    elif minutes < DAY:
        value, unit = minutes // 60, "hour"
    else:
        value, unit = minutes // DAY, "day"
    return f"{value} {unit}{'' if value == 1 else 's'}"


def parse(text):
    return datetime.strptime(text, FORMAT)
