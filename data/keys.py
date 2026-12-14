"""One vocabulary for subject/topic keys, shared by every layer."""

ALL_SUBJECTS = "All subjects"      # a *filter* label, never a real subject
MIXED_TOPIC = "Mixed"              # a session that covered several topics
UNKNOWN_SUBJECT = "Unknown"        # legacy rows we can't attribute

_ALL_ALIASES = {"all", "all topics", "all subjects"}


def normalize_subject(label) -> str:
    s = (label or "").strip()
    if not s:
        return UNKNOWN_SUBJECT
    return ALL_SUBJECTS if s.lower() in _ALL_ALIASES else s
