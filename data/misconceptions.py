"""G8: Misconception catalog, detection and miss classification.

A misconception is a named, kebab-case ID (e.g. ``"current-used-up"``) plus
one or more *trigger phrases* that a student holding it tends to write.

Detection rules
---------------
- A trigger matches when its content words appear **in order** in the answer,
  with at most ``MAX_GAP`` other content words between consecutive ones
  ("current gets used up" matches the trigger "current used up").
- A match inside a negation ("current is *not* used up") does not count.
- A trigger that also matches the *reference* answer is not a misconception —
  it's what the question expects (spec: "matches misconception keywords but
  NOT expected keywords").

Miss classification
-------------------
``classify_miss(reference, user, check)`` explains *why* an answer fell short:

    negation_reversal   a reference keyword is present but with flipped polarity
    wrong_concept       a known misconception fired, or the answer is about
                        something else entirely
    over_generalized    the answer uses absolutes (always/all/never...) the
                        reference doesn't
    under_generalized   the answer restricts (only/sometimes...) a claim the
                        reference makes universally
    partial_match       some, but not all, reference keywords were covered
    missing_keyword     at least one reference keyword is absent
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from difflib import get_close_matches
from typing import Iterable, Optional, Union

from data.grading import STOPWORDS, _stem, keywords

# --- vocabulary -------------------------------------------------------------

MISS_REASONS = (
    "negation_reversal",
    "wrong_concept",
    "over_generalized",
    "under_generalized",
    "partial_match",
    "missing_keyword",
)

ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

NEGATORS = frozenset({"not", "no", "never", "cannot", "without", "none", "neither", "nor"})
UNIVERSALS = frozenset({"always", "all", "every", "everything", "never", "any", "everywhere"})
RESTRICTORS = frozenset({"only", "sometimes", "some", "usually", "often", "occasionally"})

MAX_GAP = 1            # content words allowed between consecutive trigger words
                       # (two-word triggers must be adjacent: they're easy to hit by accident)
NEG_WINDOW = 3         # tokens before a word that can negate it
OFF_TOPIC_MIN_EXTRA = 3

_WORD_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_CLAUSE_RE = re.compile(r"[.;:!?,\n]+|\b(?:but|however|whereas|although)\b")


def _is_neg(word: str) -> bool:
    return word in NEGATORS or word.endswith("n't")


def _tokens(text: str) -> list[str]:
    return _WORD_RE.findall((text or "").lower())


def _clauses(text: str) -> list[list[str]]:
    return [t for t in (_tokens(c) for c in _CLAUSE_RE.split((text or "").lower())) if t]


def _same(a: str, b: str) -> bool:
    """Stem equality, tolerating a 1-2 letter inflection ('use' ~ 'used')."""
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    return len(short) >= 3 and long_.startswith(short) and len(long_) - len(short) <= 2


def _content(tokens: list[str]) -> list[tuple[int, str]]:
    """(raw index, stem) for every content word (keeps 2-letter words like 'dc')."""
    return [(i, _stem(w)) for i, w in enumerate(tokens)
            if len(w) >= 2 and w not in STOPWORDS and not _is_neg(w)]


def _phrase_hits(phrase: str, text: str) -> bool:
    """True if *phrase* occurs (non-negated) in *text*, clause by clause."""
    want = [s for _, s in _content(_tokens(phrase))]
    if not want:
        return False
    gap = 0 if len(want) <= 2 else MAX_GAP
    for tokens in _clauses(text):
        content = _content(tokens)
        for start in range(len(content)):
            if not _same(content[start][1], want[0]):
                continue
            pos, last, ok = start, start, True
            for w in want[1:]:
                nxt = next((j for j in range(last + 1, min(len(content), last + 2 + gap))
                            if _same(content[j][1], w)), None)
                if nxt is None:
                    ok = False
                    break
                last = nxt
            if not ok:
                continue
            first_raw, last_raw = content[pos][0], content[last][0]
            if not any(_is_neg(t) for t in tokens[max(0, first_raw - NEG_WINDOW):last_raw]):
                return True
    return False


def _polarity(text: str) -> dict[str, set]:
    """stem -> {True if negated, False if affirmed} for each keyword occurrence."""
    out: dict[str, set] = {}
    for tokens in _clauses(text):
        for i, w in enumerate(tokens):
            if w in STOPWORDS or _is_neg(w) or not (len(w) > 2 or any(c.isdigit() for c in w)):
                continue
            neg = any(_is_neg(t) for t in tokens[max(0, i - NEG_WINDOW):i])
            out.setdefault(_stem(w), set()).add(neg)
    return out


def match_keywords(ref_keys: Iterable[str], user_keys: set) -> tuple[list, list]:
    """Split reference keywords into (matched, missed), allowing small typos."""
    matched, missed = [], []
    for key in ref_keys:
        if key in user_keys or get_close_matches(key, user_keys, n=1, cutoff=0.85):
            matched.append(key)
        else:
            missed.append(key)
    return sorted(matched), sorted(missed)


# --- catalog ----------------------------------------------------------------

@dataclass
class Misconception:
    id: str
    description: str
    triggers: list[str] = field(default_factory=list)
    subject: str = ""                                   # short key, e.g. "PHY"; "" = any
    topics: list[str] = field(default_factory=list)     # topic names; [] = any topic
    related: list[str] = field(default_factory=list)    # IDs of misconceptions that co-occur

    def __post_init__(self):
        if not ID_RE.match(self.id or ""):
            raise ValueError(f"Misconception id must be kebab-case, got {self.id!r}")
        if not self.triggers:
            raise ValueError(f"Misconception {self.id!r} needs at least one trigger phrase")

    def applies_to(self, subject: Optional[str] = None, topic: Optional[str] = None) -> bool:
        from data.keys import subject_key
        if subject and self.subject and subject_key(subject).upper() != self.subject.upper():
            return False
        if topic and self.topics:
            t = topic.strip().lower()
            return any(t == x.lower() or t in x.lower() or x.lower() in t for x in self.topics)
        return True

    def matches(self, user_text: str, reference_text: str = "") -> bool:
        for trig in self.triggers:
            if _phrase_hits(trig, user_text) and not (
                    reference_text and _phrase_hits(trig, reference_text)):
                return True
        return False


DEFAULT_MISCONCEPTIONS: list[dict] = [
    # --- circuits / EE ---
    {"id": "current-used-up", "subject": "PHY",
     "description": "Thinks current is consumed by components, so less flows out than in.",
     "triggers": ["current used up", "current consumed", "current decreases after resistor",
                  "resistor uses current", "less current leaves", "bulb uses up current"],
     "topics": ["Current", "Circuits", "Ohm's Law", "DC Circuits", "Kirchhoff"],
     "related": ["battery-constant-current", "confuses-voltage-and-current"]},
    {"id": "confuses-voltage-and-current", "subject": "PHY",
     "description": "Treats voltage as something that flows through a component.",
     "triggers": ["voltage flows", "voltage flows through", "voltage passes through",
                  "voltage through resistor"],
     "topics": ["Voltage", "Current", "Circuits", "Ohm's Law", "Electric Potential"],
     "related": ["current-used-up"]},
    {"id": "battery-constant-current", "subject": "PHY",
     "description": "Thinks a battery supplies a fixed current regardless of the load.",
     "triggers": ["battery supplies constant current", "battery gives same current",
                  "battery provides fixed current"],
     "topics": ["Circuits", "DC Circuits", "Ohm's Law", "EMF"],
     "related": ["current-used-up"]},
    {"id": "parallel-resistance-adds", "subject": "PHY",
     "description": "Adds resistors in parallel as if they were in series.",
     "triggers": ["parallel resistors add directly", "parallel resistances add directly",
                  "parallel increases total resistance", "parallel total resistance larger"],
     "topics": ["Circuits", "DC Circuits", "Resistors", "Series and Parallel"],
     "related": ["series-resistance-decreases"]},
    {"id": "series-resistance-decreases", "subject": "PHY",
     "description": "Thinks adding resistors in series lowers the total resistance.",
     "triggers": ["series decreases resistance", "series total resistance smaller",
                  "series lowers resistance"],
     "topics": ["Circuits", "DC Circuits", "Resistors", "Series and Parallel"],
     "related": ["parallel-resistance-adds"]},
    {"id": "capacitor-passes-dc", "subject": "PHY",
     "description": "Thinks steady DC current flows through a capacitor.",
     "triggers": ["capacitor passes dc", "dc flows through capacitor",
                  "capacitor conducts dc", "steady current through capacitor"],
     "topics": ["Capacitors", "Capacitance", "RC Circuits"],
     "related": ["inductor-blocks-dc"]},
    {"id": "inductor-blocks-dc", "subject": "PHY",
     "description": "Thinks an ideal inductor blocks steady DC current.",
     "triggers": ["inductor blocks dc", "dc cannot pass inductor", "inductor opposes steady current"],
     "topics": ["Inductors", "Inductance", "RL Circuits"],
     "related": ["capacitor-passes-dc"]},
    {"id": "confuses-energy-and-power", "subject": "PHY",
     "description": "Uses energy and power (rate of energy transfer) interchangeably.",
     "triggers": ["power measured joules", "energy measured watts",
                  "power same as energy", "energy same as power"],
     "topics": ["Power", "Energy", "Work", "Electric Power"],
     "related": []},
    # --- mechanics ---
    {"id": "confuses-force-and-mass", "subject": "PHY",
     "description": "Treats mass and force (or weight) as the same quantity.",
     "triggers": ["mass is a force", "mass measured newtons", "weight measured kilograms",
                  "weight same as mass", "mass same as weight"],
     "topics": ["Newton's Laws", "Forces", "Dynamics", "Weight", "Gravity"],
     "related": ["heavier-objects-fall-faster"]},
    {"id": "force-needed-for-motion", "subject": "PHY",
     "description": "Believes a net force is required to keep an object moving at constant velocity.",
     "triggers": ["force needed keep moving", "force required keep moving",
                  "constant velocity requires force", "stops when force removed"],
     "topics": ["Newton's Laws", "Forces", "Dynamics", "Inertia", "Kinematics"],
     "related": ["confuses-force-and-mass"]},
    {"id": "heavier-objects-fall-faster", "subject": "PHY",
     "description": "Thinks heavier objects fall faster in the absence of air resistance.",
     "triggers": ["heavier objects fall faster", "heavier falls faster",
                  "heavy objects accelerate faster"],
     "topics": ["Free Fall", "Kinematics", "Gravity", "Newton's Laws"],
     "related": ["confuses-force-and-mass"]},
    {"id": "confuses-velocity-and-acceleration", "subject": "PHY",
     "description": "Conflates velocity with acceleration (e.g. zero velocity means zero acceleration).",
     "triggers": ["zero velocity means zero acceleration", "velocity zero acceleration zero",
                  "acceleration same as velocity"],
     "topics": ["Kinematics", "Motion", "Free Fall", "Projectile Motion"],
     "related": ["force-needed-for-motion"]},
]


class MisconceptionCatalog:
    """Registry of misconception definitions, loadable from JSON."""

    def __init__(self, items: Iterable[Union[Misconception, dict]] = ()):
        self._items: dict[str, Misconception] = {}
        for it in items:
            self.add(it if isinstance(it, Misconception) else Misconception(**it))

    # loading
    @classmethod
    def from_json(cls, source: str) -> "MisconceptionCatalog":
        """Load from a JSON file path or a JSON string.

        Accepts either a list of definitions or ``{"misconceptions": [...]}``.
        """
        if os.path.exists(source):
            with open(source, encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = json.loads(source)
        if isinstance(data, dict):
            data = data.get("misconceptions", [])
        return cls(data)

    @classmethod
    def default(cls) -> "MisconceptionCatalog":
        return cls(DEFAULT_MISCONCEPTIONS)

    def to_json(self) -> str:
        return json.dumps({"misconceptions": [vars(m) for m in self._items.values()]}, indent=2)

    # access
    def add(self, m: Misconception) -> None:
        if m.id in self._items:
            raise ValueError(f"Duplicate misconception id {m.id!r}")
        self._items[m.id] = m

    def get(self, mid: str) -> Optional[Misconception]:
        return self._items.get(mid)

    def __contains__(self, mid) -> bool:
        return mid in self._items

    def __iter__(self):
        return iter(self._items.values())

    def __len__(self) -> int:
        return len(self._items)

    def for_topic(self, subject: Optional[str] = None,
                  topic: Optional[str] = None) -> list[Misconception]:
        return [m for m in self if m.applies_to(subject, topic)]

    def detect(self, user_text: str, reference_text: str = "",
               subject: Optional[str] = None, topic: Optional[str] = None) -> list[str]:
        """IDs of every misconception expressed in *user_text* (sorted)."""
        if not (user_text or "").strip():
            return []
        return sorted(m.id for m in self.for_topic(subject, topic)
                      if m.matches(user_text, reference_text))


_DEFAULT: Optional[MisconceptionCatalog] = None


def default_catalog() -> MisconceptionCatalog:
    """Shared, lazily built default catalog."""
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = MisconceptionCatalog.default()
    return _DEFAULT


def detect_misconceptions(user_text: str, reference_text: str = "",
                          catalog: Optional[MisconceptionCatalog] = None,
                          subject: Optional[str] = None,
                          topic: Optional[str] = None) -> list[str]:
    return (catalog or default_catalog()).detect(user_text, reference_text, subject, topic)


# --- miss classification ----------------------------------------------------

@dataclass
class MissClassification:
    reasons: list[str]                                   # unique, most important first
    keyword_reasons: dict[str, str] = field(default_factory=dict)  # ref keyword -> reason
    misconceptions: list[str] = field(default_factory=list)
    coverage: float = 0.0

    @property
    def primary(self) -> Optional[str]:
        return self.reasons[0] if self.reasons else None


def _as_catalog(check) -> MisconceptionCatalog:
    if check is None:
        return default_catalog()
    if isinstance(check, MisconceptionCatalog):
        return check
    # duck-typed AuthoredCheck-like object with .misconceptions
    items = getattr(check, "misconceptions", check)
    return MisconceptionCatalog(items)


def classify_miss(reference_text: str, user_text: str, check=None, *,
                  subject: Optional[str] = None, topic: Optional[str] = None,
                  partial_at: float = 0.3) -> MissClassification:
    """Explain why *user_text* misses *reference_text*.

    ``check`` may be None (default catalog), a MisconceptionCatalog, a list of
    Misconception/dicts, or any object exposing ``.misconceptions``.
    """
    catalog = _as_catalog(check)
    ref_keys = keywords(reference_text)
    user_keys = keywords(user_text)
    matched, missed = match_keywords(ref_keys, user_keys)
    coverage = len(matched) / len(ref_keys) if ref_keys else 0.0

    ref_pol, user_pol = _polarity(reference_text), _polarity(user_text)
    kw_reasons: dict[str, str] = {}
    for k in missed:
        kw_reasons[k] = "missing_keyword"
    for k in matched:
        rp, up = ref_pol.get(k), user_pol.get(k)
        if rp and up and len(rp) == 1 and len(up) == 1 and rp != up:
            kw_reasons[k] = "negation_reversal"

    found = catalog.detect(user_text, reference_text, subject, topic)

    reasons: set[str] = set(kw_reasons.values())
    extra = user_keys - ref_keys
    if found or (coverage < partial_at and len(extra) >= OFF_TOPIC_MIN_EXTRA):
        reasons.add("wrong_concept")

    ref_words, user_words = set(_tokens(reference_text)), set(_tokens(user_text))
    if (user_words & UNIVERSALS) - ref_words:
        reasons.add("over_generalized")
    if ((ref_words & UNIVERSALS) and not (user_words & UNIVERSALS)
            and (user_words & RESTRICTORS)) or ((user_words & {"only"}) - ref_words):
        reasons.add("under_generalized")
    if 0 < coverage < 1:
        reasons.add("partial_match")

    ordered = [r for r in MISS_REASONS if r in reasons]
    return MissClassification(ordered, kw_reasons, found, round(coverage, 3))
