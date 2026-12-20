"""One vocabulary for subject/topic keys, shared by every layer."""
import hashlib
from typing import Optional, Tuple
from datetime import datetime, timedelta

ALL_SUBJECTS = "All subjects"      # a *filter* label, never a real subject
MIXED_TOPIC = "Mixed"              # a session that covered several topics
UNKNOWN_SUBJECT = "Unknown"        # legacy rows we can't attribute

_ALL_ALIASES = {"all", "all topics", "all subjects"}

# Short subject codes, used only to build topic IDs
PHYSICS = "PHY"
MATH = "MTH"
CHEM = "CHE"
COMPSCI = "CS"
ENG = "ENG"

# Lookup is case-insensitive: keys must be lowercase.
SUBJECT_MAP = {
    "physics": PHYSICS, "phy": PHYSICS,
    "math": MATH, "mth": MATH, "mathematics": MATH,
    "chemistry": CHEM, "che": CHEM,
    "computer science": COMPSCI, "computerscience": COMPSCI, "cs": COMPSCI, "compsci": COMPSCI,
    "english": ENG, "eng": ENG,
}

TOPIC_ID_SEP = "__"


def normalize_subject(label) -> str:
    """Canonical subject label for storage.

    - None / blank -> UNKNOWN_SUBJECT
    - any 'all' alias (case-insensitive) -> ALL_SUBJECTS
    - anything else passes through unchanged (case preserved)
    """
    s = (label or "").strip()
    if not s:
        return UNKNOWN_SUBJECT
    return ALL_SUBJECTS if s.lower() in _ALL_ALIASES else s


import re

_COURSE_RE = re.compile(r"^\s*([A-Za-z]{2,4})\s+\d{3,4}\b")


def subject_key(label) -> str:
    """Extract short code from a subject label.

    'PHY 2048 — Physics' -> 'PHY'
    'Physics'            -> 'PHY' (via SUBJECT_MAP)
    'Calculus I'         -> 'Calculus I' (fallback, no known code)
    """
    s = normalize_subject(label)
    m = _COURSE_RE.match(s)
    if m:
        return m.group(1).upper()
    return SUBJECT_MAP.get(s.lower(), s)


def _slug(text: str) -> str:
    return text.strip().lower().replace(' ', '-')


def make_topic_id(subject: str, topic_name: str) -> str:
    """Create a deterministic topic ID from subject and topic name.

    Format: ``<subject key, slugged>__<topic name, slugged>``
    Example: ("PHY", "Capacitors")              -> "phy__capacitors"
    Example: ("Math", "Quadratic Equations")    -> "mth__quadratic-equations"
    """
    return f"{_slug(subject_key(subject))}{TOPIC_ID_SEP}{_slug(topic_name or '')}"


def topic_id_for(subject, topic) -> Optional[str]:
    """topic_id for a (subject, topic) pair, or None when either side is not a
    single real subject/topic (blank, 'all' filter, unknown, or Mixed)."""
    subj = normalize_subject(subject)
    name = (topic or "").strip()
    if subj in (ALL_SUBJECTS, UNKNOWN_SUBJECT) or not name or name == MIXED_TOPIC:
        return None
    return make_topic_id(subj, name)


def parse_topic_id(topic_id: str) -> Tuple[str, str]:
    """Reverse make_topic_id: (subject_key, topic_name).

    Handles both the new format (``subj__name``) and legacy format
    where topic_id is just the topic name.
    """
    topic_id = topic_id or ""
    if TOPIC_ID_SEP in topic_id:  # new format
        subj, name = topic_id.split(TOPIC_ID_SEP, 1)
        return subj, name.replace('-', ' ').title()
    # legacy: just topic name
    return topic_id, topic_id.replace('-', ' ').title()


def make_card_key(subject: str, question: str) -> str:
    """Create a deterministic card key from subject + question text."""
    raw = f"{normalize_subject(subject)}:{(question or '')[:200]}"
    h = hashlib.sha256(raw.encode()).hexdigest()[:16]
    return f"{normalize_subject(subject)}_{h}"

def next_review_date(interval_days: float) -> datetime:
    """Return the next-review date for a given SRS interval."""
    return datetime.now() + timedelta(days=round(interval_days))
