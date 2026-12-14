"""模型兼容性验证的纯本地部分：预期值必须和工具真实输出对得上。"""

import json
import shutil
from pathlib import Path

from scripts.demo_sequence import narrow_track
from scripts.model_compat import _grade, _parse_json
from audioboard_copilot.eprj3 import load_eprj3
from audioboard_copilot.rules import run_project_rules

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "eprj3" / "555呼吸灯板"
EXPECTED = ROOT / "model_compat" / "expected.json"


def test_expected_matches_real_tool_output(tmp_path: Path) -> None:
    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
    good = run_project_rules(load_eprj3(FIXTURE))
    assert all(result.status.value == "PASS" for result in good)
    assert len(good) == expected["good_pass_count"]

    broken_dir = tmp_path / "broken"
    shutil.copytree(FIXTURE, broken_dir)
    narrow_track(broken_dir)
    broken = run_project_rules(load_eprj3(broken_dir))
    fails = [result for result in broken if result.status.value == "FAIL"]
    assert [result.rule_id for result in fails] == expected["broken_fail_rules"]
    assert "0.076" in fails[0].evidence[0]
    assert "0.15" in fails[0].evidence[0]


def test_grade_accepts_correct_but_not_wrong_answer() -> None:
    good_calls = [{"name": "check_project"}, {"name": "check_project"}]
    answer = _parse_json(
        '```json\n{"good_status":"PASS","good_pass_count":31,'
        '"broken_status":"FAIL","broken_fail_rules":["P18"],'
        '"broken_measured_mm":0.076,"broken_limit_mm":0.15}\n```'
    )
    checks, passed = _grade(answer, good_calls)
    assert passed and all(checks.values())

    wrong = dict(answer, broken_fail_rules=["P18", "P01"], broken_measured_mm=0.3)
    checks, passed = _grade(wrong, good_calls)
    assert not passed
    assert not checks["broken_fail_rules 仅 P18"]
    assert not checks["实测值 0.076 mm"]

    _, passed_no_tools = _grade(answer, [])
    assert not passed_no_tools
