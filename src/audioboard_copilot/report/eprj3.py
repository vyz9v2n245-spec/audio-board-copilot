"""`.eprj3` 工程摘要报告。"""

from __future__ import annotations

from ..eprj3 import Eprj3Project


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
            "| Ref | 名称 | 封装 | 层 | 位置 |",
            "|---|---|---|---|---|",
        ]
        for component in pcb.components:
            lines.append(
                f"| {component.ref} | {component.name or '-'} | "
                f"{component.footprint or '-'} | {component.layer} | "
                f"({component.x:g}, {component.y:g}) |"
            )

        if pcb.tracks_by_net:
            lines += ["", "### 走线分布", "", "| 网络 | 走线段数 |", "|---|---|"]
            for net, count in pcb.tracks_by_net.items():
                lines.append(f"| {net} | {count} |")

    return "\n".join(lines)
