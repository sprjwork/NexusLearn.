"""G11: Prerequisite-ordered interleaved review queue + lapse propagation.

Queue
-----
``get_prerequisite_ordered_queue`` takes the SRS "due" cards and

1. drops cards whose topic is *locked* (a direct prerequisite is not mastered,
   see ``prerequisite_gating.gate_status``), unless ``include_locked=True``;
2. orders them by prerequisite depth (foundations first), then mastery
   (red > yellow > white > green), then how overdue they are;
3. interleaves topics round-robin within each depth so the student doesn't
   grind one topic in a block.

Cards whose topic isn't in the vault are never blocked (depth 0, "white"),
matching the gating rule that a vault typo must not lock a student out.

Lapse propagation
-----------------
When a card lapses (failed after having been learned, or failed repeatedly),
``propagate_lapse`` walks *up* the prerequisite graph (``propagate_depth``
levels, default 2) and pulls the weakest not-yet-due card of each prerequisite
topic forward to "now". It is a spot-check: one card per topic by default, and
only ``next_review`` changes, so the SM-2 state (interval/ease) is untouched.

``vault`` arguments accept a ``TeachingData`` (``.subjects``), a plain
``{subject: SubjectArea}`` dict, or a ``VaultReader`` (parsed on demand).

Lesson view integration (G6)
----------------------------
``next_lesson_topic(subject, vault)`` returns the shallowest unlocked,
not-yet-green topic — the natural "what to teach next" for a lesson view::

    topic = next_lesson_topic(self.subject_name, self.vault_data)
    if topic is None: show "subject complete"
    else: self.plan = build_lesson(self.subject_name, topic.name, graph)
"""
from __future__ import annotations

from collections import OrderedDict, deque
from datetime import datetime
from typing import Iterable, Optional

from data.keys import ALL_SUBJECTS, normalize_subject, topic_id_for
from data.prerequisite_gating import (
    REQUIRED_LEVELS, _find_topic, _key, _prereqs_for, gate_status,
)
from data.srs import HARD

# Lower rank = reviewed sooner.
MASTERY_RANK = {"red": 0, "yellow": 1, "white": 2, "green": 3}
DEFAULT_PROPAGATE_DEPTH = 2
REPEATED_LAPSE_THRESHOLD = 2


# ── helpers ──────────────────────────────────────────────────────────────

def subjects_of(vault) -> dict:
    """Normalise TeachingData / dict / VaultReader to ``{name: SubjectArea}``."""
    if vault is None:
        return {}
    if isinstance(vault, dict):
        return vault
    if hasattr(vault, "subjects"):
        return vault.subjects or {}
    if hasattr(vault, "parse_all"):
        return vault.parse_all().subjects or {}
    raise TypeError(f"can't get subjects from {type(vault).__name__}")


def _is_all(subject) -> bool:
    return subject is None or normalize_subject(subject) == ALL_SUBJECTS


def prerequisite_depth(topic, subjects: dict, subject: Optional[str] = None,
                       _memo: Optional[dict] = None, _stack: Optional[set] = None) -> int:
    """Length of the longest known prerequisite chain below ``topic``.

    Roots (no known prerequisites) are depth 0. Cycles are cut, so a cyclic
    graph still yields a finite depth. Unknown topics are depth 0.
    """
    memo = {} if _memo is None else _memo
    stack = set() if _stack is None else _stack
    subj_name, t = _find_topic(topic, subjects, subject)
    if t is None:
        return 0
    k = id(t)
    if k in memo:
        return memo[k]
    if k in stack:                       # cycle: treat the back-edge as absent
        return 0
    stack.add(k)
    depth = 0
    for p in _prereqs_for(subj_name, t, subjects, None):
        _, pt = _find_topic(p, subjects, subj_name)
        if pt is None or pt is t:
            continue
        depth = max(depth, 1 + prerequisite_depth(pt, subjects, subj_name, memo, stack))
    stack.discard(k)
    memo[k] = depth
    return depth


def is_topic_unlocked(subject, topic, vault,
                      required_levels: Iterable[str] = REQUIRED_LEVELS) -> bool:
    """True if ``topic`` is unknown to the vault or all its prerequisites are mastered."""
    subjects = subjects_of(vault)
    _, t = _find_topic(topic, subjects, None if _is_all(subject) else subject)
    if t is None:
        return True
    return gate_status(t, subjects, subject=None if _is_all(subject) else subject,
                       required_levels=required_levels).unlocked


# ── queue ────────────────────────────────────────────────────────────────

def _annotate(card: dict, subjects: dict, required, memo) -> dict:
    subj_name, t = _find_topic(card.get("topic_id") or card.get("topic"), subjects,
                               card.get("subject"))
    if t is None:  # fall back to name lookup (cards created before topic_id existed)
        subj_name, t = _find_topic(card.get("topic"), subjects, card.get("subject"))
    c = dict(card)
    if t is None:
        c.update(depth=0, mastery="white", locked=False, missing_prereqs=[])
    else:
        st = gate_status(t, subjects, subject=subj_name, required_levels=required)
        c.update(depth=prerequisite_depth(t, subjects, subj_name, memo),
                 mastery=getattr(t, "mastery", "white") or "white",
                 locked=not st.unlocked, missing_prereqs=st.missing)
    c["priority"] = (c["depth"], MASTERY_RANK.get(c["mastery"], 2),
                     c.get("next_review") or "", c.get("interval") or 0)
    return c


def _interleave(cards: list[dict]) -> list[dict]:
    """Round-robin topics within each depth, keeping each topic's internal order."""
    out = []
    by_depth: "OrderedDict[int, OrderedDict[str, deque]]" = OrderedDict()
    for c in cards:  # already sorted by priority
        topics = by_depth.setdefault(c["depth"], OrderedDict())
        topics.setdefault(_key(f"{c.get('subject')}|{c.get('topic')}"), deque()).append(c)
    for topics in by_depth.values():
        queues = list(topics.values())
        while queues:
            for q in queues:
                out.append(q.popleft())
            queues = [q for q in queues if q]
    return out


def build_queue(subject, db, vault, *, include_locked: bool = False,
                interleave: bool = True,
                required_levels: Iterable[str] = REQUIRED_LEVELS) -> list[dict]:
    """All due cards for ``subject`` ('All'/None = every subject), annotated and ordered.

    Each card dict gains: ``depth``, ``mastery``, ``locked``, ``missing_prereqs``,
    ``priority``.
    """
    subjects = subjects_of(vault)
    due = db.get_due_cards() if _is_all(subject) else db.get_due_cards_by_subject(subject)
    required = frozenset(required_levels)
    memo: dict = {}
    cards = [_annotate(c, subjects, required, memo) for c in due]
    if not include_locked:
        cards = [c for c in cards if not c["locked"]]
    cards.sort(key=lambda c: c["priority"])
    return _interleave(cards) if interleave else cards


def get_prerequisite_ordered_queue(subject, db, vault_reader, limit: int = 10,
                                   **kw) -> list[dict]:
    """Due cards whose topic is unlocked, foundations first, topics interleaved.

    ``limit=None`` returns every eligible card. Extra keyword args go to
    ``build_queue`` (``include_locked``, ``interleave``, ``required_levels``).
    """
    cards = build_queue(subject, db, vault_reader, **kw)
    return cards if limit is None else cards[:limit]


def count_locked_due(subject, db, vault_reader, **kw) -> int:
    """How many due cards are being held back by prerequisite gating."""
    return sum(c["locked"] for c in build_queue(subject, db, vault_reader,
                                                include_locked=True, interleave=False, **kw))


# ── lapse propagation ────────────────────────────────────────────────────

def is_lapse(quality: int, prev_reps: int = 0, lapses: int = 0,
             repeated_threshold: int = REPEATED_LAPSE_THRESHOLD) -> bool:
    """A failed review counts as a lapse when the card had been learned
    (``prev_reps > 0``) or the student has now failed it ``repeated_threshold``
    times (``lapses`` is the count *after* this review)."""
    if quality >= HARD:                  # only AGAIN (< 3) is a failed recall
        return False
    return prev_reps > 0 or lapses >= repeated_threshold


def find_prerequisites(subject, topic, vault,
                       propagate_depth: int = DEFAULT_PROPAGATE_DEPTH) -> list[tuple]:
    """BFS up the prerequisite graph: ``[(subject_name, topic, level), ...]``,
    nearest first, each topic once, ``1 <= level <= propagate_depth``."""
    subjects = subjects_of(vault)
    subj_name, start = _find_topic(topic, subjects, None if _is_all(subject) else subject)
    if start is None or propagate_depth < 1:
        return []
    seen, out = {id(start)}, []
    frontier = [(subj_name, start)]
    for level in range(1, propagate_depth + 1):
        nxt = []
        for s_name, t in frontier:
            for p in _prereqs_for(s_name, t, subjects, None):
                ps, pt = _find_topic(p, subjects, s_name)
                if pt is None or id(pt) in seen:
                    continue
                seen.add(id(pt))
                out.append((ps, pt, level))
                nxt.append((ps, pt))
        frontier = nxt
    return out


def propagate_lapse(subject, topic, db, vault_reader,
                    propagate_depth: int = DEFAULT_PROPAGATE_DEPTH, *,
                    cards_per_topic: int = 1, now: Optional[datetime] = None) -> list[dict]:
    """Schedule a spot-check of the prerequisites of a lapsed topic.

    For every prerequisite within ``propagate_depth`` levels, pull up to
    ``cards_per_topic`` of its weakest not-yet-due cards (lowest ease, most
    lapses) forward so they are due at ``now``. Topics that already have a due
    card are reported but not touched.

    Returns one dict per prerequisite topic, nearest first::

        {subject, topic, topic_id, level, mastery, card_ids, already_due}
    """
    stamp = (now or datetime.now()).strftime('%Y-%m-%d %H:%M')
    report = []
    with db.transaction() as conn:
        for s_name, t, level in find_prerequisites(subject, topic, vault_reader, propagate_depth):
            tid = getattr(t, "topic_id", "") or topic_id_for(s_name, t.name)
            match = ("(topic_id = ? OR (topic_id IS NULL AND subject = ? AND topic = ?)) "
                     "AND question IS NOT NULL")
            args = (tid, s_name, t.name)
            already_due = conn.execute(
                f"SELECT COUNT(*) FROM flashcards WHERE {match} AND next_review <= ?",
                (*args, stamp)).fetchone()[0]
            ids = []
            if not already_due and cards_per_topic > 0:
                ids = [r[0] for r in conn.execute(
                    f"SELECT id FROM flashcards WHERE {match} AND next_review > ? "
                    "ORDER BY ease_factor ASC, lapses DESC, next_review ASC LIMIT ?",
                    (*args, stamp, cards_per_topic))]
                if ids:
                    conn.execute(
                        f"UPDATE flashcards SET next_review = ? "
                        f"WHERE id IN ({','.join('?' * len(ids))})", (stamp, *ids))
            report.append({"subject": s_name, "topic": t.name, "topic_id": tid,
                           "level": level, "mastery": getattr(t, "mastery", "white"),
                           "card_ids": ids, "already_due": already_due})
    return report


# ── lesson view helper ───────────────────────────────────────────────────

def next_lesson_topic(subject, vault,
                      required_levels: Iterable[str] = REQUIRED_LEVELS):
    """Shallowest unlocked topic of ``subject`` that isn't mastered yet, or None.

    Ties go to the weakest mastery, then vault order.
    """
    subjects = subjects_of(vault)
    names = list(subjects) if _is_all(subject) else [subject]
    required = frozenset(required_levels)
    memo: dict = {}
    best, best_key = None, None
    order = 0
    for s_name in names:
        for t in getattr(subjects.get(s_name), "topics", []):
            order += 1
            if getattr(t, "mastery", "white") in required:
                continue
            if not gate_status(t, subjects, subject=s_name, required_levels=required).unlocked:
                continue
            k = (prerequisite_depth(t, subjects, s_name, memo),
                 MASTERY_RANK.get(t.mastery, 2), order)
            if best_key is None or k < best_key:
                best, best_key = t, k
    return best
