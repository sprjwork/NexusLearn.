"""Helpers for the activity chart and streaks."""
from datetime import date, timedelta
from typing import Optional


def build_series(cards: dict, questions: dict, days: int = 14,
                 today: Optional[date] = None) -> list:
    """cards/questions map 'YYYY-MM-DD' -> count. Returns oldest -> newest, zero-filled."""
    today = today or date.today()
    out = []
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        key = d.isoformat()
        out.append({'date': d, 'cards': cards.get(key, 0), 'questions': questions.get(key, 0)})
    return out


def current_streak(active: set, today: Optional[date] = None) -> int:
    """Consecutive active days ending today. Not having studied *yet* today doesn't
    break the streak; it only breaks once a whole day has been missed."""
    today = today or date.today()
    day = today if today in active else today - timedelta(days=1)
    n = 0
    while day in active:
        n += 1
        day -= timedelta(days=1)
    return n
