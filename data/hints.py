"""G9: R0-R5 progressive hint ladder.

Each level reveals strictly more than the one before it, so a student can
stop at the first rung that unblocks them:

    R0  concept            — which idea the question is testing
    R1  formula            — the governing relation / key principle
    R2  intermediate step  — a concrete first step (or one option eliminated)
    R3  method             — the full approach (or two options eliminated)
    R4  partial            — part of the answer itself (50/50 for MCQs)
    R5  full               — the complete answer with reasoning

The ladder is lazy: `get_hint` only ever builds the single level asked for,
and `reveal_next_hint` advances one rung at a time, recording what was used
on the question (`hint_count` / `hints_used` on MCQData / FRQData).

Questions are duck-typed: anything with `.options`/`.correct` is treated as
an MCQ, anything with `.model_answer` as an FRQ. This module deliberately
does not import content_generator to avoid a circular import.
"""
from __future__ import annotations

import re
from enum import IntEnum
from typing import Callable, Optional


class HintLevel(IntEnum):
    R0 = 0  # concept
    R1 = 1  # formula / key principle
    R2 = 2  # intermediate step
    R3 = 3  # method
    R4 = 4  # partial answer
    R5 = 5  # full solution


HINT_LABELS = {
    HintLevel.R0: "Concept",
    HintLevel.R1: "Formula",
    HintLevel.R2: "Intermediate step",
    HintLevel.R3: "Method",
    HintLevel.R4: "Partial answer",
    HintLevel.R5: "Full solution",
}

MAX_LEVEL = HintLevel.R5

# Subject-level fallbacks when the question itself carries no formula.
_SUBJECT_PRINCIPLE = {
    "PHY": "Identify the physical law that governs {topic} (e.g. a conservation law or "
           "Newton's laws) and write it as an equation before plugging in numbers.",
    "MTH": "Write down the definition or theorem behind {topic}; most steps follow "
           "directly from applying it.",
    "CHE": "Start from the relationship that defines {topic} (stoichiometry, gas laws, "
           "equilibrium expression) and track units carefully.",
    "CS":  "Recall the definition and invariants of {topic}; think about what the "
           "algorithm or structure guarantees at each step.",
    "ENG": "Recall the core definition of {topic} and the terms an expert would use "
           "to describe it.",
}

_SUBJECT_METHOD = {
    "PHY": ["List knowns and unknowns", "Draw a diagram / free-body diagram",
            "Pick the governing equation", "Solve symbolically, then substitute",
            "Check units and magnitude"],
    "MTH": ["Restate what is being asked", "Choose the relevant definition or theorem",
            "Apply it step by step", "Simplify and verify the result"],
    "CHE": ["Write the balanced equation", "Convert given quantities to moles",
            "Apply the relevant relationship", "Convert back and check units"],
    "CS":  ["Clarify inputs and outputs", "Trace a small example by hand",
            "Generalise the pattern", "Check edge cases and complexity"],
    "ENG": ["Define the key term", "Explain the principle behind it",
            "Give an application or example", "Connect it to related ideas"],
}

_DEFAULT_SUBJECT = "PHY"


# --- helpers --------------------------------------------------------------

def subject_key(subject: str) -> str:
    """'PHY 2048 — Physics I' -> 'PHY'. Unknown subjects fall back to PHY."""
    s = (subject or "").upper()
    for key in _SUBJECT_PRINCIPLE:
        if re.search(rf"\b{key}\b", s) or s.startswith(key):
            return key
    return _DEFAULT_SUBJECT


def _is_mcq(question) -> bool:
    return hasattr(question, "options") and hasattr(question, "correct")


def _mcq_correct_index(question) -> Optional[int]:
    letter = str(getattr(question, "correct", "")).strip().upper()[:1]
    if not letter or not ("A" <= letter <= "Z"):
        return None
    idx = ord(letter) - 65
    return idx if 0 <= idx < len(question.options) else None


def _answer_text(question) -> str:
    if _is_mcq(question):
        idx = _mcq_correct_index(question)
        return question.options[idx] if idx is not None else ""
    return getattr(question, "model_answer", "") or ""


def _wrong_letters(question) -> list[str]:
    """Wrong option letters in a deterministic order (stable across calls)."""
    idx = _mcq_correct_index(question)
    return [chr(65 + i) for i in range(len(question.options)) if i != idx]


def _find_formula(*texts: str) -> Optional[str]:
    """Return the first line that looks like an equation (contains '=')."""
    for text in texts:
        for line in (text or "").splitlines():
            line = line.strip(" -*•\t")
            if "=" in line and re.search(r"[A-Za-z]", line) and len(line) <= 120:
                return line
    return None


def _first_step(question) -> Optional[str]:
    """First numbered/bulleted line of an FRQ model answer, else first rubric item."""
    for line in (getattr(question, "model_answer", "") or "").splitlines():
        m = re.match(r"\s*(?:\d+[.)]|[-*•])\s+(.+)", line)
        if m:
            return m.group(1).strip()
    rubric = getattr(question, "rubric", None) or []
    return str(rubric[0]) if rubric else None


# --- one generator per level ---------------------------------------------

def hint_r0_concept(subject: str, topic: str, question) -> str:
    topic = topic or getattr(question, "topic", "") or "this topic"
    return f"R0 · Concept: this question is testing your understanding of {topic}. " \
           f"What is the core idea of {topic}?"


def hint_r1_formula(subject: str, topic: str, question) -> str:
    topic = topic or getattr(question, "topic", "") or "this topic"
    formula = _find_formula(getattr(question, "explanation", ""),
                            getattr(question, "model_answer", ""))
    if formula:
        return f"R1 · Formula: the key relation is  {formula}"
    principle = _SUBJECT_PRINCIPLE[subject_key(subject)].format(topic=topic)
    return f"R1 · Formula: {principle}"


def hint_r2_step(subject: str, topic: str, question) -> str:
    if _is_mcq(question):
        wrong = _wrong_letters(question)
        if wrong:
            return f"R2 · Step: you can rule out option {wrong[0]}."
        return "R2 · Step: compare each option against the definition and cross out mismatches."
    step = _first_step(question)
    if step:
        return f"R2 · Step: start with this — {step}"
    return "R2 · Step: begin by writing down the definition in your own words."


def hint_r3_method(subject: str, topic: str, question) -> str:
    if _is_mcq(question):
        wrong = _wrong_letters(question)
        if len(wrong) >= 2:
            return f"R3 · Method: options {wrong[0]} and {wrong[1]} are both wrong — " \
                   f"decide between the remaining ones using the definition."
    rubric = getattr(question, "rubric", None) or []
    steps = [str(r) for r in rubric] or _SUBJECT_METHOD[subject_key(subject)]
    numbered = "; ".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
    return f"R3 · Method: {numbered}"


def hint_r4_partial(subject: str, topic: str, question) -> str:
    if _is_mcq(question):
        idx = _mcq_correct_index(question)
        wrong = _wrong_letters(question)
        if idx is not None and wrong:
            # Show the correct letter and the last remaining distractor, sorted so
            # position doesn't give the answer away.
            pair = sorted([chr(65 + idx), wrong[-1]])
            return f"R4 · Partial: it's either {pair[0]} or {pair[1]}."
    words = _answer_text(question).split()
    if not words:
        return "R4 · Partial: no partial answer available."
    keep = max(1, len(words) // 2)
    return f"R4 · Partial: {' '.join(words[:keep])} …"


def hint_r5_full(subject: str, topic: str, question) -> str:
    if _is_mcq(question):
        idx = _mcq_correct_index(question)
        letter = chr(65 + idx) if idx is not None else "?"
        expl = getattr(question, "explanation", "") or ""
        return f"R5 · Full: the answer is {letter}) {_answer_text(question)}. {expl}".strip()
    return f"R5 · Full solution:\n{_answer_text(question)}"


_GENERATORS: dict[HintLevel, Callable[[str, str, object], str]] = {
    HintLevel.R0: hint_r0_concept,
    HintLevel.R1: hint_r1_formula,
    HintLevel.R2: hint_r2_step,
    HintLevel.R3: hint_r3_method,
    HintLevel.R4: hint_r4_partial,
    HintLevel.R5: hint_r5_full,
}


# --- public API -----------------------------------------------------------

def get_hint(subject: str, topic: str, question, level: int) -> Optional[str]:
    """Build the hint for exactly one level. Returns None for out-of-range levels.

    If the question carries authored hints (`question.hints`, a list indexed by
    level), the authored text wins over the generated one.
    """
    try:
        lvl = HintLevel(int(level))
    except (ValueError, TypeError):
        return None
    authored = getattr(question, "hints", None)
    if isinstance(authored, (list, tuple)) and lvl < len(authored) and authored[lvl]:
        return authored[lvl]
    return _GENERATORS[lvl](subject, topic or getattr(question, "topic", ""), question)


def reveal_next_hint(subject: str, question) -> Optional[str]:
    """Lazily reveal the next unused level and record it on the question.

    Returns None once R5 has been shown.
    """
    used = list(getattr(question, "hints_used", []) or [])
    level = (max(used) + 1) if used else int(HintLevel.R0)
    if level > MAX_LEVEL:
        return None
    hint = get_hint(subject, getattr(question, "topic", ""), question, level)
    used.append(level)
    question.hints_used = used
    question.hint_count = len(used)
    return hint


def suggest_next_hint(student_history: list, current_hint_level: int) -> int:
    """Suggest which level to offer next, given the student's recent results.

    `student_history` is a list of dicts like {'max_hint': int, 'credit': float}
    (most recent last). `current_hint_level` is the highest level already shown
    on this question, or -1 if none.

    Default is one rung up (lazy). If the student's last three items were all
    missed even after reaching at least two levels beyond the current one, skip
    a rung — they reliably need more support here. Never exceeds R5.
    """
    nxt = current_hint_level + 1
    recent = student_history[-3:] if student_history else []
    if len(recent) == 3 and all(
        float(h.get("credit", 1)) == 0 and int(h.get("max_hint", -1)) >= current_hint_level + 2
        for h in recent
    ):
        nxt += 1
    return int(min(max(nxt, HintLevel.R0), MAX_LEVEL))
