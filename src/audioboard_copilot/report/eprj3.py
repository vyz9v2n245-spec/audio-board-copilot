"""`.eprj3` 工程摘要与检查报告。"""

from __future__ import annotations

import json

from ..eda import DrcResult
from ..eprj3 import Eprj3Project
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
            f"走线 {pcb.track_count}，过孔 {pcb.via_count}，板框 {outline}",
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


def render_project_check(project: Eprj3Project, results: list[RuleResult]) -> str:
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
