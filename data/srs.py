"""SM-2 scheduling, kept separate from the DB and UI so it can be tested."""
import hashlib
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

# Shared rating scale for flashcards, quizzes and exams
AGAIN, HARD, GOOD, EASY = 2, 3, 4, 5


@dataclass
class CardState:
    interval: float = 0
    ease: float = 2.5
    reps: int = 0
    lapses: int = 0


def make_card_key(subject: str, question: str) -> str:
    """Stable ID so the same question always maps to the same schedule."""
    raw = f"{subject.strip().lower()}|{question.strip().lower()}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def schedule(state: CardState, quality: int, today: Optional[date] = None):
    """Return (new_state, next_review_date). quality is AGAIN/HARD/GOOD/EASY."""
    today = today or date.today()
    reps, lapses = state.reps, state.lapses

    if quality < 3:                      # failed recall
        reps = 0
        lapses += 1
        interval = 1
    else:
        reps += 1
        if reps == 1:
            interval = 1
        elif reps == 2:
            interval = 6
        else:
            # always grow by at least a day so small ease values don't stall
            interval = max(state.interval + 1, round(state.interval * state.ease))

    ease = state.ease + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    ease = max(1.3, ease)

    return CardState(interval, ease, reps, lapses), today + timedelta(days=interval)


def quality_from_credit(credit: float, hints: int = 0) -> int:
    """Map a self-grade (1.0 / 0.5 / 0.0) to an SM-2 rating."""
    if credit >= 1.0:
        q = GOOD
    elif credit > 0:
        q = HARD
    else:
        q = AGAIN
    if hints and q > HARD:               # needing a hint means it wasn't solid recall
        q = HARD
    return q
