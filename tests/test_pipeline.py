from src.cleaning import clean, load_raw, describe
from src.process import build_tree, extract_json


def test_cleaning_invariants():
    ev, anom = clean(load_raw())
    assert ev["case:concept:name"].nunique() == 1788
    assert ev["concept:name"].nunique() == 12
    assert not ev.duplicated(["case:concept:name", "concept:name", "time:timestamp"]).any()
    assert ev.isna().sum().sum() == 0
    assert "TEST_SYSTEME" not in set(ev["concept:name"])


def test_tree_validation():
    acts = {"A", "B"}
    ok = build_tree({"operator": "sequence", "children": [{"activity": "A"}, {"activity": "B"}]}, acts)
    assert ok.ok and not ok.n_errors
    bad = build_tree({"operator": "sequence", "children": [{"activity": "A"}, {"activity": "Z"}]}, acts)
    assert bad.unknown_activities == ["Z"] and bad.missing_activities == ["B"]
    assert not build_tree({"operator": "nope", "children": [{"activity": "A"}]}, acts).ok


def test_extract_json_from_markdown():
    assert extract_json('Voici :\n```json\n{"a": {"b": 1}}\n```') == {"a": {"b": 1}}

