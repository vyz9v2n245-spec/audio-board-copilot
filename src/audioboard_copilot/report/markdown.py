"""Markdown 报告渲染。"""

from __future__ import annotations

import hashlib
from pathlib import Path

from ..fixplan import render_fix_plan_section
from ..rules import RuleResult, RuleStatus
from ..spec import STAGE_LABELS, BoardSpec


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def _stage_label(spec: BoardSpec) -> str:
    return f"{spec.board.stage.value}（{STAGE_LABELS[spec.board.stage]}）"


def _render_board_sections(spec: BoardSpec) -> list[str]:
    lines: list[str] = []

    lines += ["## 器件清单", "", "| Ref | 角色 | 型号/模块 | 封装 | 供电轨 | IO 电平 |", "|---|---|---|---|---|---|"]
    for component in spec.components:
        rails = ", ".join(component.supply_rails) or "-"
        io = f"{component.io_voltage_v:g} V" if component.io_voltage_v else "-"
        lines.append(
            f"| {component.ref} | {component.role.value} | {component.part} | "
            f"{component.package or '-'} | {rails} | {io} |"
        )

    lines += ["", "## 电源", "", "| 名称 | 类型 | 电压 | 电流上限 | 来源 |", "|---|---|---|---|---|"]
    for item in spec.power.inputs:
        limit = f"{item.max_current_a:g} A" if item.max_current_a else "-"
        lines.append(f"| {item.name} | 输入 | {item.voltage_v:g} V | {limit} | - |")
    for rail in spec.power.rails:
        limit = f"{rail.max_current_a:g} A" if rail.max_current_a else "-"
        lines.append(
            f"| {rail.name} | 电源轨 | {rail.voltage_v:g} V | {limit} | {rail.source or '-'} |"
        )

    if spec.connections:
        lines += ["", "## 接口连接", "", "| 网络 | 类型 | 电平 | 端点 |", "|---|---|---|---|"]
        for connection in spec.connections:
            level = f"{connection.voltage_v:g} V" if connection.voltage_v else "-"
            endpoints = ", ".join(
                f"{endpoint.ref}" + (f".{endpoint.pin}" if endpoint.pin else "")
                for endpoint in connection.endpoints
            )
            lines.append(
                f"| {connection.net} | {connection.type.value} | {level} | {endpoints} |"
            )

    return lines


def render_inspect(spec: BoardSpec, spec_path: Path | None = None) -> str:
    lines = [
        f"# 板级摘要：{spec.board.name}",
        "",
        "| 项目 | 值 |",
        "|---|---|",
        f"| 版本 | {spec.board.revision} |",
        f"| 阶段 | {_stage_label(spec)} |",
        f"| 器件数 | {len(spec.components)} |",
        f"| 连接数 | {len(spec.connections)} |",
    ]
    if spec.board.description:
        lines.append(f"| 说明 | {spec.board.description} |")
    if spec_path is not None:
        lines.append(f"| spec | {spec_path} |")
        lines.append(f"| SHA-256 | `{file_sha256(spec_path)[:16]}…` |")

    lines.append("")
    lines += _render_board_sections(spec)
    return "\n".join(lines)


def render_check(
    spec: BoardSpec,
    results: list[RuleResult],
    spec_path: Path | None = None,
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
        f"# 设计检查报告：{spec.board.name}",
        "",
        f"- 阶段：{_stage_label(spec)}",
        f"- 规则：{len(results)} 条，PASS {counts[RuleStatus.PASS]}，"
        f"FAIL {counts[RuleStatus.FAIL]}，UNKNOWN {counts[RuleStatus.UNKNOWN]}",
        f"- 结论：{conclusion}",
    ]
    if spec_path is not None:
        lines.append(f"- spec：{spec_path}")
        lines.append(f"- spec SHA-256：`{file_sha256(spec_path)[:16]}…`")

    lines += [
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
    lines += [""]
    lines += _render_board_sections(spec)
    return "\n".join(lines)
