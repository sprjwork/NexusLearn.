"""G10/G12: Prerequisite gating — a topic unlocks once its prerequisites are mastered.

Inputs
------
``subjects``       dict ``{subject_name: SubjectArea}`` (vault_reader structures);
                   each topic has ``.name``, ``.mastery`` and ``.topic_id``.
``prerequisites``  optional explicit map ``{topic name or topic_id: [prereq names/ids]}``.
                   Also accepts the vault's ``{topic: {'prerequisites': [...]}}`` shape.

When no explicit map is given, prerequisites are looked up on the owning
``SubjectArea.dependencies`` and then on ``topic.prerequisites``.

Rules
-----
- Only *direct* prerequisites are checked (each of them was gated in turn),
  so dependency cycles can't cause infinite recursion.
- A prerequisite is satisfied when its mastery level is in ``required_levels``
  (default: green only).
- A prerequisite name that matches no known topic is reported in
  ``GateStatus.unknown`` but does **not** lock the topic — a typo in the vault
  shouldn't block a student forever.

G12: multi-kind evidence
------------------------
Pass ``evidence_policy`` (a ``mastery.EvidencePolicy``) to also require that each
prerequisite's *evidence mix* satisfies the policy — e.g. a prerequisite that is
green only because the vault rated it so, or only through MCQs, does not unlock
its dependants. Evidence counts come from ``get_evidence(subject, topic_name)``
(e.g. ``ProgressDB.get_evidence_by_item_type``) or, if that's not given, from
``topic.evidence_by_kind`` as filled in by ``refresh_all_mastery``. Prerequisites
held back this way appear in ``missing`` *and* in ``evidence_gaps`` with reasons.
Without ``evidence_policy`` gating is level-only, exactly as before.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

REQUIRED_LEVELS = frozenset({"green"})


@dataclass
class GateStatus:
    topic: str
    topic_id: str
    unlocked: bool
    missing: list[str] = field(default_factory=list)   # known prereqs not yet mastered
    unknown: list[str] = field(default_factory=list)   # prereq names we couldn't resolve
    # G12: prereq name -> unmet evidence requirements (subset of ``missing``)
    evidence_gaps: dict[str, list[str]] = field(default_factory=dict)


def _key(s) -> str:
    return (s or "").strip().lower()


def build_prerequisite_map(dependencies: Optional[dict]) -> dict[str, list[str]]:
    """Normalise ``{topic: [..]}`` or ``{topic: {'prerequisites': [..]}}`` to
    ``{lowercased topic: [prereq, ...]}``."""
    out: dict[str, list[str]] = {}
    for topic, val in (dependencies or {}).items():
        if isinstance(val, dict):
            val = val.get("prerequisites", [])
        if isinstance(val, str):
            val = [p for p in (x.strip() for x in val.split(",")) if p and p != "None"]
        out[_key(topic)] = list(val or [])
    return out


def _all_topics(subjects: dict):
    for subj_name, subj in (subjects or {}).items():
        for t in getattr(subj, "topics", []):
            yield subj_name, t


def _find_topic(ref, subjects: dict, prefer_subject: Optional[str] = None):
    """Resolve a name / topic_id / topic object to (subject_name, topic) or (None, None)."""
    if hasattr(ref, "name") and hasattr(ref, "mastery"):
        for subj_name, t in _all_topics(subjects):
            if t is ref:
                return subj_name, t
        return prefer_subject, ref
    k = _key(ref)
    hits = [(s, t) for s, t in _all_topics(subjects)
            if _key(t.name) == k or _key(getattr(t, "topic_id", "")) == k]
    if not hits:
        return None, None
    for s, t in hits:
        if s == prefer_subject:
            return s, t
    return hits[0]


def _prereqs_for(subj_name, topic, subjects, prereq_map) -> list[str]:
    name = getattr(topic, "name", topic)
    tid = getattr(topic, "topic_id", "")
    if prereq_map is not None:
        return prereq_map.get(_key(name)) or prereq_map.get(_key(tid)) or []
    subj = (subjects or {}).get(subj_name)
    deps = build_prerequisite_map(getattr(subj, "dependencies", None))
    found = deps.get(_key(name)) or deps.get(_key(tid))
    if found:
        return found
    return list(getattr(topic, "prerequisites", None) or [])


def _evidence_counts(subj_name, topic, get_evidence) -> dict:
    if get_evidence is not None:
        return dict(get_evidence(subj_name, topic.name) or {})
    return dict(getattr(topic, "evidence_by_kind", None) or {})


def gate_status(topic, subjects: dict, prerequisites: Optional[dict] = None, *,
                subject: Optional[str] = None,
                required_levels: Iterable[str] = REQUIRED_LEVELS,
                evidence_policy=None,
                get_evidence: Optional[Callable[[str, str], dict]] = None) -> GateStatus:
    """Full unlock status of one topic (object, name, or topic_id)."""
    required = frozenset(required_levels)
    prereq_map = build_prerequisite_map(prerequisites) if prerequisites is not None else None
    subj_name, t = _find_topic(topic, subjects, subject)
    name = getattr(t, "name", None) or getattr(topic, "name", topic)
    tid = getattr(t, "topic_id", "") or ""

    missing, unknown, gaps = [], [], {}
    for p in _prereqs_for(subj_name or subject, t or topic, subjects, prereq_map):
        p_subj, pt = _find_topic(p, subjects, subj_name or subject)
        if pt is None:
            unknown.append(p)
        elif pt is t:
            continue                       # self-reference: ignore
        elif getattr(pt, "mastery", "white") not in required:
            missing.append(pt.name)
        elif evidence_policy is not None:
            unmet = evidence_policy.unmet(_evidence_counts(p_subj, pt, get_evidence))
            if unmet:
                missing.append(pt.name)
                gaps[pt.name] = unmet
    return GateStatus(name, tid, not missing, missing, unknown, gaps)


def can_unlock(topic, subjects: dict, prerequisites: Optional[dict] = None, **kw) -> bool:
    """True if every known prerequisite of ``topic`` is mastered (green)."""
    return gate_status(topic, subjects, prerequisites, **kw).unlocked


def missing_prerequisites(topic, subjects: dict, prerequisites: Optional[dict] = None,
                          **kw) -> list[str]:
    """Names of prerequisites that still need to be mastered first."""
    return gate_status(topic, subjects, prerequisites, **kw).missing


def _subject_topics(subject, subjects: dict) -> tuple[Optional[str], list]:
    if hasattr(subject, "topics"):
        name = next((n for n, s in (subjects or {}).items() if s is subject), None)
        return name, list(subject.topics)
    subj = (subjects or {}).get(subject)
    return subject, list(getattr(subj, "topics", []) if subj else [])


def get_unlocked_topics(subject, subjects: dict, prerequisites: Optional[dict] = None,
                        **kw) -> list:
    """Topics of ``subject`` (name or SubjectArea) whose prerequisites are all green."""
    name, topics = _subject_topics(subject, subjects)
    return [t for t in topics
            if gate_status(t, subjects, prerequisites, subject=name, **kw).unlocked]


def get_locked_topics(subject, subjects: dict, prerequisites: Optional[dict] = None,
                      **kw) -> list:
    """Topics of ``subject`` that are not yet unlocked."""
    name, topics = _subject_topics(subject, subjects)
    return [t for t in topics
            if not gate_status(t, subjects, prerequisites, subject=name, **kw).unlocked]
