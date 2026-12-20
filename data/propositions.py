"""G5(b): Propositions and the proposition graph.

A *proposition* is one atomic, author-written unit of knowledge ("Weight is
the gravitational force on an object: W = m*g"). Propositions depend on other
propositions, possibly from other topics, and together form a DAG that the
lesson planner (``data.lesson_planner``) walks to build a lesson.

Graph files are JSON::

    {
      "subject": "PHY",                       # default subject for every proposition
      "topic_aliases": {"Newton's Laws": ["Forces", ...]},   # optional
      "propositions": [
        {"id": "phy.newton.force", "title": "Force", "type": "definition",
         "topic": "Newton's Laws", "prerequisites": ["phy.vectors.vector-quantity"],
         "text": "...",
         "explanation": "...", "example": "...",          # optional teach material
         "predict": {...}, "check": {...}}                 # optional authored questions
      ]
    }

Topics are matched by the G2 topic id (``keys.make_topic_id``), so the vault's
"PHY 2048 - Physics I" / "Newton's Laws" lines up with a file that says
"PHY" / "Newton's Laws".

Everything here is static content - no AI generation.
"""
from __future__ import annotations

import json
import os
from collections import deque
from dataclasses import dataclass, field
from typing import Iterable, Optional

from data.keys import make_topic_id

PROPOSITION_TYPES = ("definition", "theorem", "procedure", "example")
LESSONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lessons")


@dataclass
class Proposition:
    id: str
    text: str
    prerequisites: list = field(default_factory=list)   # proposition ids
    topic: str = ""
    subject: str = ""
    type: str = "definition"                             # one of PROPOSITION_TYPES
    title: str = ""
    explanation: str = ""
    example: str = ""
    predict: Optional[dict] = None                       # authored predict question
    check: Optional[dict] = None                         # authored check question

    @property
    def topic_id(self) -> str:
        return make_topic_id(self.subject, self.topic)

    @property
    def label(self) -> str:
        return self.title or self.id

    @classmethod
    def from_dict(cls, d: dict, default_subject: str = "") -> "Proposition":
        missing = [k for k in ("id", "text", "topic") if not d.get(k)]
        if missing:
            raise ValueError(f"proposition {d.get('id', '?')!r} is missing {missing}")
        ptype = d.get("type", "definition")
        if ptype not in PROPOSITION_TYPES:
            raise ValueError(f"proposition {d['id']!r}: type must be one of "
                             f"{PROPOSITION_TYPES}, got {ptype!r}")
        return cls(id=d["id"], text=d["text"],
                   prerequisites=list(d.get("prerequisites") or []),
                   topic=d["topic"], subject=d.get("subject") or default_subject,
                   type=ptype, title=d.get("title", ""),
                   explanation=d.get("explanation", ""), example=d.get("example", ""),
                   predict=d.get("predict"), check=d.get("check"))


class PropositionGraph:
    """A validated DAG of propositions with traversal helpers.

    Raises ``ValueError`` on duplicate ids, unknown prerequisites, or cycles,
    so a typo in an authored file fails loudly at load time instead of
    producing a silently wrong lesson.
    """

    def __init__(self, propositions: Iterable[Proposition] = (),
                 topic_aliases: Optional[dict] = None, *, validate: bool = True):
        self._props: dict[str, Proposition] = {}
        self._order: list[str] = []          # insertion order, for stable output
        self._alias_ids: dict[str, str] = {}  # alias topic_id -> canonical topic_id
        for p in propositions:
            self._add(p)
        self.add_aliases(topic_aliases or {})
        if validate:
            self.validate()

    # ── construction ─────────────────────────────────────────────────────
    def _add(self, p: Proposition):
        if p.id in self._props:
            raise ValueError(f"duplicate proposition id {p.id!r}")
        self._props[p.id] = p
        self._order.append(p.id)

    def add_aliases(self, topic_aliases: dict, subject: Optional[str] = None):
        """``{canonical_topic: [alias, ...]}``. ``subject`` defaults to each
        canonical topic's own subject (looked up from its propositions)."""
        for topic, aliases in topic_aliases.items():
            subj = subject or next((p.subject for p in self._props.values()
                                    if p.topic == topic), "")
            canonical = make_topic_id(subj, topic)
            for a in aliases:
                self._alias_ids[make_topic_id(subj, a)] = canonical

    def merge(self, other: "PropositionGraph", *, validate: bool = True) -> "PropositionGraph":
        for pid in other._order:
            self._add(other._props[pid])
        self._alias_ids.update(other._alias_ids)
        if validate:
            self.validate()
        return self

    @classmethod
    def from_dict(cls, data: dict, *, validate: bool = True) -> "PropositionGraph":
        subj = data.get("subject", "")
        g = cls([Proposition.from_dict(d, subj) for d in data.get("propositions", [])],
                validate=validate)
        g.add_aliases(data.get("topic_aliases") or {}, subject=subj or None)
        return g

    @classmethod
    def from_json(cls, path: str, *, validate: bool = True) -> "PropositionGraph":
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f), validate=validate)

    @classmethod
    def load_dir(cls, directory: str = LESSONS_DIR) -> "PropositionGraph":
        """Merge every ``*.json`` graph in ``directory`` (sorted by filename).

        Validation runs once on the merged graph, so a proposition may list a
        prerequisite defined in another file (e.g. physics building on math).
        """
        g = cls()
        if os.path.isdir(directory):
            for name in sorted(os.listdir(directory)):
                if name.endswith(".json"):
                    g.merge(cls.from_json(os.path.join(directory, name), validate=False),
                            validate=False)
        g.validate()
        return g

    def validate(self):
        for p in self._props.values():
            for q in p.prerequisites:
                if q not in self._props:
                    raise ValueError(f"proposition {p.id!r} has unknown prerequisite {q!r}")
                if q == p.id:
                    raise ValueError(f"proposition {p.id!r} lists itself as a prerequisite")
        self.topological_order()  # raises on cycles

    # ── lookup ───────────────────────────────────────────────────────────
    def __contains__(self, prop_id) -> bool:
        return prop_id in self._props

    def __len__(self) -> int:
        return len(self._props)

    def __iter__(self):
        return (self._props[i] for i in self._order)

    def get(self, prop_id: str) -> Proposition:
        try:
            return self._props[prop_id]
        except KeyError:
            raise KeyError(f"unknown proposition {prop_id!r}") from None

    def direct_prerequisites(self, prop_id: str) -> list[str]:
        return list(self.get(prop_id).prerequisites)

    def dependents(self, prop_id: str) -> list[str]:
        """Propositions that list ``prop_id`` as a direct prerequisite."""
        self.get(prop_id)
        return [i for i in self._order if prop_id in self._props[i].prerequisites]

    def resolve_topic_id(self, subject: str, topic: str) -> str:
        tid = make_topic_id(subject, topic)
        return self._alias_ids.get(tid, tid)

    def for_topic(self, subject: str, topic: str) -> list[Proposition]:
        """Propositions of one topic, in dependency order (foundations first)."""
        tid = self.resolve_topic_id(subject, topic)
        return [self._props[i] for i in self.topological_order()
                if self._props[i].topic_id == tid]

    def has_topic(self, subject: str, topic: str) -> bool:
        return bool(self.for_topic(subject, topic))

    def topics(self, subject: Optional[str] = None) -> list[str]:
        """Distinct topic names (optionally for one subject), in dependency order."""
        from data.keys import subject_key
        want = subject_key(subject).lower() if subject else None
        out = []
        for i in self.topological_order():
            p = self._props[i]
            if want and subject_key(p.subject).lower() != want:
                continue
            if p.topic not in out:
                out.append(p.topic)
        return out

    def topological_order(self, ids: Optional[Iterable[str]] = None) -> list[str]:
        """Kahn's algorithm, ties broken by file order. ``ids`` restricts the
        output to a subset (edges outside the subset are ignored)."""
        if ids is None:
            subset = list(self._order)
        else:
            wanted = set(ids)
            subset = [i for i in self._order if i in wanted]
        members = set(subset)
        indeg = {i: sum(1 for q in self._props[i].prerequisites if q in members) for i in subset}
        rank = {i: n for n, i in enumerate(subset)}
        ready = sorted((i for i in subset if indeg[i] == 0), key=rank.get)
        out = []
        while ready:
            i = ready.pop(0)
            out.append(i)
            for d in subset:
                if i in self._props[d].prerequisites:
                    indeg[d] -= 1
                    if indeg[d] == 0:
                        ready.append(d)
                        ready.sort(key=rank.get)
        if len(out) != len(subset):
            stuck = sorted(members - set(out))
            raise ValueError(f"cycle in proposition graph among {stuck}")
        return out


# ── module-level traversal (spec API) ────────────────────────────────────

def get_prerequisites(prop_id: str, graph: PropositionGraph) -> list[str]:
    """All transitive prerequisites of ``prop_id`` (excluding itself),
    in an order that can be taught: every id appears after its own prerequisites."""
    seen: set[str] = set()
    queue = deque(graph.direct_prerequisites(prop_id))
    while queue:
        q = queue.popleft()
        if q not in seen:
            seen.add(q)
            queue.extend(graph.direct_prerequisites(q))
    return graph.topological_order(seen)


def get_next_unlearned(prop_id: str, graph: PropositionGraph,
                       learned: Optional[Iterable[str]] = None) -> list[str]:
    """Propositions that learning ``prop_id`` unlocks.

    A dependent of ``prop_id`` is returned when it is not yet learned and every
    one of its *other* prerequisites is already in ``learned``. With
    ``learned=None`` (nothing else known) only dependents whose sole
    prerequisite is ``prop_id`` qualify.
    """
    known = set(learned or ()) | {prop_id}
    return [d for d in graph.dependents(prop_id)
            if d not in known and all(q in known for q in graph.direct_prerequisites(d))]


def get_unlocked_topics(prop_id: str, graph: PropositionGraph) -> list[str]:
    """Names of *other* topics that (transitively) build on ``prop_id``."""
    own = graph.get(prop_id).topic_id
    seen, out = set(), []
    queue = deque([prop_id])
    while queue:
        for d in graph.dependents(queue.popleft()):
            if d in seen:
                continue
            seen.add(d)
            queue.append(d)
            p = graph.get(d)
            if p.topic_id != own and p.topic not in out:
                out.append(p.topic)
    return out


_DEFAULT_GRAPH: Optional[PropositionGraph] = None


def default_graph(reload: bool = False) -> PropositionGraph:
    """The bundled graph from ``data/lessons/*.json`` (cached)."""
    global _DEFAULT_GRAPH
    if _DEFAULT_GRAPH is None or reload:
        _DEFAULT_GRAPH = PropositionGraph.load_dir()
    return _DEFAULT_GRAPH
