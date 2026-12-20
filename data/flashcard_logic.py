"""Pure-logic helpers for flashcard G3 (All-mode subject resolution) and G7 (rating after reveal).

No UI / Tkinter — only SM-2 scheduling, keyword grading, and subject/topic resolution.
"""
from __future__ import annotations

from typing import Optional, Tuple

from data.srs import CardState, schedule, make_card_key
from data.keys import normalize_subject
from data.grading import grade_answer, GradeResult


# ---------------------------------------------------------------------------
# G3: resolve real subject/topic when in "All" mode
# ---------------------------------------------------------------------------

def base_topic_name(topic: str) -> str:
    """Strip the ``'Formula: '`` prefix that the content generator sometimes adds."""
    if topic.startswith("Formula: "):
        return topic[len("Formula: "):]
    return topic


def resolve_card_subject(
    card: dict,
    selected_subject: str,
    vault_data,
) -> Tuple[str | None, str | None, str | None]:
    """Determine the real subject, topic, and topic_id for a generated card.

    Resolution order:
    1. ``card['subject']`` attribute (already resolved)
    2. ``card['chapter']`` if it looks like a real subject name
    3. ``selected_subject`` if it's NOT "All"
    4. Look up the topic name (with ``'Formula: '`` stripped) in ``vault_data.subjects``

    Returns ``(subject, topic, topic_id)`` — any of which may be None if nothing
    resolves.  This lets the caller skip unresolvable cards in "All" mode.
    """
    topic = base_topic_name(card.get("topic", card.get("question", "unknown")))

    # 1. Card already has a subject attribute (from G2 topic_id work)
    card_subject = card.get("subject")
    if card_subject and card_subject != "All":
        norm = normalize_subject(card_subject)
        if norm in vault_data.subjects:
            topic_id = vault_data.subjects[norm].topic_id
            return norm, topic, topic_id

    # 2. card.chapter might be a real subject name
    chapter = card.get("chapter")
    if chapter and chapter != "All Subjects" and chapter != "All":
        norm = normalize_subject(chapter)
        if norm in vault_data.subjects:
            topic_id = vault_data.subjects[norm].topic_id
            return norm, topic, topic_id

    # 3. Selected subject is a real (not "All") choice
    if selected_subject and selected_subject != "All":
        norm = normalize_subject(selected_subject)
        if norm in vault_data.subjects:
            topic_id = vault_data.subjects[norm].topic_id
            return norm, topic, topic_id

    # 4. Search all subjects for this topic name
    for subj_name, subj_area in vault_data.subjects.items():
        for t in subj_area.topics:
            if base_topic_name(t.name) == topic or base_topic_name(t.name) == base_topic_name(card.get("topic", "")):
                return subj_name, topic, subj_area.topic_id

    # 5. Fallback: try matching by topic_id (from G2 stable IDs)
    card_topic_id = card.get("topic_id")
    if card_topic_id:
        for subj_name, subj_area in vault_data.subjects.items():
            if subj_area.topic_id == card_topic_id:
                return subj_name, topic, card_topic_id

    return None, topic, None


def is_topic_unlocked_for_card(
    subject: str,
    topic: str,
    vault_data,
) -> bool:
    """Quick lock check without the full prerequisite queue machinery."""
    from data.prerequisite_queue import is_topic_unlocked
    try:
        return is_topic_unlocked(subject, topic, vault_data)
    except Exception:
        return True


# ---------------------------------------------------------------------------
# G7: real interval previews & suggested rating from typed recall
# ---------------------------------------------------------------------------

def interval_previews(
    interval: float,
    ease: float,
    reps: int,
    lapses: int,
) -> list[str]:
    """Compute real SM-2 interval previews for the four rating buttons.

    Returns ``['1d', '2d', '3d', '7d']`` style strings — computed via
    ``srs.schedule()`` rather than hardcoded ``[1, 4, 7, 14]``.
    """
    state = CardState(interval=interval, ease=ease, reps=reps, lapses=lapses)
    days = []
    for quality in (2, 3, 4, 5):
        new_state, _ = schedule(state, quality)
        days.append(int(new_state.interval))
        state = new_state

    parts = []
    for d in days:
        if d < 1:
            parts.append("1h")
        elif d < 7:
            parts.append(f"{d}d")
        elif d < 365:
            w = d // 7
            parts.append(f"{w}w")
        else:
            parts.append(f"{d // 365}y")
    return parts


RATING_LABELS = [
    ("Again", "Needs review", "Hard", "Good", "Easy"),
    ("Again", "Hard", "Good", "Easy"),
]

RATING_QUALITY = [2, 3, 4, 5]  # Again, Hard, Good, Easy
RATING_TEXT = ["Again", "Hard", "Good", "Easy"]


def suggest_rating(
    typed: str,
    reference: str,
    subject: str = "",
    topic: str = "",
) -> Tuple[Optional[int], Optional[GradeResult]]:
    """Grade a typed recall against the reference answer.

    Returns ``(rating_index, grade_result)`` where ``rating_index`` is one of
    0..3 (Again/Hard/Good/Easy) or None if the typed answer was blank.
    """
    if not typed or typed.strip() == "":
        return None, None

    result = grade_answer(
        typed.strip(),
        reference,
        correct_at=0.6,
        partial_at=0.3,
        subject=subject,
        topic=topic,
    )
    return result.suggested_quality - 2, result  # 2→0, 3→1, 4→2, 5→3
