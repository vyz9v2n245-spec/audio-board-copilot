from pathlib import Path

from audioboard_copilot.rules import RuleStatus, run_all_rules
from audioboard_copilot.spec import load_spec

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "specs"


def _fail_ids(spec_path: Path) -> set[str]:
    spec = load_spec(spec_path)
    return {
        result.rule_id
        for result in run_all_rules(spec)
        if result.status is RuleStatus.FAIL
    }


def test_case1_passes() -> None:
    assert _fail_ids(FIXTURES / "case1_validation.yaml") == set()


def test_case2_passes() -> None:
    assert _fail_ids(FIXTURES / "case2_measurement.yaml") == set()


def test_case3_passes() -> None:
    assert _fail_ids(FIXTURES / "case3_measurement_swap.yaml") == set()


def test_invalid_case_reports_level_and_decoupling() -> None:
    fail_ids = _fail_ids(FIXTURES / "case1_invalid_level.yaml")
    assert "R03" in fail_ids
    assert "R04" in fail_ids


def test_measurement_requires_preamp() -> None:
    spec = load_spec(FIXTURES / "case2_measurement.yaml")
    spec = spec.model_copy(
        update={
            "components": [
                component for component in spec.components if component.role.value != "preamp"
            ]
        }
    )
    results = {result.rule_id: result for result in run_all_rules(spec)}
    assert results["R06"].status is RuleStatus.FAIL
