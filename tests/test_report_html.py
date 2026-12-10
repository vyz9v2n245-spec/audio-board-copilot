from pathlib import Path

from audioboard_copilot.eprj3 import load_eprj3
from audioboard_copilot.fixplan import build_fix_plan
from audioboard_copilot.report.html import render_project_check_html
from audioboard_copilot.rules import RuleResult, RuleStatus, run_project_rules

FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
)


def test_html_report_contains_summary_and_rules() -> None:
    project = load_eprj3(FIXTURE)
    results = run_project_rules(project)
    html = render_project_check_html(project, results, build_fix_plan(results))
    assert "<!DOCTYPE html>" in html
    assert "555呼吸灯板" in html
    assert "A06" in html
    assert "PASS" in html
    assert "<svg" in html
    assert "板图" in html
    assert "顶层走线" in html


def test_html_report_escapes_evidence() -> None:
    project = load_eprj3(FIXTURE)
    results = [
        RuleResult(
            rule_id="P02",
            title="电源脚去耦",
            status=RuleStatus.FAIL,
            message="发现 1 处问题",
            evidence=("<script>alert(1)</script>",),
        )
    ]
    html = render_project_check_html(project, results, build_fix_plan(results))
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "修复建议" in html
