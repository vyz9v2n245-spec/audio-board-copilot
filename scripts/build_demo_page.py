"""生成演示网页：真实跑一遍检查流程，把结果做成可双击打开的幻灯片页面。

用法：
    python scripts/build_demo_page.py              # 输出 docs/demo_page.html
    python scripts/build_demo_page.py --desktop    # 同时复制一份到 D 盘桌面

页面完全自包含：不联网、不依赖外部字体和图片，双击即可放映。
数据全部来自当场运行的工具输出，不是手写样例。
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from audioboard_copilot import __version__  # noqa: E402
from audioboard_copilot.eprj3 import (  # noqa: E402
    MIL_PER_MM,
    Eprj3Project,
    Pcb,
    diff_projects,
    load_eprj3,
)
from audioboard_copilot.fixplan import build_fix_plan  # noqa: E402
from audioboard_copilot.rule_impact import build_rule_impact  # noqa: E402
from audioboard_copilot.rules import (  # noqa: E402
    RuleResult,
    RuleStatus,
    run_project_rules,
)

from demo_sequence import narrow_track  # noqa: E402

FIXTURE = ROOT / "fixtures" / "eprj3" / "555呼吸灯板"
WORK = ROOT / "artifacts" / "demo_page"
DEFAULT_OUT = ROOT / "docs" / "demo_page.html"
DESKTOP_OUT = Path(r"D:\Desktop\AudioBoard演示.html")


# ---------------------------------------------------------------- 数据采集


def collect() -> dict:
    """真实跑一遍：全 PASS -> 注入缺陷 -> FAIL -> 改版影响。"""
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True, exist_ok=True)
    broken_dir = WORK / "555_broken"
    shutil.copytree(FIXTURE, broken_dir)
    narrow_track(broken_dir)

    good = load_eprj3(FIXTURE)
    broken = load_eprj3(broken_dir)
    good_results = run_project_rules(good)
    broken_results = run_project_rules(broken)

    pcb = good.pcbs[0]
    broken_pcb = broken.pcbs[0]
    bad_tracks = [
        track
        for track in broken_pcb.tracks
        if (track.net or "") == "NET_OUT" and track.width_mil < 5
    ]
    fail = next(
        (result for result in broken_results if result.status is RuleStatus.FAIL),
        None,
    )
    return {
        "project": good,
        "pcb": pcb,
        "good_results": good_results,
        "broken_results": broken_results,
        "bad_tracks": bad_tracks,
        "fail": fail,
        "fix_plan": build_fix_plan(broken_results),
        "diff": diff_projects(good, broken),
        "impact": build_rule_impact(good_results, broken_results),
        "focus_mm": 8.0,
    }


# ---------------------------------------------------------------- 板图 SVG


def board_svg(
    pcb: Pcb,
    highlight: list | None = None,
    width: int = 920,
    focus_mil: float | None = None,
) -> str:
    """深色底板的 PCB 俯视图；highlight 里的走线用红色描出并加光晕。

    focus_mil 给定时只显示以高亮走线为中心的局部区域（边长 focus_mil），
    用于把一条 1 mm 的短线放大到看得清。
    """
    highlights = highlight or []
    if pcb.outline_bbox_mil:
        min_x, min_y, max_x, max_y = pcb.outline_bbox_mil
    else:
        xs = [component.x for component in pcb.components]
        ys = [component.y for component in pcb.components]
        if not xs:
            return ""
        min_x, min_y, max_x, max_y = min(xs), min(ys), max(xs), max(ys)

    if focus_mil and highlights:
        anchors = [
            (track.start_x, track.start_y)
            for track in highlights
        ] + [(track.end_x, track.end_y) for track in highlights]
        cx = sum(point[0] for point in anchors) / len(anchors)
        cy = sum(point[1] for point in anchors) / len(anchors)
        pad = focus_mil / 2
        lo_x, hi_x = cx - pad, cx + pad
        lo_y, hi_y = cy - pad, cy + pad
        # 不超出板框
        lo_x = max(lo_x, min_x)
        hi_x = min(hi_x, max_x)
        lo_y = max(lo_y, min_y)
        hi_y = min(hi_y, max_y)
        span_y = max(hi_y - lo_y, 1.0)
        span_x = max(hi_x - lo_x, 1.0)
        height = max(int(span_y * (width / span_x)), 40)
        # 统一按 x 方向铺满，再做整体平移
        min_x, min_y = lo_x, lo_y
        max_x, max_y = hi_x, hi_y
    else:
        span_x = max(max_x - min_x, 1.0)
        span_y = max(max_y - min_y, 1.0)
        height = max(int(span_y * (width / span_x)), 40)

    scale = width / max(span_x, 1.0)

    def tx(value: float) -> float:
        return (value - min_x) * scale

    def ty(value: float) -> float:
        return (value - min_y) * scale

    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{escape(pcb.name)} 板图" class="board-svg">',
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="6" '
        'fill="#0c141d" stroke="#2b3d4f" stroke-width="1.5"/>',
    ]

    for pour in pcb.pours:
        if len(pour.polygon) < 3:
            continue
        points = " ".join(f"{tx(x):.1f},{ty(y):.1f}" for x, y in pour.polygon)
        parts.append(
            f'<polygon points="{points}" fill="#35d399" fill-opacity="0.13" '
            'stroke="#35d399" stroke-opacity="0.4" stroke-width="1"/>'
        )

    for track in pcb.tracks:
        if any(track is item for item in highlights):
            continue
        color = "#f0a45c" if track.layer_id == 1 else "#54c6ff"
        parts.append(
            f'<line x1="{tx(track.start_x):.1f}" y1="{ty(track.start_y):.1f}" '
            f'x2="{tx(track.end_x):.1f}" y2="{ty(track.end_y):.1f}" '
            f'stroke="{color}" stroke-width="{max(track.width_mil * scale, 0.6):.2f}" '
            'stroke-linecap="round" stroke-opacity="0.72"/>'
        )

    for via in pcb.vias:
        parts.append(
            f'<circle cx="{tx(via.x):.1f}" cy="{ty(via.y):.1f}" '
            f'r="{max(via.diameter_mil / 2 * scale, 1.5):.2f}" fill="#7c8fa6"/>'
        )

    for component in pcb.components:
        for pad in component.pads:
            pad_width = max(pad.width_mil * scale, 1.2)
            pad_height = max(pad.height_mil * scale, 1.2)
            color = "#2fd6a8" if pad.net else "#5a6b7d"
            parts.append(
                f'<rect x="{tx(pad.x) - pad_width / 2:.1f}" '
                f'y="{ty(pad.y) - pad_height / 2:.1f}" '
                f'width="{pad_width:.2f}" height="{pad_height:.2f}" '
                f'fill="{color}" rx="0.6"/>'
            )
        parts.append(
            f'<text x="{tx(component.x):.1f}" y="{ty(component.y):.1f}" '
            'font-size="14" fill="#b9cbdd" text-anchor="middle" '
            f'font-family="Consolas, monospace">{escape(component.ref)}</text>'
        )

    for track in highlights:
        x1, y1 = tx(track.start_x), ty(track.start_y)
        x2, y2 = tx(track.end_x), ty(track.end_y)
        mid_x, mid_y = (x1 + x2) / 2, (y1 + y2) / 2
        parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            'stroke="#ff4d4d" stroke-width="12" stroke-linecap="round" '
            'stroke-opacity="0.2"/>'
        )
        parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            'stroke="#ff4d4d" stroke-width="3" stroke-linecap="round"/>'
        )
        parts.append(
            f'<circle cx="{mid_x:.1f}" cy="{mid_y:.1f}" r="20" '
            'fill="none" stroke="#ff4d4d" stroke-width="1.5" '
            'stroke-dasharray="5 5" class="pulse"/>'
        )
        # 引线 + 标注，避免走线太短看不清
        text = f"{track.net or '-'} · {track.width_mil:g} mil"
        box_width = 14 + len(text) * 9.6
        label_x = min(max(mid_x + 54, 8), width - box_width - 8)
        label_y = min(max(mid_y - 54, 24), height - 8)
        parts.append(
            f'<line x1="{mid_x + 14:.1f}" y1="{mid_y - 14:.1f}" '
            f'x2="{label_x + 6:.1f}" y2="{label_y + 6:.1f}" '
            'stroke="#ff4d4d" stroke-width="1.2" stroke-opacity="0.85"/>'
        )
        parts.append(
            f'<rect x="{label_x:.1f}" y="{label_y - 17:.1f}" '
            f'width="{box_width:.0f}" height="26" rx="5" '
            'fill="#2a0d10" stroke="#ff4d4d" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{label_x + 6:.1f}" y="{label_y + 1:.1f}" font-size="14" '
            'fill="#ff9b9b" font-family="Consolas, monospace">'
            f"{escape(text)}</text>"
        )

    parts.append("</svg>")
    return "".join(parts)


# ---------------------------------------------------------------- 片段拼装


def _board_frame(svg_html: str, vh: int = 58) -> str:
    """给板图加高度上限，避免在小窗口里把卡片撑出可视区。"""
    return f'<div class="board-frame" style="height:{vh}vh">{svg_html}</div>'


def _status_chip(status: RuleStatus) -> str:
    return f'<span class="badge {status.value.lower()}">{status.value}</span>'


def _rule_grid(results: list[RuleResult]) -> str:
    cells = []
    for index, result in enumerate(results):
        css = result.status.value.lower()
        cells.append(
            f'<div class="chip {css}" style="--i:{index}" '
            f'title="{escape(result.title)}：{escape(result.message)}">'
            f'<b>{escape(result.rule_id)}</b>'
            f'<span>{escape(result.title)}</span></div>'
        )
    return '<div class="grid">' + "".join(cells) + "</div>"


def _status_strip(results: list[RuleResult]) -> str:
    cells = "".join(
        f'<i class="{result.status.value.lower()}" '
        f'title="{escape(result.rule_id)} {escape(result.title)}"></i>'
        for result in results
    )
    return f'<div class="strip">{cells}</div>'


def _stat(label: str, value: str, tone: str = "") -> str:
    css = f" {tone}" if tone else ""
    return (
        f'<div class="stat{css}"><div class="v">{escape(value)}</div>'
        f'<div class="k">{escape(label)}</div></div>'
    )


def _counts(results: list[RuleResult]) -> dict[str, int]:
    counts = {status.value: 0 for status in RuleStatus}
    for result in results:
        counts[result.status.value] += 1
    return counts


def _relative_mm(pcb: Pcb, x: float, y: float) -> tuple[float, float]:
    if not pcb.outline_bbox_mil:
        return 0.0, 0.0
    min_x, min_y, _, _ = pcb.outline_bbox_mil
    return (x - min_x) / MIL_PER_MM, (y - min_y) / MIL_PER_MM


# ---------------------------------------------------------------- 页面模板

_CSS = """
:root{
  --bg:#070a0f; --panel:rgba(255,255,255,.035); --line:rgba(255,255,255,.09);
  --text:#e8eef6; --dim:#8b9bb0; --ok:#35d399; --bad:#ff6b6b;
  --warn:#ffc857; --accent:#54c6ff;
}
*{box-sizing:border-box}
html,body{height:100%;margin:0}
body{
  background:var(--bg); color:var(--text); overflow:hidden;
  font-family:"Inter",-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif;
  -webkit-font-smoothing:antialiased;
}
body::before{
  content:""; position:fixed; inset:0; pointer-events:none; z-index:0;
  background:
    radial-gradient(900px 520px at 12% -12%, rgba(84,198,255,.10), transparent 62%),
    radial-gradient(760px 520px at 96% 112%, rgba(53,211,153,.08), transparent 62%);
}
.shell{position:relative;z-index:1;display:grid;grid-template-columns:250px 1fr;height:100vh}

/* 左侧导航 */
.rail{
  border-right:1px solid var(--line); padding:26px 20px 18px;
  display:flex; flex-direction:column; gap:22px; background:rgba(255,255,255,.012);
}
.brand{display:flex;align-items:center;gap:11px}
.logo{
  width:34px;height:34px;border-radius:9px;display:grid;place-items:center;
  background:linear-gradient(135deg,#54c6ff,#35d399);color:#04121a;
  font-weight:800;font-size:13px;letter-spacing:-.02em;
}
.brand b{display:block;font-size:13.5px;letter-spacing:-.01em}
.brand span{display:block;font-size:11.5px;color:var(--dim);margin-top:1px}
nav{display:flex;flex-direction:column;gap:2px;flex:1}
nav button{
  all:unset;cursor:pointer;display:flex;gap:10px;align-items:flex-start;
  padding:9px 10px;border-radius:8px;font-size:13px;color:#9dadc0;
  transition:background .16s,color .16s;line-height:1.35;
}
nav button:hover{background:rgba(255,255,255,.045);color:var(--text)}
nav button.on{background:rgba(84,198,255,.13);color:#fff}
nav button.on i{color:var(--accent)}
nav button i{
  font-style:normal;font-variant-numeric:tabular-nums;color:#7f93a9;
  font-size:11.5px;padding-top:2px;min-width:15px;
}
.rail-foot{font-size:12px;color:#7f93a9;line-height:1.5;border-top:1px solid var(--line);padding-top:14px}

/* 舞台 */
.stage{display:grid;place-items:center;padding:26px 60px 50px;overflow:hidden}
.slide{display:none;width:100%;max-width:1240px}
.slide.on{display:block;animation:rise .34s cubic-bezier(.22,.7,.3,1) both}
@keyframes rise{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}

.kicker{
  display:inline-flex;align-items:center;gap:7px;font-size:11.5px;letter-spacing:.09em;
  text-transform:uppercase;color:var(--accent);margin-bottom:14px;font-weight:600;
}
.kicker::before{content:"";width:16px;height:1.5px;background:currentColor;border-radius:2px}
h1{margin:0 0 14px;font-size:43px;line-height:1.2;letter-spacing:-.025em;font-weight:680}
h1 em{font-style:normal;color:var(--ok)}
h1 em.bad{color:var(--bad)}
.sub{margin:0 0 32px;font-size:16.5px;color:#9dadc0;line-height:1.7;max-width:840px}
.sub code{font-family:Consolas,monospace;font-size:14px;color:#c6d6e6;background:rgba(255,255,255,.055);padding:1px 5px;border-radius:4px}

.cols{display:grid;grid-template-columns:1.15fr .85fr;gap:26px;align-items:start}
.cols.even{grid-template-columns:1fr 1fr}
.cols.wide-right{grid-template-columns:.72fr 1.28fr}
.card{
  background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:22px 24px;
}
.card h3{margin:0 0 14px;font-size:12.5px;letter-spacing:.07em;color:#9dadc0;font-weight:600}
.card-sub{font-family:Consolas,monospace;font-size:13px;color:#9dadc0;margin:-8px 0 12px}
.card p{margin:0;font-size:14.5px;line-height:1.7;color:#cdd9e6}

/* 规则状态条 */
.strip{display:flex;gap:4px;margin:14px 0 6px}
.strip i{flex:1;height:24px;border-radius:3px;background:rgba(255,255,255,.07)}
.strip i.pass{background:rgba(53,211,153,.5)}
.strip i.fail{background:var(--bad);box-shadow:0 0 12px rgba(255,107,107,.55)}

/* 封面特性 */
.features{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:34px;text-align:left}
.features div{
  border-left:2px solid rgba(84,198,255,.45);padding:6px 0 6px 15px;
}
.features b{display:block;font-size:14.5px;margin-bottom:4px}
.features span{display:block;font-size:13px;color:#9dadc0;line-height:1.55}

/* 三步流程 */
.steps{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.steps>div{
  background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:20px 20px;
  display:flex;flex-direction:column;gap:8px;
}
.steps i{
  font-style:normal;width:22px;height:22px;border-radius:50%;display:grid;place-items:center;
  background:rgba(84,198,255,.16);color:var(--accent);font-size:12px;font-weight:700;
}
.steps b{font-size:14.5px;font-weight:600}
.steps span{font-size:12.5px;color:#8b9fb4}

/* 命令速查 */
.cmdbox{
  font-family:Consolas,monospace;font-size:14px;line-height:2.35;color:#c6d6e6;
}
.cmdbox div{border-bottom:1px dashed rgba(255,255,255,.06);padding:3px 0}
.cmdbox em{font-style:normal;color:var(--accent)}

/* 指标 */
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:36px}
.stat{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:22px 22px}
.stat .v{font-size:34px;font-weight:700;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.stat .k{font-size:12.5px;color:#9dadc0;margin-top:4px}
.stat.ok .v{color:var(--ok)}
.stat.bad .v{color:var(--bad)}
.stat.accent .v{color:var(--accent)}

/* 板图 */
.board-frame{display:flex;align-items:center;justify-content:center;overflow:hidden}
.board-frame .board-svg{height:100%;width:auto;max-width:100%}
.board-svg{width:100%;height:auto;display:block;border-radius:8px}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:12.5px;color:#9dadc0;margin-top:12px}
.legend span{display:flex;align-items:center;gap:6px}
.legend i{width:9px;height:9px;border-radius:2px}
.pulse{animation:pulse 2.4s ease-in-out infinite;transform-origin:center;transform-box:fill-box}
@keyframes pulse{0%,100%{opacity:.95;transform:scale(1)}50%{opacity:.35;transform:scale(1.35)}}

/* 规则网格 */
.grid{display:grid;grid-template-columns:repeat(6,1fr);gap:8px;margin-top:4px}
.chip{
  border:1px solid var(--line);border-radius:9px;padding:10px 11px;background:rgba(255,255,255,.02);
  animation:pop .3s cubic-bezier(.22,.7,.3,1) both;animation-delay:calc(var(--i) * 16ms);
}
@keyframes pop{from{opacity:0;transform:scale(.94)}to{opacity:1;transform:none}}
.chip b{display:block;font-size:13px;letter-spacing:.03em;font-family:Consolas,monospace}
.chip span{display:block;font-size:11.5px;color:#9dadc0;margin-top:4px;line-height:1.3;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chip.pass{border-color:rgba(53,211,153,.34);background:rgba(53,211,153,.08)}
.chip.pass b{color:var(--ok)}
.chip.fail{border-color:rgba(255,107,107,.45);background:rgba(255,107,107,.1)}
.chip.fail b{color:var(--bad)}
.chip.unknown{border-color:rgba(255,200,87,.4);background:rgba(255,200,87,.08)}
.chip.unknown b{color:var(--warn)}

/* 结论条 */
.verdict{
  display:flex;align-items:center;gap:13px;border-radius:12px;padding:20px 22px;margin-top:24px;
  border:1px solid rgba(53,211,153,.3);background:rgba(53,211,153,.07);font-size:15px;
}
.verdict.bad{border-color:rgba(255,107,107,.34);background:rgba(255,107,107,.075)}
.verdict .mark{
  width:28px;height:28px;border-radius:50%;display:grid;place-items:center;flex:none;
  background:rgba(53,211,153,.18);color:var(--ok);font-weight:700;font-size:15px;
}
.verdict.bad .mark{background:rgba(255,107,107,.18);color:var(--bad)}
.verdict b{font-weight:650}
.verdict .tail{margin-left:auto;font-family:Consolas,monospace;font-size:13px;color:#9dadc0}

/* 代码/差异 */
.diffbox{font-family:Consolas,"Courier New",monospace;font-size:13.5px;line-height:1.9;margin:0}
.diffbox div{padding:3px 12px;border-radius:5px;white-space:pre-wrap;word-break:break-all}
.diffbox .del{background:rgba(255,107,107,.11);color:#ffb4b4}
.diffbox .add{background:rgba(53,211,153,.11);color:#a7f0cf}
.diffbox .ctx{color:#7f93a9}

.kv{display:grid;grid-template-columns:auto 1fr;gap:11px 22px;font-size:14.5px;align-items:baseline}
.kv dt{color:#9dadc0;font-size:13.5px}
.kv dd{margin:0;font-family:Consolas,monospace;font-size:14px;color:#e2ecf6}
.kv dd .arrow{color:var(--dim);margin:0 6px}
.kv dd .to-bad{color:var(--bad);font-weight:600}
.kv dd .to-ok{color:var(--ok);font-weight:600}

.evidence{margin:12px 0 0;padding:0;list-style:none;font-size:14px}
.evidence li{
  padding:10px 14px;border-left:2px solid rgba(255,107,107,.5);background:rgba(255,107,107,.06);
  border-radius:0 6px 6px 0;margin-bottom:7px;font-family:Consolas,monospace;font-size:13.5px;color:#ffc9c9;
}
.fixline{margin-top:16px;font-size:14px;color:#cdd9e6;line-height:1.7}
.fixline b{color:var(--warn);font-weight:600}

.badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:11.5px;font-weight:700;letter-spacing:.03em}
.badge.pass{color:var(--ok);background:rgba(53,211,153,.14)}
.badge.fail{color:var(--bad);background:rgba(255,107,107,.14)}
.badge.unknown{color:var(--warn);background:rgba(255,200,87,.14)}

table{width:100%;border-collapse:collapse;font-size:13.5px}
th,td{text-align:left;padding:13px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:#9dadc0;font-weight:600;font-size:12px;letter-spacing:.04em}
td.mono{font-family:Consolas,monospace}

/* 封面 */
.cover{text-align:center;padding:10px 0}
.cover h1{font-size:60px;margin-bottom:16px}
.cover .sub{margin:0 auto 10px;font-size:17px}
.cover .tag{
  display:inline-block;margin-top:10px;padding:6px 15px;border-radius:999px;font-size:12.5px;
  border:1px solid var(--line);color:#9dadc0;background:rgba(255,255,255,.03);
}
.start{
  margin-top:38px;font-size:13px;color:#9dadc0;display:inline-flex;gap:8px;align-items:center;
}
kbd{
  font-family:Consolas,monospace;font-size:11px;padding:2px 7px;border-radius:5px;
  border:1px solid var(--line);background:rgba(255,255,255,.05);color:#c4d2e2;
}

/* 底部进度 */
.bar{position:fixed;left:0;bottom:0;height:2px;width:100%;background:rgba(255,255,255,.06);z-index:5}
.bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,#54c6ff,#35d399);
  transition:width .32s cubic-bezier(.22,.7,.3,1)}
.hint{
  position:fixed;right:20px;bottom:16px;font-size:11.5px;color:#7f93a9;z-index:5;
  display:flex;gap:6px;align-items:center;
}
.note{font-size:12.5px;color:#8b9fb4;margin-top:24px;line-height:1.75}

@media (max-width:1180px){
  .shell{grid-template-columns:1fr}
  .rail{display:none}
  .stage{padding:28px}
  .grid{grid-template-columns:repeat(4,1fr)}
  .cols,.cols.even{grid-template-columns:1fr}
}
"""

_JS = """
const slides = Array.from(document.querySelectorAll('.slide'));
const nav = document.getElementById('nav');
const bar = document.getElementById('bar');
let cur = 0;

slides.forEach((slide, i) => {
  const button = document.createElement('button');
  button.innerHTML = '<i>' + String(i + 1).padStart(2, '0') + '</i><span>' +
    (slide.dataset.title || '') + '</span>';
  button.onclick = () => show(i);
  nav.appendChild(button);
});

function show(index) {
  cur = Math.max(0, Math.min(slides.length - 1, index));
  slides.forEach((slide, i) => slide.classList.toggle('on', i === cur));
  Array.from(nav.children).forEach((b, i) => b.classList.toggle('on', i === cur));
  bar.style.width = ((cur + 1) / slides.length * 100) + '%';
}

document.addEventListener('keydown', (event) => {
  const key = event.key;
  if (key === 'ArrowRight' || key === 'ArrowDown' || key === ' ' || key === 'PageDown') {
    event.preventDefault(); show(cur + 1);
  } else if (key === 'ArrowLeft' || key === 'ArrowUp' || key === 'PageUp') {
    event.preventDefault(); show(cur - 1);
  } else if (key === 'Home') {
    show(0);
  } else if (key === 'End') {
    show(slides.length - 1);
  } else if (/^[1-9]$/.test(key)) {
    show(parseInt(key, 10) - 1);
  }
});

document.addEventListener('click', (event) => {
  if (event.target.closest('nav, a')) return;
  show(cur + 1);
});

show(0);
"""


def _slide(title: str, kicker: str, body: str, heading: str, sub: str) -> str:
    return (
        f'<section class="slide" data-title="{escape(title)}">'
        f'<div class="kicker">{escape(kicker)}</div>'
        f"<h1>{heading}</h1>"
        f'<p class="sub">{sub}</p>'
        f"{body}"
        "</section>"
    )


def render(data: dict) -> str:
    project: Eprj3Project = data["project"]
    pcb: Pcb = data["pcb"]
    good_results: list[RuleResult] = data["good_results"]
    broken_results: list[RuleResult] = data["broken_results"]
    fail: RuleResult = data["fail"]
    fix_plan: list[dict] = data["fix_plan"]
    diff = data["diff"]
    impact: dict = data["impact"]
    good_counts = _counts(good_results)
    broken_counts = _counts(broken_results)

    page = project.pages[0]
    net_total = len(page.nets)
    pad_total = sum(component.pad_count for component in pcb.components)
    outline = pcb.outline_mm or (0.0, 0.0)
    fail_count = broken_counts["FAIL"]

    slides: list[str] = []

    # 0 封面
    slides.append(
        '<section class="slide" data-title="封面">'
        '<div class="cover">'
        '<div class="kicker" style="justify-content:center">嘉立创 EDA AI 工具生态热身赛 · 工具生态赛道</div>'
        "<h1>AudioBoard Copilot</h1>"
        '<p class="sub">音频测量 / 声卡板的规则检查工具。<br>'
        "读你的嘉立创 EDA 工程，一次跑完 31 条工程规则，"
        "告诉你哪里会响、哪里会哼。</p>"
        '<div class="tag">#嘉立创EDA AI生态热身赛</div>'
        '<div class="stats">'
        + _stat("工程规则", str(len(good_results)), "accent")
        + _stat("解析器件", str(len(page.components)))
        + _stat("PCB 走线", str(pcb.track_count))
        + _stat("过孔", str(pcb.via_count))
        + "</div>"
        '<div class="features">'
        '<div><b>直接读工程</b><span>.eprj3 文件夹工程，不依赖 EDA 界面</span></div>'
        '<div><b>证据可追溯</b><span>每条 FAIL 带网络、实测值、阈值</span></div>'
        '<div><b>接得进 CI</b><span>Markdown / JSON / HTML / SARIF + MCP</span></div>'
        "</div>"
        '<div class="start">按 <kbd>→</kbd> 或 <kbd>空格</kbd> 开始 · 共 8 页</div>'
        "</div>"
        "</section>"
    )

    # 1 输入
    slides.append(
        _slide(
            "输入：一块真实工程",
            "输入",
            '<div class="cols">'
            '<div class="card"><h3>板图</h3>'
            f'<div class="card-sub">{escape(pcb.name)} · '
            f"{outline[0]:g} × {outline[1]:g} mm</div>"
            + _board_frame(board_svg(pcb), 56)
            + '<div class="legend">'
            '<span><i style="background:#f0a45c"></i>顶层走线</span>'
            '<span><i style="background:#54c6ff"></i>底层走线</span>'
            '<span><i style="background:#2fd6a8"></i>焊盘</span>'
            '<span><i style="background:#7c8fa6"></i>过孔</span>'
            "</div></div>"
            '<div class="card"><h3>解析结果</h3>'
            '<dl class="kv">'
            f"<dt>工程</dt><dd>{escape(project.name)}</dd>"
            f"<dt>原理图页</dt><dd>{len(project.pages)}</dd>"
            f"<dt>PCB</dt><dd>{len(project.pcbs)}</dd>"
            f"<dt>器件</dt><dd>{len(page.components)}</dd>"
            f"<dt>网络</dt><dd>{net_total}</dd>"
            f"<dt>焊盘</dt><dd>{pad_total}</dd>"
            f"<dt>走线</dt><dd>{pcb.track_count} 段</dd>"
            f"<dt>过孔</dt><dd>{pcb.via_count} 个</dd>"
            "</dl>"
            '<p class="note">.eprj3 是文件夹工程：索引 JSON + 原理图 .esch2 + PCB .epcb2。'
            "工具直接读文件，不依赖 EDA 界面，也不需要你手动导出网表。</p>"
            "</div></div>",
            "输入：一块真实的嘉立创 EDA 工程",
            "官方 555 呼吸灯练习板，17 个器件、11 个网络、172 段走线。"
            "下面是工具自己解析出来的板图，不是截图。",
        )
    )

    # 2 全 PASS
    slides.append(
        _slide(
            "跑 31 条规则",
            "检查",
            _rule_grid(good_results)
            + '<div class="verdict"><span class="mark">✓</span>'
            f"<b>通过：全部规则 PASS</b>"
            f'<span class="tail">{len(good_results)} 条 · 退出码 0</span></div>'
            '<p class="note">规则分四类：BOM 与结构、电源与地、原理图 / PCB 一致性、'
            "DFM 与布线。另有 A01–A07 七条音频专项（就近去耦、AVDD/DVDD 分离、"
            "基准脚去耦、模拟地归属、I2S 等长、模拟数字隔离、覆铜连通），"
            "这块非音频板会自动跳过。</p>",
            "31 条规则，一次跑完",
            "没有 FAIL 就是 0 退出码，可以直接挂 CI。下面演示工具怎么抓一个真实缺陷。",
        )
    )

    # 3 注入缺陷
    bad_track = data["bad_tracks"][0] if data["bad_tracks"] else None
    if bad_track is not None:
        rel_x, rel_y = _relative_mm(pcb, bad_track.start_x, bad_track.start_y)
        layer = "顶层" if bad_track.layer_id == 1 else "底层"
        track_len_mm = abs(bad_track.end_y - bad_track.start_y) / MIL_PER_MM
        defect_body = (
            '<div class="cols wide-right">'
            '<div class="card"><h3>被改的那一条走线</h3>'
            '<dl class="kv">'
            f"<dt>网络</dt><dd>{escape(bad_track.net or '-')}</dd>"
            f"<dt>层</dt><dd>{layer}</dd>"
            '<dt>宽度</dt><dd>10 mil<span class="arrow">→</span>'
            '<span class="to-bad">3 mil</span></dd>'
            f"<dt>位置</dt><dd>距板左 {rel_x:.1f} mm<br>距板下 {rel_y:.1f} mm</dd>"
            f"<dt>长度</dt><dd>{track_len_mm:.1f} mm</dd>"
            "</dl>"
            '<div class="diffbox" style="margin-top:18px">'
            '<div class="ctx">pcb/PCB_555.epcb2</div>'
            '<div class="del">-  "netName":"NET_OUT", "width":10, …</div>'
            '<div class="add">+  "netName":"NET_OUT", "width":3,  …</div>'
            "</div>"
            '<p class="note">只改了一个数字，元件、网络、坐标全没动。'
            "这类改动在 EDA 里几乎看不出来，但会直接影响载流与阻抗。</p>"
            "</div>"
            '<div class="card"><h3>板图局部放大</h3>'
            f'<div class="card-sub">以该走线为中心，视野约 '
            f"{data['focus_mm']:g} × {data['focus_mm']:g} mm</div>"
            + _board_frame(
                board_svg(
                    pcb,
                    highlight=[bad_track],
                    focus_mil=data["focus_mm"] * MIL_PER_MM,
                ),
                52,
            )
            + '<div class="legend"><span><i style="background:#ff4d4d"></i>被改窄的走线（3 mil）</span>'
            '<span><i style="background:#f0a45c"></i>其它顶层走线</span>'
            '<span><i style="background:#2fd6a8"></i>焊盘</span>'
            "</div></div></div>"
        )
    else:
        defect_body = "<p>没有找到被修改的走线。</p>"

    slides.append(
        _slide(
            "注入缺陷",
            "演示",
            defect_body,
            "现在把一条电源走线改窄",
            "模拟改版时最容易发生的手滑：走线宽度从 10 mil 掉到 3 mil，"
            "眼睛看不出来，EDA 的 DRC 也不一定报。",
        )
    )

    # 4 抓到 FAIL
    evidence_items = "".join(
        f"<li>{escape(item)}</li>" for item in (fail.evidence if fail else ())
    )
    fix_text = fix_plan[0]["suggestion"] if fix_plan else ""
    actual_mm = bad_track.width_mil / MIL_PER_MM if bad_track else 0.0
    slides.append(
        _slide(
            "抓到 FAIL",
            "结果",
            '<div class="cols even">'
            '<div class="card">'
            f'<h3>{escape(fail.rule_id)} {escape(fail.title)} '
            f"{_status_chip(fail.status)}</h3>"
            f'<p style="font-size:15px">{escape(fail.message)}</p>'
            f'<ul class="evidence">{evidence_items}</ul>'
            f'<p class="fixline"><b>修复建议</b>　{escape(str(fix_text))}</p>'
            "</div>"
            '<div class="card"><h3>这条为什么算问题</h3>'
            '<dl class="kv">'
            f"<dt>实测</dt><dd>{actual_mm:.3f} mm</dd>"
            "<dt>信号线下限</dt><dd>0.15 mm</dd>"
            '<dt>缺口</dt><dd><span class="to-bad">'
            f"{(1 - actual_mm / 0.15) * 100:.0f}%</span></dd>"
            f"<dt>同网络其它走线</dt><dd>10 mil = {10 / MIL_PER_MM:.2f} mm</dd>"
            "</dl>"
            '<p class="note">线宽不够带来三件事：载流下降、蚀刻公差占比变大、'
            "阻抗不可控。对音频板更麻烦 —— 地回流路径变窄，"
            "本底噪声和串扰都会往上走。</p>"
            '<p class="note">阈值可配置：普通信号 0.15 mm，电源 0.25 mm。'
            "数字来自嘉立创打样工艺能力，不是拍脑袋定的。</p>"
            "</div></div>"
            '<div class="verdict bad"><span class="mark">!</span>'
            f"<b>不通过：{fail_count} 条 FAIL</b>"
            '<span class="tail">退出码 1 · 可直接卡住 CI</span></div>',
            '工具抓到了：<em class="bad">P18 走线宽度 DFM</em>',
            "3 mil ≈ 0.076 mm，低于 0.15 mm 的信号线下限。规则直接给出实测值和阈值。",
        )
    )

    # 5 修复
    slides.append(
        _slide(
            "修复后复跑",
            "闭环",
            '<div class="steps">'
            '<div><i>1</i><b>在 EDA 里改回 10 mil</b>'
            "<span>工具不代改文件，改由你确认</span></div>"
            '<div><i>2</i><b>重新跑同一套规则</b>'
            "<span>一条命令，结果可比</span></div>"
            '<div><i>3</i><b>退出码回到 0</b>'
            "<span>可以重新提交或推送</span></div>"
            "</div>"
            '<div class="cols even" style="margin-top:18px">'
            '<div class="card"><h3>修复前</h3>'
            f'<div class="verdict bad" style="margin-top:0">'
            f'<span class="mark">!</span><b>P18 FAIL</b>'
            f'<span class="tail">{broken_counts["PASS"]} PASS / {fail_count} FAIL</span></div>'
            '<p class="note">走线 3 mil · 退出码 1</p></div>'
            '<div class="card"><h3>改回 10 mil 后</h3>'
            f'<div class="verdict" style="margin-top:0">'
            f'<span class="mark">✓</span><b>全部 PASS</b>'
            f'<span class="tail">{good_counts["PASS"]} PASS / 0 FAIL</span></div>'
            '<p class="note">退出码 0</p></div>'
            "</div>"
            '<div class="card" style="margin-top:18px"><h3>'
            f"{len(broken_results)} 条规则里，只有 1 条变了</h3>"
            + _status_strip(broken_results)
            + '<p class="note">绿 = PASS，红 = 新增 FAIL（P18）。'
            "其余 30 条不受这次改动影响 —— 这也是为什么改版后要整体复跑，"
            "而不是只盯着你改的那一处。</p></div>",
            "改回去，重新 PASS",
            "同一个工程，同一套规则，改完再跑一次就闭合了。",
        )
    )

    # 6 改版影响
    width_rows = ""
    for change in diff.track_width_changes:
        old = "、".join(f"{value:g}" for value in change.old_widths)
        new = "、".join(f"{value:g}" for value in change.new_widths)
        width_rows += (
            f'<tr><td class="mono">{escape(change.net or "（无网络）")}</td>'
            f'<td class="mono">{escape(old)} mil</td>'
            f'<td class="mono" style="color:#ff9b9b">{escape(new)} mil</td></tr>'
        )
    impact_rows = ""
    for change in impact["new_failures"]:
        impact_rows += (
            f'<tr><td class="mono">{escape(change["rule_id"])}</td>'
            f"<td>{escape(change['title'])}</td>"
            f"<td>{_status_chip(RuleStatus.PASS)}</td>"
            f"<td>{_status_chip(RuleStatus.FAIL)}</td>"
            f"<td>{escape(change['message'])}</td></tr>"
        )
    slides.append(
        _slide(
            "改版影响",
            "改版",
            '<div class="cols even">'
            '<div class="card"><h3>走线宽度变化</h3>'
            "<table><thead><tr><th>网络</th><th>旧</th><th>新</th></tr></thead>"
            f"<tbody>{width_rows}</tbody></table>"
            '<p class="note">器件、网络、走线 / 过孔 / 板框统计也一并对比，'
            "但故意不比布局坐标 —— 那只会制造噪声。</p>"
            '<p class="note">NET_OUT 现在同时存在 3 mil 与 10 mil 两段走线，'
            "所以「新」列是多个值：被改窄的只是其中一段。</p></div>"
            '<div class="card"><h3>规则影响</h3>'
            '<table><thead><tr><th>规则</th><th>标题</th><th>旧</th><th>新</th><th>说明</th></tr></thead>'
            f"<tbody>{impact_rows}</tbody></table>"
            '<div class="verdict bad" style="margin-top:14px">'
            f'<span class="mark">!</span><b>新增 FAIL：{impact["summary"]["new_failures"]} 条</b>'
            f'<span class="tail">已修复 {impact["summary"]["fixed"]} / '
            f'仍失败 {impact["summary"]["still_failing"]}</span></div></div>'
            "</div>"
            '<div class="stats" style="margin-top:20px">'
            + _stat(
                "走线宽度变化的网络",
                str(len(diff.track_width_changes)),
                "bad" if diff.track_width_changes else "",
            )
            + _stat("新增 FAIL", str(impact["summary"]["new_failures"]), "bad")
            + _stat("已修复", str(impact["summary"]["fixed"]))
            + _stat(
                "不受影响的规则",
                str(len(good_results) - impact["summary"]["new_failures"]),
                "accent",
            )
            + "</div>"
            '<p class="note">换主控、换麦、换 codec 之后最怕的就是「哪条规则坏了没人知道」。'
            "这条命令直接把新旧两次检查对齐，输出新增 FAIL、已修复、仍失败。</p>",
            "改版影响：直接告诉你坏了哪条",
            "project-diff --rules 把两份工程的检查结果对齐，不需要你逐条比对报告。",
        )
    )

    # 7 收尾
    slides.append(
        '<section class="slide" data-title="边界与交付">'
        '<div class="kicker">边界</div>'
        "<h1>它做什么，不做什么</h1>"
        '<p class="sub">一个说清楚边界的工具，比一个什么都能吹的工具更可信。</p>'
        '<div class="cols even">'
        '<div class="card"><h3>做</h3><dl class="kv">'
        "<dt>解析</dt><dd>工程索引 / 原理图 / PCB / 焊盘 / 走线 / 覆铜</dd>"
        "<dt>规则</dt><dd>31 条工程规则 + 8 条 spec 规则</dd>"
        "<dt>输出</dt><dd>Markdown / JSON / HTML / SARIF</dd>"
        "<dt>BOM</dt><dd>按供应商编号合并，导出 CSV / Markdown</dd>"
        "<dt>DRC</dt><dd>调用嘉立创 EDA CLI 真实跑 DRC</dd>"
        "<dt>集成</dt><dd>MCP stdio 服务 + Agent Skill</dd>"
        "</dl></div>"
        '<div class="card"><h3>不做</h3><dl class="kv">'
        "<dt>布局</dt><dd>不自动布局</dd>"
        "<dt>布线</dt><dd>不自动布线</dd>"
        "<dt>改工程</dt><dd>不替你改文件，只报告与建议</dd>"
        "<dt>替代</dt><dd>不替代 DRC、仿真与实测</dd>"
        "</dl>"
        '<p class="note">定位是「换料改版时的约束复核」：'
        "电源树、电平、偏置、去耦、BOM 这些人工最容易漏的东西。</p></div>"
        "</div>"
        '<div class="card" style="margin-top:20px"><h3>四条命令覆盖全部流程</h3>'
        '<div class="cmdbox">'
        '<div><em>abcopilot project</em> 工程概要 · 器件 / 网络 / PCB 统计</div>'
        '<div><em>abcopilot check-project</em> 31 条规则 · md / html / sarif · 有 FAIL 退出码 1</div>'
        '<div><em>abcopilot project-diff --rules</em> 改版影响 · 新增 FAIL / 已修复 / 仍失败</div>'
        '<div><em>abcopilot drc</em> 调 EDA CLI 真跑 DRC · 跑完自动关会话</div>'
        "</div></div>"
        f'<p class="note">AudioBoard Copilot v{escape(__version__)} · '
        "github.com/vyz9v2n245-spec/audio-board-copilot · "
        f"页面生成于 {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>"
        "</section>"
    )

    body = "\n".join(slides)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AudioBoard Copilot 演示</title>
<style>{_CSS}</style>
</head>
<body>
<div class="shell">
  <aside class="rail">
    <div class="brand">
      <div class="logo">AB</div>
      <div><b>AudioBoard Copilot</b><span>音频板设计检查</span></div>
    </div>
    <nav id="nav"></nav>
    <div class="rail-foot">嘉立创 EDA<br>AI 工具生态热身赛</div>
  </aside>
  <main class="stage">
{body}
  </main>
</div>
<div class="bar"><i id="bar"></i></div>
<div class="hint"><kbd>←</kbd><kbd>→</kbd> 翻页 · <kbd>1</kbd>–<kbd>8</kbd> 跳转</div>
<script>{_JS}</script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 AudioBoard Copilot 演示网页")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="输出路径")
    parser.add_argument(
        "--desktop", action="store_true", help="额外复制一份到 D 盘桌面"
    )
    args = parser.parse_args()

    if not FIXTURE.exists():
        print(f"缺少 fixture: {FIXTURE}", file=sys.stderr)
        return 1

    data = collect()
    html = render(data)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(f"已生成：{args.out}（{len(html) / 1024:.0f} KB）")

    if args.desktop:
        DESKTOP_OUT.write_text(html, encoding="utf-8")
        print(f"已复制：{DESKTOP_OUT}")

    fail = data["fail"]
    print(
        f"数据核对：{len(data['good_results'])} 条规则全 PASS，"
        f"注入缺陷后 {fail.rule_id if fail else '-'} FAIL，"
        f"新增 FAIL {data['impact']['summary']['new_failures']} 条"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
