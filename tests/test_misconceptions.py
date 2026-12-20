"""G8: misconception catalog, detection, miss classification and grading integration."""
import json

import pytest

from data.grading import GradeResult, grade_answer, grade_rubric
from data.misconceptions import (
    MISS_REASONS, Misconception, MisconceptionCatalog, classify_miss,
    default_catalog, detect_misconceptions,
)


# --- catalog ----------------------------------------------------------------

def test_default_catalog_ids_are_kebab_case_and_unique():
    cat = default_catalog()
    assert len(cat) >= 10
    assert "confuses-force-and-mass" in cat
    for m in cat:
        for rel in m.related:
            assert rel in cat, f"{m.id} relates to unknown {rel}"


def test_bad_id_rejected():
    with pytest.raises(ValueError):
        Misconception("Confuses Force", "x", triggers=["a b"])
    with pytest.raises(ValueError):
        Misconception("no-triggers", "x", triggers=[])


def test_duplicate_id_rejected():
    with pytest.raises(ValueError):
        MisconceptionCatalog([{"id": "a-b", "description": "", "triggers": ["x y"]}] * 2)


def test_catalog_json_roundtrip(tmp_path):
    cat = MisconceptionCatalog.from_json(json.dumps([
        {"id": "sign-error", "description": "Drops the minus sign", "triggers": ["positive work"]}
    ]))
    assert cat.get("sign-error").description == "Drops the minus sign"
    path = tmp_path / "m.json"
    path.write_text(default_catalog().to_json(), encoding="utf-8")
    again = MisconceptionCatalog.from_json(str(path))
    assert {m.id for m in again} == {m.id for m in default_catalog()}


def test_for_topic_filters_by_subject_and_topic():
    cat = default_catalog()
    ids = {m.id for m in cat.for_topic("PHY 2048", "Capacitors")}
    assert "capacitor-passes-dc" in ids
    assert "heavier-objects-fall-faster" not in ids
    assert cat.for_topic("MTH 2311", "Capacitors") == []


# --- detection: common EE / physics misconceptions ---------------------------

@pytest.mark.parametrize("answer, expected", [
    ("The current gets used up by the bulb so less flows back", "current-used-up"),
    ("Voltage flows through the resistor", "confuses-voltage-and-current"),
    ("A battery supplies a constant current to any circuit", "battery-constant-current"),
    ("Parallel resistors add directly like series ones", "parallel-resistance-adds"),
    ("DC current flows through a capacitor once charged", "capacitor-passes-dc"),
    ("An inductor blocks DC", "inductor-blocks-dc"),
    ("Mass is a force measured in newtons", "confuses-force-and-mass"),
    ("A force is needed to keep it moving at constant speed", "force-needed-for-motion"),
    ("Heavier objects fall faster in a vacuum", "heavier-objects-fall-faster"),
    ("At the top its zero velocity means zero acceleration", "confuses-velocity-and-acceleration"),
])
def test_detects_common_misconceptions(answer, expected):
    assert expected in detect_misconceptions(answer)


@pytest.mark.parametrize("answer", [
    "Current is not used up; the same current leaves the bulb as enters it.",
    "Current isn't consumed by a resistor, energy is.",
    "No force is needed to keep it moving at constant velocity.",
    "The voltage across and the current through the resistor are related by Ohm's law.",
    "A capacitor blocks DC once it is fully charged.",
    "Resistances in parallel add as reciprocals.",
    "Power is the energy transferred per unit time.",
    "",
])
def test_correct_or_negated_statements_do_not_trigger(answer):
    assert detect_misconceptions(answer) == []


def test_trigger_in_reference_is_not_a_misconception():
    ref = "In steady state an inductor does not block DC; it acts as a short."
    user = "An ideal inductor blocks DC current"
    assert "inductor-blocks-dc" in detect_misconceptions(user, ref)
    # if the reference itself states the trigger, the student is right to say it
    cat = MisconceptionCatalog([{"id": "x-y", "description": "", "triggers": ["inductor blocks ac"]}])
    assert cat.detect("an inductor blocks ac", "An inductor blocks AC at high frequency") == []


# --- miss classification ----------------------------------------------------

def test_missing_keyword_and_partial_match():
    m = classify_miss("Ohm's law: voltage equals current times resistance",
                      "voltage equals current")
    assert "partial_match" in m.reasons and "missing_keyword" in m.reasons
    assert m.keyword_reasons["resistance"] == "missing_keyword"
    assert 0 < m.coverage < 1


def test_negation_reversal():
    m = classify_miss("Charge is conserved in an isolated system",
                      "Charge is not conserved in an isolated system")
    assert m.primary == "negation_reversal"
    assert m.keyword_reasons["conserv"] == "negation_reversal"


def test_wrong_concept_from_misconception():
    m = classify_miss("Current is the same at every point in a series loop",
                      "The current gets used up by each bulb")
    assert "wrong_concept" in m.reasons
    assert m.misconceptions == ["current-used-up"]


def test_wrong_concept_off_topic():
    m = classify_miss("Capacitance is charge stored per volt",
                      "Momentum equals mass times velocity for every particle")
    assert "wrong_concept" in m.reasons


def test_over_and_under_generalized():
    over = classify_miss("Friction usually opposes relative motion",
                         "Friction always opposes motion")
    assert "over_generalized" in over.reasons
    under = classify_miss("Energy is always conserved in an isolated system",
                          "Energy is sometimes conserved in an isolated system")
    assert "under_generalized" in under.reasons


def test_reasons_are_ordered_and_known():
    m = classify_miss("a b c voltage current", "voltage always flows")
    assert all(r in MISS_REASONS for r in m.reasons)
    assert m.reasons == [r for r in MISS_REASONS if r in m.reasons]


def test_classify_accepts_check_like_object():
    class Check:
        misconceptions = [{"id": "sign-error", "description": "", "triggers": ["work positive"]}]
    m = classify_miss("Work done by friction is negative", "the work is positive", Check())
    assert m.misconceptions == ["sign-error"]


# --- grading integration ----------------------------------------------------

def test_grade_result_new_fields_default_empty():
    r = GradeResult("correct", 1.0)
    assert r.misconceptions == [] and r.miss_reasons == [] and r.partial_scores == {}
    assert r.item_type == "" and r.suggested_quality == 4


def test_grade_answer_backwards_compatible():
    r = grade_answer("Force equals mass times acceleration", "Force equals mass times acceleration")
    assert r.verdict == "correct" and r.coverage == 1.0 and r.miss_reasons == []


def test_grade_answer_records_misconception_and_reasons():
    r = grade_answer("The current gets used up by the bulb",
                     "The same current flows through every element of a series circuit",
                     item_type="quiz_frq")
    assert r.verdict == "incorrect"
    assert r.misconceptions == ["current-used-up"]
    assert "wrong_concept" in r.miss_reasons
    assert r.item_type == "quiz_frq"


def test_misconception_caps_correct_at_partial():
    ref = "Current through a resistor is the same entering and leaving"
    user = "Current through a resistor is the same entering and leaving, but some current is used up"
    assert grade_answer(user, ref, detect=False).verdict == "correct"
    r = grade_answer(user, ref)
    assert r.verdict == "partial" and r.misconceptions == ["current-used-up"]


def test_empty_answer():
    r = grade_answer("", "voltage equals current times resistance")
    assert r.verdict == "incorrect" and r.miss_reasons == ["missing_keyword"]


def test_grade_rubric_partial_scores():
    r = grade_rubric("Kirchhoff's current law: current into a node equals current out",
                     {"kcl": "current into node equals current out of node",
                      "kvl": "sum of voltage drops around a loop is zero"})
    assert r.partial_scores["kcl"] == 1.0
    assert r.partial_scores["kvl"] == 0.0
    assert r.coverage == 0.5 and r.verdict == "partial"
    assert "partial_match" in r.miss_reasons
