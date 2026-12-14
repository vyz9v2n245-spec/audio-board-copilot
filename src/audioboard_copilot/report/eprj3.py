"""`.eprj3` 工程摘要与检查报告。"""

from __future__ import annotations

import json

from ..eda import DrcResult
from ..eprj3 import Eprj3Project, ProjectDiff
from ..fixplan import render_fix_plan_section
from ..rules import RuleResult, RuleStatus


def render_project(project: Eprj3Project) -> str:
    lines: list[str] = [
        f"# .eprj3 工程：{project.name}",
        "",
        "| 项目 | 值 |",
        "|---|---|",
        f"| 索引文件 | {project.index_file} |",
        f"| 格式 | {project.format or '-'} |",
        f"| 板子 | {', '.join(project.boards) or '-'} |",
        f"| 原理图页 | {len(project.pages)} |",
        f"| PCB | {len(project.pcbs)} |",
    ]

    if project.warnings:
        lines += ["", "## 警告", ""]
        for warning in project.warnings:
            lines.append(f"- {warning}")

    for page in project.pages:
        lines += [
            "",
            f"## 原理图：{page.file.parent.name} / {page.name}",
            "",
            f"- 器件 {len(page.components)}，网络 {len(page.nets)}，"
            f"导线组 {page.wire_count}，网络标签 {page.net_label_count}",
            f"- 板子：{page.board or '-'}",
            f"- 文件：{page.file}",
            "",
            "### 器件",
            "",
            "| Ref | 名称 | 供应商编号 | 制造商 | 封装 |",
            "|---|---|---|---|---|",
        ]
        for component in page.components:
            lines.append(
                f"| {component.ref} | {component.name} | "
                f"{component.supplier_part or '-'} | "
                f"{component.manufacturer or '-'} | "
                f"{component.footprint or '-'} |"
            )

        lines += ["", "### 网络", "", "| 网络 | 引脚 |", "|---|---|"]
        for net, members in page.nets.items():
            lines.append(f"| {net} | {', '.join(members)} |")

    for pcb in project.pcbs:
        outline = (
            f"{pcb.outline_mm[0]:g} × {pcb.outline_mm[1]:g} mm"
            if pcb.outline_mm
            else "-"
        )
        lines += [
            "",
            f"## PCB：{pcb.name}",
            "",
            f"- 器件 {len(pcb.components)}，网络 {pcb.net_count}，"
            f"走线 {pcb.track_count}，过孔 {pcb.via_count}，"
            f"覆铜 {len(pcb.pours)}，板框 {outline}",
            f"- 板子：{pcb.board or '-'}",
            f"- 文件：{pcb.file}",
            "",
            "### 器件",
            "",
            "| Ref | 名称 | 封装 | 层 | 位置 | 焊盘 |",
            "|---|---|---|---|---|---|",
        ]
        for component in pcb.components:
            lines.append(
                f"| {component.ref} | {component.name or '-'} | "
                f"{component.footprint or '-'} | {component.layer} | "
                f"({component.x:g}, {component.y:g}) | {component.pad_count} |"
            )

        if pcb.tracks_by_net:
            lines += ["", "### 走线分布", "", "| 网络 | 走线段数 |", "|---|---|"]
            for net, count in pcb.tracks_by_net.items():
                lines.append(f"| {net} | {count} |")

    return "\n".join(lines)


def render_project_check(
    project: Eprj3Project,
    results: list[RuleResult],
    fix_plan: list[dict[str, object]] | None = None,
) -> str:
    counts = {status: 0 for status in RuleStatus}
    for result in results:
        counts[result.status] += 1

    fail_count = counts[RuleStatus.FAIL]
    unknown_count = counts[RuleStatus.UNKNOWN]
    if fail_count:
        conclusion = f"不通过：{fail_count} 条 FAIL"
    elif unknown_count:
        conclusion = f"通过：{unknown_count} 条 UNKNOWN 需要人工确认"
    else:
        conclusion = "通过：全部规则 PASS"

    lines = [
        f"# 工程检查报告：{project.name}",
        "",
        f"- 索引：{project.index_file}",
        f"- 原理图页：{len(project.pages)}，PCB：{len(project.pcbs)}",
        f"- 规则：{len(results)} 条，PASS {counts[RuleStatus.PASS]}，"
        f"FAIL {counts[RuleStatus.FAIL]}，UNKNOWN {counts[RuleStatus.UNKNOWN]}",
        f"- 结论：{conclusion}",
        "",
        "## 规则结果",
        "",
        "| 规则 | 标题 | 结果 | 说明 |",
        "|---|---|---|---|",
    ]
    for result in results:
        lines.append(
            f"| {result.rule_id} | {result.title} | {result.status.value} | "
            f"{result.message} |"
        )

    lines += ["", "## 规则详情"]
    for result in results:
        lines += ["", f"### {result.rule_id} {result.title} — {result.status.value}", ""]
        lines.append(result.message)
        if result.evidence:
            lines.append("")
            for item in result.evidence:
                lines.append(f"- {item}")

    lines += render_fix_plan_section(fix_plan or [])

    if project.warnings:
        lines += ["", "## 工程警告", ""]
        for warning in project.warnings:
            lines.append(f"- {warning}")

    return "\n".join(lines)


def render_drc(project_name: str, result: DrcResult) -> str:
    status = "PASS" if result.passed else "FAIL"
    lines = [
        f"# DRC 检查：{project_name}",
        "",
        f"- 板子：{result.board or '-'}",
        f"- PCB：{result.pcb or '-'}",
        f"- 结果：{status}",
        f"- 违规项：{len(result.details)}",
    ]
    if result.details:
        lines += ["", "## 违规详情", ""]
        for item in result.details:
            if isinstance(item, str):
                lines.append(f"- {item}")
            else:
                lines.append(f"- `{json.dumps(item, ensure_ascii=False)}`")
    return "\n".join(lines)


def render_drc_batch(project_name: str, results: list[DrcResult]) -> str:
    lines = [f"# DRC 检查：{project_name}", ""]
    for result in results:
        status = "PASS" if result.passed else "FAIL"
        lines += [
            f"## {result.board or '-'} / {result.pcb or '-'}",
            "",
            f"- 结果：{status}",
            f"- 违规项：{len(result.details)}",
        ]
        if result.details:
            lines.append("")
            for item in result.details:
                if isinstance(item, str):
                    lines.append(f"- {item}")
                else:
                    lines.append(f"- `{json.dumps(item, ensure_ascii=False)}`")
        lines.append("")
    return "\n".join(lines).rstrip()


def _outline_text(outline: tuple[float, float] | None) -> str:
    if not outline:
        return "-"
    return f"{outline[0]:g} × {outline[1]:g} mm"


def _render_changed_components(changes) -> list[str]:
    lines: list[str] = []
    for change in changes:
        lines.append(f"~ {change.ref}")
        for item in change.fields:
            lines.append(f"    {item.field}: {item.old or '-'} -> {item.new or '-'}")
    return lines


def render_project_diff(diff: ProjectDiff) -> str:
    lines = [
        "# 工程差异",
        "",
        f"- 旧：{diff.old_name}",
        f"- 新：{diff.new_name}",
    ]
    if not diff.has_changes:
        lines += ["", "两个工程无差异。"]
        return "\n".join(lines)

    if diff.components_added or diff.components_removed or diff.components_changed:
        lines += ["", "## 器件"]
        for ref in diff.components_added:
            lines.append(f"+ {ref}")
        for ref in diff.components_removed:
            lines.append(f"- {ref}")
        lines += _render_changed_components(diff.components_changed)
    else:
        lines += ["", "## 器件", "", "无变化"]

    if diff.nets_added or diff.nets_removed or diff.nets_changed:
        lines += ["", "## 网络"]
        for net in diff.nets_added:
            lines.append(f"+ {net}")
        for net in diff.nets_removed:
            lines.append(f"- {net}")
        for change in diff.nets_changed:
            lines.append(f"~ {change.net}")
            if change.added_pins:
                lines.append(f"    新增引脚: {', '.join(change.added_pins)}")
            if change.removed_pins:
                lines.append(f"    移除引脚: {', '.join(change.removed_pins)}")

    if (
        diff.pcb_components_added
        or diff.pcb_components_removed
        or diff.pcb_components_changed
    ):
        lines += ["", "## PCB 器件"]
        for ref in diff.pcb_components_added:
            lines.append(f"+ {ref}")
        for ref in diff.pcb_components_removed:
            lines.append(f"- {ref}")
        lines += _render_changed_components(diff.pcb_components_changed)
    else:
        lines += ["", "## PCB 器件", "", "无变化"]

    lines += [
        "",
        "## PCB 统计",
        "",
        f"- 走线：{diff.track_count[0]} -> {diff.track_count[1]}",
        f"- 过孔：{diff.via_count[0]} -> {diff.via_count[1]}",
        f"- 板框：{_outline_text(diff.outline_mm[0])} -> "
        f"{_outline_text(diff.outline_mm[1])}",
    ]
    if diff.track_width_changes:
        lines += ["", "## 走线宽度"]
        for change in diff.track_width_changes:
            old = "、".join(f"{value:g}" for value in change.old_widths)
            new = "、".join(f"{value:g}" for value in change.new_widths)
            lines.append(
                f"~ {change.net or '（无网络）'}：旧 {old} mil -> 新 {new} mil"
            )
    return "\n".join(lines)
