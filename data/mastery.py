"""Turns review history into per-topic mastery (score + green/yellow/red/white).

Score algorithm
===============
- Outcome values: Again=0, Hard=0.5, Good=0.85, Easy=1.0
- Recency: weight halves every 14 days (half-life)
- Source: exam answers count 1.5x, quizzes and flashcards 1x
- Vault rating acts as a prior worth ~2 reviews
- Promotion to green: at least 5 reviews, 2+ different days, latest within 30 days
- Demotion: follows score directly
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

GREEN_AT, YELLOW_AT = 70, 40
HALF_LIFE_DAYS = 14
PRIOR_WEIGHT = 2.0
MIN_EVIDENCE_FOR_GREEN = 5
MIN_DAYS_FOR_GREEN = 2
STALE_DAYS = 30

QUALITY_VALUE = {2: 0.0, 3: 0.5, 4: 0.85, 5: 1.0}  # Again/Hard/Good/Easy
SOURCE_WEIGHT = {"exam": 1.5, "quiz": 1.0, "flashcard": 1.0}
BASELINE_VALUE = {"green": 0.80, "yellow": 0.55, "red": 0.25}  # white = no prior


@dataclass
class ReviewEvent:
    quality: int
    source: str
    when: datetime


@dataclass
class MasteryResult:
    score: Optional[float]
    level: str
    evidence: int
    days: int


def level_for(score: Optional[float]) -> str:
    """Return mastery level string from a numeric score."""
    if score is None:
        return "white"
    if score >= GREEN_AT:
        return "green"
    if score >= YELLOW_AT:
        return "yellow"
    return "red"


def _compute(events: list, baseline: str = "white",
             now: Optional[datetime] = None) -> MasteryResult:
    """Core computation for a single topic."""
    now = now or datetime.now()
    if not events:
        return MasteryResult(None, baseline or "white", 0, 0)

    num = den = 0.0
    for e in events:
        # Support both dicts and objects with .when attribute
        when = e.when if hasattr(e, 'when') else e.get("when", datetime.now())
        quality = e.quality if hasattr(e, 'quality') else e.get("quality", 3)
        source = e.source if hasattr(e, 'source') else e.get("source", "flashcard")

        age_days = max(0.0, (now - when).total_seconds() / 86400)
        w = SOURCE_WEIGHT.get(source, 1.0) * 0.5 ** (age_days / HALF_LIFE_DAYS)
        num += w * QUALITY_VALUE.get(quality, 0.5)
        den += w

    prior = BASELINE_VALUE.get(baseline)
    if prior is not None:
        num += PRIOR_WEIGHT * prior
        den += PRIOR_WEIGHT

    score = round(100 * num / den, 1)
    level = level_for(score)
    days = len({(e.when if hasattr(e, 'when') else e.get("when", datetime.now())).date() for e in events})

    # Promotion must be earned; demotion just follows the score.
    if level == "green" and baseline != "green":
        recent = max(e.when if hasattr(e, 'when') else e.get("when", datetime.now()) for e in events)
        if (len(events) < MIN_EVIDENCE_FOR_GREEN
                or days < MIN_DAYS_FOR_GREEN
                or (now - recent).days > STALE_DAYS):
            level = "yellow"
            if score >= GREEN_AT:
                score -= 1.0  # nudge back below threshold

    return MasteryResult(score, level, len(events), days)


def compute_mastery(events: list, baseline: str = "white",
                    now: Optional[datetime] = None) -> MasteryResult:
    """Public entry-point: compute mastery for a single topic's events."""
    return _compute(events, baseline, now)


def refresh_all_mastery(subjects: dict, get_events,
                        now: Optional[datetime] = None) -> int:
    """Refresh mastery for every topic across all subjects.

    Parameters
    ----------
    subjects : dict
        Mapping of subject_name -> SubjectArea (same structure as vault_reader.SubjectArea)
    get_events : callable(subject_name, topic_name) -> list[ReviewEvent]
        Fetches review events for the given topic.
    now : datetime, optional
        Use this time for testing / reproducibility.

    Returns
    -------
    int
        Number of topics updated.
    """
    updated = 0
    for subj_name, subj in subjects.items():
        for topic in subj.topics:
            events = get_events(subj_name, topic.name)
            baseline = topic.baseline or topic.mastery
            result = _compute(events, baseline, now)

            # Only write when the level actually changes
            old_level = topic.mastery
            topic.mastery = result.level
            topic.score = result.score
            topic.evidence = result.evidence

            # Capture baseline on first computation
            if not topic.baseline:
                topic.baseline = topic.mastery  # snapshot current level

            if old_level != result.level:
                updated += 1

    return updated
