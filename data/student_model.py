"""G8: Per-student misconception model.

Every time grading detects a misconception it is logged (``misconception_events``
table, via ProgressDB). From that log we derive:

- frequency:  plain counts per misconception
- risk:       0..1, recency-weighted — ``1 - 0.5 ** decayed_count`` where each
              occurrence's weight halves every ``half_life_days``. One fresh hit
              is 0.5, two are 0.75, three are 0.875; old hits fade out.
- prediction: which misconceptions a student is likely to show on the *next*
              topics, given what they showed on the prerequisite they just did.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterable, Optional

from data.misconceptions import ID_RE, MisconceptionCatalog, default_catalog

DEFAULT_STUDENT = "default"
RISK_HALF_LIFE_DAYS = 30

# How strongly evidence elsewhere predicts a misconception on a new topic.
CARRY_SAME = 0.8      # same misconception, seen on the prerequisite topic
CARRY_RELATED = 0.5   # a related misconception, seen on the prerequisite topic
CARRY_SUBJECT = 0.6   # same misconception, seen anywhere else in the subject


class StudentMisconceptionProfile:
    """Tracks which misconceptions each student has triggered.

    ``db`` is a ProgressDB (anything with record_misconception /
    get_misconception_events works). ``now`` pins the clock for tests.
    """

    def __init__(self, db, catalog: Optional[MisconceptionCatalog] = None,
                 half_life_days: float = RISK_HALF_LIFE_DAYS,
                 now: Optional[datetime] = None):
        self.db = db
        self.catalog = catalog or default_catalog()
        self.half_life_days = half_life_days
        self._now = now

    @property
    def now(self) -> datetime:
        return self._now or datetime.now()

    # --- recording ------------------------------------------------------

    def record_misconception(self, student_id: str, subject: str, topic: str,
                             misconception_id: str, context=None, *,
                             item_type: Optional[str] = None,
                             when: Optional[datetime] = None) -> int:
        """Log one occurrence. IDs outside the catalog are allowed (authored
        checks may define their own) but must be kebab-case."""
        if not ID_RE.match(misconception_id or ""):
            raise ValueError(f"Misconception id must be kebab-case, got {misconception_id!r}")
        return self.db.record_misconception(
            subject, topic, misconception_id, student_id=student_id or DEFAULT_STUDENT,
            context=context, item_type=item_type, when=when)

    def record_grade(self, student_id: str, subject: str, topic: str, grade,
                     context=None, *, when: Optional[datetime] = None) -> list[str]:
        """Log every misconception on a GradeResult. Returns the IDs logged."""
        ids = list(getattr(grade, "misconceptions", []) or [])
        for mid in ids:
            self.record_misconception(student_id, subject, topic, mid, context,
                                      item_type=getattr(grade, "item_type", None) or None,
                                      when=when)
        return ids

    # --- queries --------------------------------------------------------

    def _events(self, student_id, subject=None, topic=None) -> list[dict]:
        return self.db.get_misconception_events(student_id or DEFAULT_STUDENT,
                                                subject=subject, topic=topic)

    def get_misconception_frequency(self, student_id: str, subject: Optional[str] = None,
                                    topic: Optional[str] = None) -> dict[str, int]:
        counts: dict[str, int] = {}
        for e in self._events(student_id, subject, topic):
            counts[e["misconception_id"]] = counts.get(e["misconception_id"], 0) + 1
        return counts

    def _risk_from(self, events: Iterable[dict]) -> dict[str, float]:
        decayed: dict[str, float] = {}
        now = self.now
        for e in events:
            age = max(0.0, (now - e["when"]).total_seconds() / 86400)
            decayed[e["misconception_id"]] = decayed.get(e["misconception_id"], 0.0) \
                + 0.5 ** (age / self.half_life_days)
        return {mid: round(1 - 0.5 ** c, 3) for mid, c in decayed.items()}

    def get_misconception_risk(self, student_id: str, subject: str,
                               topic: Optional[str] = None) -> dict[str, float]:
        """Risk (0..1) per misconception the student has shown on this topic
        (or anywhere in the subject when ``topic`` is None)."""
        return self._risk_from(self._events(student_id, subject, topic))

    def predict_next_misconception(self, student_id: str, subject: str, topic: str,
                                   available_topics: Iterable) -> list[dict]:
        """Rank misconceptions likely to show up on each of ``available_topics``.

        ``topic`` is the prerequisite the student just worked on; misconceptions
        shown there carry forward to downstream topics where they apply.
        ``available_topics`` may be names or objects with ``.name``.

        Returns ``[{misconception_id, topic, risk, reason}]``, highest risk first.
        Reasons: 'seen-on-topic', 'carried-from-prerequisite',
        'related-to-prerequisite', 'seen-in-subject'.
        """
        carried = self.get_misconception_risk(student_id, subject, topic)
        subject_wide = self.get_misconception_risk(student_id, subject)
        uncatalogued = [mid for mid in carried if mid not in self.catalog]

        out = []
        for cand in available_topics:
            name = getattr(cand, "name", cand)
            if not name or name == topic:
                continue
            own = self.get_misconception_risk(student_id, subject, name)
            candidates = {m.id: m for m in self.catalog.for_topic(subject, name)}
            ids = set(candidates) | set(own) | set(uncatalogued)
            for mid in ids:
                m = candidates.get(mid) or self.catalog.get(mid)
                options = [
                    (own.get(mid, 0.0), "seen-on-topic"),
                    (CARRY_SAME * carried.get(mid, 0.0), "carried-from-prerequisite"),
                    (CARRY_RELATED * max((carried.get(r, 0.0) for r in (m.related if m else [])),
                                         default=0.0), "related-to-prerequisite"),
                    (CARRY_SUBJECT * subject_wide.get(mid, 0.0), "seen-in-subject"),
                ]
                risk, reason = max(options, key=lambda o: o[0])
                if risk > 0:
                    out.append({"misconception_id": mid, "topic": name,
                                "risk": round(risk, 3), "reason": reason})
        out.sort(key=lambda d: (-d["risk"], d["topic"], d["misconception_id"]))
        return out
