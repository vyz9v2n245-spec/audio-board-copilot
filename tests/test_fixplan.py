from pathlib import Path

from audioboard_copilot.eprj3 import load_eprj3
from audioboard_copilot.fixplan import build_fix_plan, suggestion_for
from audioboard_copilot.report.eprj3 import render_project_check
from audioboard_copilot.rules import RuleResult, RuleStatus

FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
)


def test_fix_plan_only_contains_failures() -> None:
    results = [
        RuleResult(
            rule_id="P02",
            title="电源脚去耦",
            status=RuleStatus.FAIL,
            message="发现 1 个电源脚缺少去耦电容",
            evidence=("U1.8 BAT_P 没有去耦电容到 GND",),
        ),
        RuleResult(
            rule_id="P01",
            title="BOM 完整性",
            status=RuleStatus.PASS,
            message="齐全",
        ),
    ]
    plan = build_fix_plan(results)
    assert len(plan) == 1
    assert plan[0]["rule_id"] == "P02"
    assert "去耦" in str(plan[0]["suggestion"])
    assert plan[0]["evidence"] == ["U1.8 BAT_P 没有去耦电容到 GND"]


def test_audio_rule_has_specific_suggestion() -> None:
    assert "5 mm" in suggestion_for("A01")
    assert "AGND" in suggestion_for("A04")
    assert "I2S" in suggestion_for("A05")


def test_project_report_contains_fix_section() -> None:
    project = load_eprj3(FIXTURE)
    results = [
        RuleResult(
            rule_id="A01",
            title="音频电源就近去耦",
            status=RuleStatus.FAIL,
            message="发现 1 个音频电源脚的去耦电容过远",
            evidence=("PCB: U9.8 最近去耦电容 12.00 mm > 5 mm",),
        )
    ]
    text = render_project_check(project, results, build_fix_plan(results))
    assert "## 修复建议" in text
    assert "5 mm" in text
    assert "U9.8" in text
