from pathlib import Path

from audioboard_copilot.diff import diff_specs, is_empty
from audioboard_copilot.spec import load_spec

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "specs"


def test_identical_specs_have_no_diff() -> None:
    old = load_spec(FIXTURES / "case2_measurement.yaml")
    new = load_spec(FIXTURES / "case2_measurement.yaml")
    diff = diff_specs(old, new)
    assert is_empty(diff)


def test_swap_diff_detects_changes() -> None:
    old = load_spec(FIXTURES / "case2_measurement.yaml")
    new = load_spec(FIXTURES / "case3_measurement_swap.yaml")
    diff = diff_specs(old, new)

    assert set(diff["components"]["added"]) == {"U5", "J1"}
    changed_refs = {item["name"] for item in diff["components"]["changed"]}
    assert {"U1", "MK1", "U2", "U3", "U4"} <= changed_refs
    assert diff["rails"]["added"] == ["5V_A"]
    assert {"LINE_OUT", "HP_OUT"} <= set(diff["connections"]["added"])
