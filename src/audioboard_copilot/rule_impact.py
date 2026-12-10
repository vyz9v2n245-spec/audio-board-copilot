"""规则影响：比较两次工程检查的规则状态变化。

用于换主控、换 codec、换料后的复验：不只列器件/网络差异，而是直接说明
这次改版新增了哪些 FAIL、修好了哪些、还有哪些没动。
"""

from __future__ import annotations

from .rules import RuleResult, RuleStatus


def _change(result: RuleResult | None, old: RuleResult | None = None) -> dict:
    return {
        "rule_id": result.rule_id,
        "title": result.title,
        "old_status": old.status.value if old else None,
        "new_status": result.status.value,
        "message": result.message,
        "evidence": list(result.evidence),
    }


def build_rule_impact(
    old_results: list[RuleResult], new_results: list[RuleResult]
) -> dict:
    old_map = {result.rule_id: result for result in old_results}
    new_map = {result.rule_id: result for result in new_results}
    rule_ids = sorted(set(old_map) | set(new_map))

    new_failures: list[dict] = []
    fixed: list[dict] = []
    still_failing: list[dict] = []
    status_changes: list[dict] = []

    for rule_id in rule_ids:
        old = old_map.get(rule_id)
        new = new_map.get(rule_id)
        old_fail = old is not None and old.status is RuleStatus.FAIL
        new_fail = new is not None and new.status is RuleStatus.FAIL

        if old_fail and new_fail:
            still_failing.append(_change(new, old))
        if new_fail and not old_fail and new is not None:
            new_failures.append(_change(new, old))
        if old_fail and not new_fail and new is not None:
            fixed.append(_change(new, old))
        if new is not None and old is not None and old.status is not new.status:
            status_changes.append(_change(new, old))

    return {
        "summary": {
            "new_failures": len(new_failures),
            "fixed": len(fixed),
            "still_failing": len(still_failing),
        },
        "new_failures": new_failures,
        "fixed": fixed,
        "still_failing": still_failing,
        "status_changes": status_changes,
    }


def _table(title: str, changes: list[dict]) -> list[str]:
    if not changes:
        return []
    lines = [
        "",
        f"### {title}",
        "",
        "| 规则 | 标题 | 旧状态 | 新状态 | 说明 |",
        "|---|---|---|---|---|",
    ]
    for change in changes:
        message = str(change["message"]).replace("|", "\\|")
        lines.append(
            f"| {change['rule_id']} | {change['title']} | "
            f"{change['old_status'] or '-'} | {change['new_status']} | {message} |"
        )
    return lines


def render_rule_impact(impact: dict) -> str:
    summary = impact["summary"]
    lines = [
        "",
        "## 规则影响",
        "",
        f"- 新增 FAIL：{summary['new_failures']} 条",
        f"- 已修复：{summary['fixed']} 条",
        f"- 仍失败：{summary['still_failing']} 条",
    ]
    lines += _table("新增 FAIL", impact["new_failures"])
    lines += _table("已修复", impact["fixed"])
    lines += _table("仍失败", impact["still_failing"])
    if not (
        impact["new_failures"] or impact["fixed"] or impact["still_failing"]
    ):
        lines += ["", "两次检查没有规则 FAIL 变化。"]
    return "\n".join(lines)
