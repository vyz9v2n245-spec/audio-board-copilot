from audioboard_copilot.rule_impact import build_rule_impact, render_rule_impact
from audioboard_copilot.rules import RuleResult, RuleStatus


def _result(
    rule_id: str, status: RuleStatus, message: str = "msg"
) -> RuleResult:
    return RuleResult(
        rule_id=rule_id,
        title=f"规则 {rule_id}",
        status=status,
        message=message,
    )


def test_rule_impact_classifies_changes() -> None:
    old = [
        _result("P01", RuleStatus.PASS),
        _result("P02", RuleStatus.FAIL, "旧失败"),
        _result("P03", RuleStatus.FAIL, "一直失败"),
        _result("P04", RuleStatus.PASS),
    ]
    new = [
        _result("P01", RuleStatus.FAIL, "新失败"),
        _result("P02", RuleStatus.PASS),
        _result("P03", RuleStatus.FAIL, "一直失败"),
        _result("P04", RuleStatus.PASS),
    ]
    impact = build_rule_impact(old, new)
    assert impact["summary"] == {
        "new_failures": 1,
        "fixed": 1,
        "still_failing": 1,
    }
    assert impact["new_failures"][0]["rule_id"] == "P01"
    assert impact["new_failures"][0]["old_status"] == "PASS"
    assert impact["new_failures"][0]["new_status"] == "FAIL"
    assert impact["fixed"][0]["rule_id"] == "P02"
    assert impact["still_failing"][0]["rule_id"] == "P03"


def test_rule_impact_no_changes() -> None:
    results = [_result("P01", RuleStatus.PASS)]
    impact = build_rule_impact(results, results)
    assert impact["summary"] == {
        "new_failures": 0,
        "fixed": 0,
        "still_failing": 0,
    }
    text = render_rule_impact(impact)
    assert "两次检查没有规则 FAIL 变化" in text


def test_rule_impact_markdown_contains_tables() -> None:
    old = [_result("P02", RuleStatus.PASS)]
    new = [_result("P02", RuleStatus.FAIL, "去耦缺失")]
    text = render_rule_impact(build_rule_impact(old, new))
    assert "## 规则影响" in text
    assert "新增 FAIL" in text
    assert "P02" in text
    assert "去耦缺失" in text
