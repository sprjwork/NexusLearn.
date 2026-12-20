"""G5(b): proposition graph loading, validation and traversal."""
import json

import pytest

from data.keys import make_topic_id
from data.propositions import (
    LESSONS_DIR, PROPOSITION_TYPES, Proposition, PropositionGraph, default_graph,
    get_next_unlearned, get_prerequisites, get_unlocked_topics,
)


def _p(pid, prereqs=(), topic="T", subject="PHY", ptype="definition"):
    return Proposition(pid, f"text of {pid}", list(prereqs), topic, subject, ptype)


@pytest.fixture
def graph():
    #   a ──> b ──> d (topic U)
    #    \         ^
    #     └─> c ──┘        e (independent)
    return PropositionGraph([
        _p("a"), _p("b", ["a"]), _p("c", ["a"]), _p("d", ["b", "c"], topic="U"), _p("e"),
    ])


# --- construction / validation ------------------------------------------------

def test_from_dict_applies_default_subject_and_fields():
    g = PropositionGraph.from_dict({"subject": "PHY", "propositions": [
        {"id": "x", "text": "X", "topic": "Vectors", "type": "theorem", "title": "Ex",
         "explanation": "why", "example": "eg", "check": {"kind": "mcq"}}]})
    p = g.get("x")
    assert (p.subject, p.type, p.title, p.explanation, p.example) == \
        ("PHY", "theorem", "Ex", "why", "eg")
    assert p.check == {"kind": "mcq"} and p.predict is None
    assert p.topic_id == make_topic_id("PHY", "Vectors")


@pytest.mark.parametrize("bad, msg", [
    ({"id": "x", "text": "X"}, "missing"),
    ({"id": "x", "text": "X", "topic": "T", "type": "lemma"}, "type must be"),
])
def test_bad_proposition_dicts_rejected(bad, msg):
    with pytest.raises(ValueError, match=msg):
        Proposition.from_dict(bad, "PHY")


def test_duplicate_ids_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        PropositionGraph([_p("a"), _p("a")])


def test_unknown_prerequisite_rejected():
    with pytest.raises(ValueError, match="unknown prerequisite"):
        PropositionGraph([_p("a", ["ghost"])])


def test_self_prerequisite_rejected():
    with pytest.raises(ValueError, match="itself"):
        PropositionGraph([_p("a", ["a"])])


def test_cycle_rejected():
    with pytest.raises(ValueError, match="cycle"):
        PropositionGraph([_p("a", ["c"]), _p("b", ["a"]), _p("c", ["b"])])


def test_from_json_and_load_dir(tmp_path):
    data = {"subject": "MTH", "propositions": [
        {"id": "m1", "text": "one", "topic": "Limits"},
        {"id": "m2", "text": "two", "topic": "Limits", "prerequisites": ["m1"]}]}
    (tmp_path / "math.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "notes.txt").write_text("ignored", encoding="utf-8")
    g = PropositionGraph.load_dir(str(tmp_path))
    assert [p.id for p in g] == ["m1", "m2"]
    assert PropositionGraph.from_json(str(tmp_path / "math.json")).get("m2").subject == "MTH"


def test_load_dir_missing_directory_is_empty(tmp_path):
    assert len(PropositionGraph.load_dir(str(tmp_path / "nope"))) == 0


def test_merge_rejects_cross_file_duplicates():
    with pytest.raises(ValueError, match="duplicate"):
        PropositionGraph([_p("a")]).merge(PropositionGraph([_p("a")]))


def test_load_dir_resolves_cross_file_prerequisites(tmp_path):
    # "a_phys" sorts first but depends on a proposition defined in "b_math"
    (tmp_path / "a_phys.json").write_text(json.dumps({"subject": "PHY", "propositions": [
        {"id": "p1", "text": "uses calc", "topic": "Kinematics", "prerequisites": ["m1"]}]}),
        encoding="utf-8")
    (tmp_path / "b_math.json").write_text(json.dumps({"subject": "MTH", "propositions": [
        {"id": "m1", "text": "derivative", "topic": "Derivatives"}]}), encoding="utf-8")
    g = PropositionGraph.load_dir(str(tmp_path))
    assert get_prerequisites("p1", g) == ["m1"]
    assert get_unlocked_topics("m1", g) == ["Kinematics"]


def test_load_dir_still_rejects_dangling_prerequisites(tmp_path):
    (tmp_path / "x.json").write_text(json.dumps({"subject": "PHY", "propositions": [
        {"id": "p1", "text": "t", "topic": "T", "prerequisites": ["ghost"]}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown prerequisite"):
        PropositionGraph.load_dir(str(tmp_path))


# --- lookup / traversal -------------------------------------------------------

def test_get_unknown_raises_keyerror(graph):
    with pytest.raises(KeyError):
        graph.get("ghost")


def test_topological_order_respects_edges_and_file_order(graph):
    order = graph.topological_order()
    assert order == ["a", "b", "c", "d", "e"]
    for p in graph:
        for q in p.prerequisites:
            assert order.index(q) < order.index(p.id)


def test_topological_order_of_subset_ignores_outside_edges(graph):
    assert graph.topological_order({"d", "b"}) == ["b", "d"]


def test_dependents(graph):
    assert graph.dependents("a") == ["b", "c"]
    assert graph.dependents("d") == []


def test_get_prerequisites_is_transitive_and_teachable_order(graph):
    assert get_prerequisites("d", graph) == ["a", "b", "c"]
    assert get_prerequisites("b", graph) == ["a"]
    assert get_prerequisites("a", graph) == []


def test_get_next_unlearned_without_learned_set(graph):
    # b and c each depend only on a; d needs b AND c
    assert get_next_unlearned("a", graph) == ["b", "c"]
    assert get_next_unlearned("b", graph) == []


def test_get_next_unlearned_with_learned_set(graph):
    assert get_next_unlearned("b", graph, learned={"a", "c"}) == ["d"]
    # already-learned dependents are not "next"
    assert get_next_unlearned("a", graph, learned={"b"}) == ["c"]


def test_get_unlocked_topics_lists_other_topics_only(graph):
    assert get_unlocked_topics("a", graph) == ["U"]
    assert get_unlocked_topics("d", graph) == []


def test_for_topic_and_topics(graph):
    assert [p.id for p in graph.for_topic("PHY 2048 — Physics I", "t")] == ["a", "b", "c", "e"]
    assert graph.topics("PHY") == ["T", "U"]
    assert graph.topics("MTH") == []
    assert not graph.has_topic("PHY", "nope")


def test_topic_aliases_resolve_to_canonical_topic():
    g = PropositionGraph.from_dict({"subject": "PHY",
                                    "topic_aliases": {"Newton's Laws": ["Forces"]},
                                    "propositions": [{"id": "f", "text": "F", "topic": "Newton's Laws"}]})
    assert [p.id for p in g.for_topic("PHY 2048", "Forces")] == ["f"]
    assert g.resolve_topic_id("PHY", "Forces") == make_topic_id("PHY", "Newton's Laws")


# --- bundled physics data -----------------------------------------------------

def test_bundled_physics_graph_loads_and_is_valid():
    g = default_graph(reload=True)
    assert len(g) >= 8
    assert all(p.type in PROPOSITION_TYPES for p in g)
    newton = g.for_topic("PHY 2048", "Newton's Laws")
    assert len(newton) >= 5
    # every proposition type is represented in the Newton's Laws example
    assert {p.type for p in newton} == set(PROPOSITION_TYPES)


def test_bundled_newton_second_law_depends_on_kinematics_and_vectors():
    g = default_graph()
    pre = get_prerequisites("phy.newton.second-law", g)
    assert "phy.kinematics.acceleration" in pre
    assert "phy.vectors.vector-quantity" in pre
    assert pre.index("phy.newton.force") < pre.index("phy.newton.first-law")
    assert get_unlocked_topics("phy.vectors.vector-quantity", g) == ["Kinematics", "Newton's Laws"]


def test_bundled_every_proposition_has_teach_material():
    for p in default_graph():
        assert p.title and p.text and p.explanation and p.example, p.id


def test_lessons_dir_points_at_bundled_data():
    assert LESSONS_DIR.endswith("lessons")
