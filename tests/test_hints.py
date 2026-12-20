"""Tests for the G9 R0-R5 hint ladder in data.hints."""
from data.content_generator import MCQData, FRQData
from data.hints import (HintLevel, HINT_LABELS, get_hint, reveal_next_hint,
                        suggest_next_hint, subject_key)


def _mcq():
    return MCQData(
        question="A 2 kg block accelerates at 3 m/s^2. What is the net force?",
        options=["3 N", "6 N", "1.5 N", "9 N"],
        correct="B",
        explanation="Use F = m * a = 2 * 3 = 6 N.",
        topic="Newton's Second Law",
        chapter="PHY 2048 — Physics I",
    )


def _frq():
    return FRQData(
        question="Explain conservation of energy for a falling ball.",
        model_answer="1. Define mechanical energy E = K + U\n"
                     "2. Show U converts to K as the ball falls\n"
                     "3. Total E stays constant without friction",
        rubric=["Defines E (1pt)", "Describes conversion (1pt)", "States constancy (1pt)"],
        topic="Conservation of Energy",
        chapter="PHY 2048 — Physics I",
    )


def test_six_levels_with_labels():
    assert [int(l) for l in HintLevel] == [0, 1, 2, 3, 4, 5]
    assert set(HINT_LABELS) == set(HintLevel)


def test_every_level_returns_text_for_mcq_and_frq():
    for q in (_mcq(), _frq()):
        for lvl in HintLevel:
            h = get_hint("PHY", q.topic, q, lvl)
            assert isinstance(h, str) and h.startswith(f"R{int(lvl)}")


def test_out_of_range_level_returns_none():
    assert get_hint("PHY", "x", _mcq(), 6) is None
    assert get_hint("PHY", "x", _mcq(), -1) is None
    assert get_hint("PHY", "x", _mcq(), "bogus") is None


def test_r0_names_topic_without_answer():
    h = get_hint("PHY", "", _mcq(), HintLevel.R0)
    assert "Newton's Second Law" in h
    assert "6 N" not in h


def test_r1_extracts_formula_from_explanation():
    assert "F = m * a" in get_hint("PHY", "", _mcq(), HintLevel.R1)
    assert "E = K + U" in get_hint("PHY", "", _frq(), HintLevel.R1)


def test_r1_falls_back_to_subject_principle():
    q = _mcq()
    q.explanation = "No equation here."
    assert "Newton's Second Law" in get_hint("MTH 2311", "", q, HintLevel.R1)


def test_mcq_lower_levels_never_reveal_correct_letter():
    q = _mcq()
    assert "B" not in get_hint("PHY", "", q, HintLevel.R2).replace("R2", "")
    r3 = get_hint("PHY", "", q, HintLevel.R3)
    assert "options A and C" in r3


def test_mcq_r4_is_fifty_fifty_containing_correct():
    r4 = get_hint("PHY", "", _mcq(), HintLevel.R4)
    assert "B" in r4 and "D" in r4


def test_r5_gives_full_answer():
    assert "B) 6 N" in get_hint("PHY", "", _mcq(), HintLevel.R5)
    assert "Total E stays constant" in get_hint("PHY", "", _frq(), HintLevel.R5)


def test_frq_r2_is_first_step_and_r4_is_partial():
    q = _frq()
    assert "Define mechanical energy" in get_hint("PHY", "", q, HintLevel.R2)
    r4 = get_hint("PHY", "", q, HintLevel.R4)
    assert r4.endswith("…") and "friction" not in r4


def test_authored_hints_override_generated():
    q = _mcq()
    q.hints = ["Think about forces.", "", "custom R2"]
    assert get_hint("PHY", "", q, 0) == "Think about forces."
    assert get_hint("PHY", "", q, 1).startswith("R1")  # empty -> generated
    assert get_hint("PHY", "", q, 2) == "custom R2"


def test_reveal_next_is_lazy_and_records_usage():
    q = _frq()
    assert q.hint_count == 0 and q.hints_used == []
    h0 = reveal_next_hint("PHY", q)
    assert h0.startswith("R0") and q.hints_used == [0] and q.hint_count == 1
    for _ in range(5):
        reveal_next_hint("PHY", q)
    assert q.hints_used == [0, 1, 2, 3, 4, 5] and q.hint_count == 6
    assert reveal_next_hint("PHY", q) is None
    assert q.hint_count == 6


def test_hint_fields_are_per_instance():
    a, b = _mcq(), _mcq()
    reveal_next_hint("PHY", a)
    assert b.hints_used == [] and b.hint_count == 0


def test_dataclass_get_hint_method_does_not_record():
    q = _mcq()
    assert q.get_hint(5).startswith("R5")
    assert q.hint_count == 0


def test_suggest_next_hint_defaults_one_step():
    assert suggest_next_hint([], -1) == 0
    assert suggest_next_hint([], 2) == 3
    assert suggest_next_hint([], 5) == 5


def test_suggest_next_hint_skips_when_student_keeps_failing():
    fails = [{"max_hint": 4, "credit": 0}] * 3
    assert suggest_next_hint(fails, 1) == 3
    mixed = fails[:2] + [{"max_hint": 4, "credit": 1.0}]
    assert suggest_next_hint(mixed, 1) == 2


def test_subject_key_parsing():
    assert subject_key("PHY 2048 — Physics I") == "PHY"
    assert subject_key("CHE 101") == "CHE"
    assert subject_key("Unknown") == "PHY"
