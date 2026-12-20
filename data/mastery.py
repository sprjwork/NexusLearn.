"""Turns review history into per-topic mastery (score + green/yellow/red/white).

Score algorithm
===============
- Outcome values: Again=0, Hard=0.5, Good=0.85, Easy=1.0
- Recency: weight halves every 14 days (half-life)
- Evidence kind (G10, ``item_type``): exam 1.5x, quiz FRQ 1.25x, quiz MCQ and
  flashcard 1x. Events without an item_type fall back to their source.
- Vault rating acts as a prior worth ~2 reviews
- Promotion to green: at least 5 reviews, 2+ different days, latest within 30 days,
  and the topic's evidence mix satisfies an ``EvidencePolicy`` (G12):
    * per-kind minimums (default: 1+ exam = application-level evidence), and
    * evidence from at least ``min_distinct_kinds`` item types (default 2), so
      a pile of one kind of item (e.g. only MCQs, or only exams) is not enough.
- Demotion: follows score directly
- ``MasteryResult.blockers`` lists every unmet promotion requirement, so the UI
  can say *what* is still needed for green ("needs 1 more exam", ...).
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Mapping, Optional

GREEN_AT, YELLOW_AT = 70, 40
HALF_LIFE_DAYS = 14
PRIOR_WEIGHT = 2.0
MIN_EVIDENCE_FOR_GREEN = 5
MIN_DAYS_FOR_GREEN = 2
STALE_DAYS = 30

QUALITY_VALUE = {2: 0.0, 3: 0.5, 4: 0.85, 5: 1.0}  # Again/Hard/Good/Easy
SOURCE_WEIGHT = {"exam": 1.5, "quiz": 1.0, "flashcard": 1.0}
BASELINE_VALUE = {"green": 0.80, "yellow": 0.55, "red": 0.25}  # white = no prior

# G10: evidence by item kind
ITEM_TYPES = ("flashcard", "quiz_mcq", "quiz_frq", "exam")
ITEM_TYPE_WEIGHT = {"flashcard": 1.0, "quiz_mcq": 1.0, "quiz_frq": 1.25, "exam": 1.5}
APPLICATION_ITEM_TYPES = frozenset({"exam"})
MIN_APPLICATION_EVIDENCE = 1
MIN_DISTINCT_KINDS = 2
_SOURCE_TO_ITEM_TYPE = {"exam": "exam", "quiz": "quiz_mcq", "flashcard": "flashcard"}
ITEM_TYPE_LABEL = {"flashcard": "flashcard", "quiz_mcq": "MCQ",
                   "quiz_frq": "FRQ", "exam": "exam"}


def item_type_for(source: str, item_type: Optional[str] = None) -> str:
    """Resolve an event's item_type, falling back to its source for legacy rows."""
    if item_type:
        return item_type
    return _SOURCE_TO_ITEM_TYPE.get(source or "", "flashcard")


# --- G12: evidence policy ----------------------------------------------------

@dataclass(frozen=True)
class EvidencePolicy:
    """What mix of item kinds a topic needs before it may be promoted to green.

    ``min_per_kind``        e.g. ``{"exam": 1, "quiz_frq": 1}``
    ``min_distinct_kinds``  number of different item types that must have evidence
    """
    min_per_kind: Mapping[str, int] = field(
        default_factory=lambda: {"exam": MIN_APPLICATION_EVIDENCE})
    min_distinct_kinds: int = MIN_DISTINCT_KINDS

    def with_application_minimum(self, n: Optional[int]) -> "EvidencePolicy":
        """Copy with the exam minimum overridden (legacy ``min_application_evidence``)."""
        if n is None:
            return self
        per_kind = dict(self.min_per_kind)
        if n > 0:
            per_kind["exam"] = n
        else:
            per_kind.pop("exam", None)
        return EvidencePolicy(per_kind, self.min_distinct_kinds)

    def kind_gaps(self, counts: Mapping[str, int]) -> dict:
        """``{item_type: how many more needed}`` for each unmet per-kind minimum."""
        counts = counts or {}
        return {k: n - counts.get(k, 0) for k, n in self.min_per_kind.items()
                if counts.get(k, 0) < n}

    def unmet(self, counts: Mapping[str, int]) -> list:
        """Human-readable list of unmet evidence-mix requirements (empty = satisfied)."""
        out = [f"needs {gap} more {ITEM_TYPE_LABEL.get(k, k)}"
               + ("" if gap == 1 else " items")
               for k, gap in self.kind_gaps(counts).items()]
        kinds = sum(1 for n in (counts or {}).values() if n > 0)
        if kinds < self.min_distinct_kinds:
            out.append(f"needs evidence from {self.min_distinct_kinds}+ item types "
                       f"(has {kinds})")
        return out

    def satisfied(self, counts: Mapping[str, int]) -> bool:
        return not self.unmet(counts)


DEFAULT_POLICY = EvidencePolicy()


def evidence_by_kind(events: list) -> dict:
    """Count events per resolved item_type, e.g. ``{'flashcard': 4, 'exam': 1}``."""
    return dict(Counter(item_type_for(_field(e, "source", "flashcard"),
                                      _field(e, "item_type", "")) for e in events))


@dataclass
class ReviewEvent:
    quality: int
    source: str
    when: datetime
    item_type: str = ""   # one of ITEM_TYPES; "" = infer from source


@dataclass
class MasteryResult:
    score: Optional[float]
    level: str
    evidence: int
    days: int
    by_kind: dict = field(default_factory=dict)    # G12: {item_type: count}
    blockers: list = field(default_factory=list)   # G12: unmet green requirements

    @property
    def green_ready(self) -> bool:
        """True once every promotion requirement other than the score is met."""
        return not self.blockers


def level_for(score: Optional[float]) -> str:
    """Return mastery level string from a numeric score."""
    if score is None:
        return "white"
    if score >= GREEN_AT:
        return "green"
    if score >= YELLOW_AT:
        return "yellow"
    return "red"


def _field(e, name, default=None):
    """Read a field from a ReviewEvent or a dict event."""
    return getattr(e, name) if hasattr(e, name) else e.get(name, default)


def _resolve_policy(policy: Optional[EvidencePolicy],
                    min_application_evidence: Optional[int]) -> EvidencePolicy:
    return (policy or DEFAULT_POLICY).with_application_minimum(min_application_evidence)


def promotion_blockers(events: list, now: Optional[datetime] = None,
                       policy: Optional[EvidencePolicy] = None,
                       min_application_evidence: Optional[int] = None) -> list:
    """Every requirement (other than score) still standing between a topic and green."""
    now = now or datetime.now()
    policy = _resolve_policy(policy, min_application_evidence)
    out = []
    if len(events) < MIN_EVIDENCE_FOR_GREEN:
        out.append(f"needs {MIN_EVIDENCE_FOR_GREEN - len(events)} more reviews")
    whens = [_field(e, "when", now) for e in events]
    days = len({w.date() for w in whens})
    if days < MIN_DAYS_FOR_GREEN:
        out.append(f"needs practice on {MIN_DAYS_FOR_GREEN}+ different days")
    if whens and (now - max(whens)).days > STALE_DAYS:
        out.append(f"no review in the last {STALE_DAYS} days")
    out.extend(policy.unmet(evidence_by_kind(events)))
    return out


def _compute(events: list, baseline: str = "white",
             now: Optional[datetime] = None,
             min_application_evidence: Optional[int] = None,
             policy: Optional[EvidencePolicy] = None) -> MasteryResult:
    """Core computation for a single topic."""
    now = now or datetime.now()
    policy = _resolve_policy(policy, min_application_evidence)
    blockers = promotion_blockers(events, now, policy)
    if not events:
        return MasteryResult(None, baseline or "white", 0, 0, {}, blockers)

    num = den = 0.0
    for e in events:
        # Support both dicts and objects with .when attribute
        when = _field(e, "when", now)
        quality = _field(e, "quality", 3)
        source = _field(e, "source", "flashcard")
        kind = item_type_for(source, _field(e, "item_type", ""))

        age_days = max(0.0, (now - when).total_seconds() / 86400)
        w = ITEM_TYPE_WEIGHT.get(kind, SOURCE_WEIGHT.get(source, 1.0)) \
            * 0.5 ** (age_days / HALF_LIFE_DAYS)
        num += w * QUALITY_VALUE.get(quality, 0.5)
        den += w

    prior = BASELINE_VALUE.get(baseline)
    if prior is not None:
        num += PRIOR_WEIGHT * prior
        den += PRIOR_WEIGHT

    score = round(100 * num / den, 1)
    level = level_for(score)
    days = len({_field(e, "when", now).date() for e in events})

    # Promotion must be earned; demotion just follows the score.
    # A vault-rated green baseline is trusted and not re-gated.
    if level == "green" and baseline != "green" and blockers:
        level = "yellow"
        score -= 1.0  # nudge back below threshold

    return MasteryResult(score, level, len(events), days,
                         evidence_by_kind(events), blockers)


def compute_mastery(events: list, baseline: str = "white",
                    now: Optional[datetime] = None,
                    min_application_evidence: Optional[int] = None,
                    policy: Optional[EvidencePolicy] = None) -> MasteryResult:
    """Public entry-point: compute mastery for a single topic's events.

    ``policy`` sets the evidence mix required for green (default ``DEFAULT_POLICY``);
    ``min_application_evidence``, if given, overrides its exam minimum.
    """
    return _compute(events, baseline, now, min_application_evidence, policy)


def refresh_all_mastery(subjects: dict, get_events,
                        now: Optional[datetime] = None,
                        min_application_evidence: Optional[int] = None,
                        policy: Optional[EvidencePolicy] = None) -> int:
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
            result = _compute(events, baseline, now, min_application_evidence, policy)

            # Only write when the level actually changes
            old_level = topic.mastery
            topic.mastery = result.level
            topic.score = result.score
            topic.evidence = result.evidence
            topic.evidence_by_kind = result.by_kind     # G12: read by gating / UI
            topic.green_blockers = result.blockers

            # Capture baseline on first computation
            if not topic.baseline:
                topic.baseline = topic.mastery  # snapshot current level

            if old_level != result.level:
                updated += 1

    return updated
