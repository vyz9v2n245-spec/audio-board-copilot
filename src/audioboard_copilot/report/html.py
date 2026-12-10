"""自包含 HTML 检查报告，便于演示和评审查看。"""

from __future__ import annotations

from datetime import datetime
from html import escape

from .. import __version__
from ..eprj3 import Eprj3Project
from ..rules import RuleResult, RuleStatus

_CSS = """
:root {
  --bg: #f4f6f9;
  --card: #ffffff;
  --text: #1c2430;
  --muted: #5d6b7a;
  --line: #e3e8ef;
  --pass: #1a7f4b;
  --pass-bg: #e7f6ed;
  --fail: #b42318;
  --fail-bg: #fdecea;
  --unknown: #8a6100;
  --unknown-bg: #fff6dd;
}
* { box-sizing: border-box; }
body {
  margin: 0; padding: 32px 20px 56px;
  background: var(--bg); color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif;
  line-height: 1.6;
}
.wrap { max-width: 1100px; margin: 0 auto; }
header { margin-bottom: 24px; }
h1 { margin: 0 0 6px; font-size: 28px; letter-spacing: -0.02em; }
.meta { color: var(--muted); font-size: 14px; word-break: break-all; }
.cards { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin: 20px 0 26px; }
.card { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px; }
.card .label { color: var(--muted); font-size: 13px; }
.card .value { font-size: 26px; font-weight: 700; margin-top: 2px; }
.card.pass .value { color: var(--pass); }
.card.fail .value { color: var(--fail); }
.card.unknown .value { color: var(--unknown); }
section { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 20px 22px; margin-bottom: 18px; }
h2 { font-size: 18px; margin: 0 0 12px; }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { color: var(--muted); font-weight: 600; font-size: 13px; }
.badge { display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 12px; font-weight: 700; }
.badge.pass { color: var(--pass); background: var(--pass-bg); }
.badge.fail { color: var(--fail); background: var(--fail-bg); }
.badge.unknown { color: var(--unknown); background: var(--unknown-bg); }
.rule { border-left: 3px solid var(--line); padding: 12px 0 12px 16px; margin: 14px 0; }
.rule.pass { border-left-color: var(--pass); }
.rule.fail { border-left-color: var(--fail); }
.rule.unknown { border-left-color: var(--unknown); }
.rule h3 { margin: 0 0 4px; font-size: 15px; }
.rule p { margin: 4px 0; }
ul { margin: 6px 0 0 20px; padding: 0; }
li { margin: 2px 0; word-break: break-word; }
.legend { display: flex; gap: 14px; flex-wrap: wrap; color: var(--muted); font-size: 12px; margin: 6px 0 10px; }
.legend span { display: flex; align-items: center; gap: 6px; }
.legend i { width: 10px; height: 10px; border-radius: 2px; display: inline-block; }
.board-map { border: 1px solid var(--line); border-radius: 10px; overflow: hidden; margin-bottom: 18px; background: #fff; }
.fix { border: 1px solid var(--fail-bg); background: #fffafa; border-radius: 10px; padding: 14px 16px; margin: 12px 0; }
.fix h3 { margin: 0 0 4px; font-size: 15px; color: var(--fail); }
footer { color: var(--muted); font-size: 12px; text-align: center; margin-top: 26px; }
@media (max-width: 760px) { .cards { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
"""


def _badge(status: RuleStatus) -> str:
    css = status.value.lower()
    return f'<span class="badge {css}">{status.value}</span>'


def _evidence_list(items: tuple[str, ...]) -> str:
    if not items:
        return ""
    entries = "".join(f"<li>{escape(item)}</li>" for item in items)
    return f"<ul>{entries}</ul>"


def _board_svg(pcb, width: int = 980) -> str:
    if pcb.outline_bbox_mil:
        min_x, min_y, max_x, max_y = pcb.outline_bbox_mil
    else:
        xs = [component.x for component in pcb.components]
        ys = [component.y for component in pcb.components]
        for component in pcb.components:
            for pad in component.pads:
                xs.append(pad.x)
                ys.append(pad.y)
        if not xs or not ys:
            return ""
        min_x, min_y, max_x, max_y = min(xs), min(ys), max(xs), max(ys)
    span_x = max(max_x - min_x, 1.0)
    span_y = max(max_y - min_y, 1.0)
    scale = width / span_x
    height = max(int(span_y * scale), 40)

    def tx(value: float) -> float:
        return (value - min_x) * scale

    def ty(value: float) -> float:
        return (value - min_y) * scale

    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{escape(pcb.name)} 板图" '
        'style="width:100%;height:auto;display:block">',
        f'<rect x="0" y="0" width="{width}" height="{height}" '
        'fill="#fbfdff" stroke="#94a3b8" stroke-width="1.5" rx="4"/>',
    ]

    for pour in pcb.pours:
        if len(pour.polygon) < 3:
            continue
        points = " ".join(
            f"{tx(x):.1f},{ty(y):.1f}" for x, y in pour.polygon
        )
        color = "#16a34a" if pour.net.upper().startswith(("GND", "AGND", "DGND", "VSS")) else "#64748b"
        parts.append(
            f'<polygon points="{points}" fill="{color}" fill-opacity="0.16" '
            f'stroke="{color}" stroke-opacity="0.45" stroke-width="1"/>'
        )

    for track in pcb.tracks:
        color = "#ef4444" if track.layer_id == 1 else "#3b82f6"
        stroke_width = max(track.width_mil * scale, 0.6)
        parts.append(
            f'<line x1="{tx(track.start_x):.1f}" y1="{ty(track.start_y):.1f}" '
            f'x2="{tx(track.end_x):.1f}" y2="{ty(track.end_y):.1f}" '
            f'stroke="{color}" stroke-width="{stroke_width:.2f}" '
            'stroke-linecap="round" stroke-opacity="0.85"/>'
        )

    for via in pcb.vias:
        radius = max(via.diameter_mil / 2 * scale, 1.5)
        parts.append(
            f'<circle cx="{tx(via.x):.1f}" cy="{ty(via.y):.1f}" '
            f'r="{radius:.2f}" fill="#334155"/>'
        )

    for component in pcb.components:
        for pad in component.pads:
            pad_width = max(pad.width_mil * scale, 1.2)
            pad_height = max(pad.height_mil * scale, 1.2)
            color = "#0f766e" if pad.net else "#94a3b8"
            parts.append(
                f'<rect x="{tx(pad.x) - pad_width / 2:.1f}" '
                f'y="{ty(pad.y) - pad_height / 2:.1f}" '
                f'width="{pad_width:.2f}" height="{pad_height:.2f}" '
                f'fill="{color}" rx="0.6"/>'
            )
        if len(pcb.components) <= 60:
            parts.append(
                f'<text x="{tx(component.x):.1f}" y="{ty(component.y):.1f}" '
                'font-size="10" fill="#0f172a" text-anchor="middle" '
                f'font-family="sans-serif">{escape(component.ref)}</text>'
            )

    parts.append("</svg>")
    return "".join(parts)


def _board_map_section(project: Eprj3Project) -> str:
    if not project.pcbs:
        return ""
    blocks = []
    for pcb in project.pcbs:
        svg = _board_svg(pcb)
        if not svg:
            continue
        blocks.append(
            f"<h3>{escape(pcb.name)}</h3>"
            f'<div class="legend">'
            '<span><i style="background:#ef4444"></i>顶层走线</span>'
            '<span><i style="background:#3b82f6"></i>底层走线</span>'
            '<span><i style="background:#0f766e"></i>焊盘</span>'
            '<span><i style="background:#334155"></i>过孔</span>'
            '<span><i style="background:#16a34a"></i>地覆铜</span>'
            "</div>"
            f'<div class="board-map">{svg}</div>'
        )
    if not blocks:
        return ""
    return "<section><h2>板图</h2>" + "".join(blocks) + "</section>"


def render_project_check_html(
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

    rows = "".join(
        f"<tr><td>{escape(result.rule_id)}</td><td>{escape(result.title)}</td>"
        f"<td>{_badge(result.status)}</td><td>{escape(result.message)}</td></tr>"
        for result in results
    )

    details = []
    for result in results:
        css = result.status.value.lower()
        details.append(
            f'<div class="rule {css}">'
            f"<h3>{escape(result.rule_id)} {escape(result.title)} {_badge(result.status)}</h3>"
            f"<p>{escape(result.message)}</p>"
            f"{_evidence_list(result.evidence)}"
            "</div>"
        )

    fix_html = ""
    if fix_plan:
        cards = []
        for item in fix_plan:
            evidence = item.get("evidence") or []
            cards.append(
                '<div class="fix">'
                f"<h3>{escape(str(item['rule_id']))} {escape(str(item['title']))}</h3>"
                f"<p>{escape(str(item['suggestion']))}</p>"
                f"{_evidence_list(tuple(str(entry) for entry in evidence[:5]))}"
                "</div>"
            )
        fix_html = (
            "<section><h2>修复建议</h2>"
            + "".join(cards)
            + "</section>"
        )

    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>工程检查报告：{escape(project.name)}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>工程检查报告：{escape(project.name)}</h1>
  <div class="meta">索引：{escape(str(project.index_file))}</div>
  <div class="meta">原理图页 {len(project.pages)} · PCB {len(project.pcbs)} · {escape(conclusion)}</div>
</header>
<div class="cards">
  <div class="card"><div class="label">规则总数</div><div class="value">{len(results)}</div></div>
  <div class="card pass"><div class="label">PASS</div><div class="value">{counts[RuleStatus.PASS]}</div></div>
  <div class="card fail"><div class="label">FAIL</div><div class="value">{counts[RuleStatus.FAIL]}</div></div>
  <div class="card unknown"><div class="label">UNKNOWN</div><div class="value">{counts[RuleStatus.UNKNOWN]}</div></div>
</div>
{_board_map_section(project)}
<section>
  <h2>规则结果</h2>
  <table>
    <thead><tr><th>规则</th><th>标题</th><th>结果</th><th>说明</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
</section>
{fix_html}
<section>
  <h2>规则详情</h2>
  {''.join(details)}
</section>
<footer>AudioBoard Copilot v{escape(__version__)} · 生成时间 {generated} · 仅供设计审查，不替代 DRC、仿真与实测</footer>
</div>
</body>
</html>
"""
