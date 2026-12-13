"""演示脚本：一条命令跑完“PASS → 注入缺陷 → FAIL → 修复 → PASS → 改版影响”。

用途：录 3–5 分钟演示视频时不用手工敲命令，避免现场手抖；
也方便评委/队友在本机复现同一段结果。

用法：
    python scripts/demo_sequence.py            # 自动跑完
    python scripts/demo_sequence.py --pause    # 每步按回车再继续（录屏用）
    python scripts/demo_sequence.py --keep     # 保留临时工程，便于手动查看

脚本只改临时副本，不动 fixtures 里的原始工程。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "eprj3" / "555呼吸灯板"
WORK = ROOT / "artifacts" / "demo"
PROJECT = WORK / "555_demo"
MODIFIED = WORK / "555_modified"
PYTHON = sys.executable
TOTAL_STEPS = 6


def _env() -> dict[str, str]:
    env = os.environ.copy()
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(ROOT / "src") + (
        os.pathsep + existing if existing else ""
    )
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def banner(step: int, title: str, note: str = "") -> None:
    line = "=" * 64
    print(f"\n{line}")
    print(f" 第 {step} 步 / 共 {TOTAL_STEPS} 步：{title}")
    if note:
        print(f" {note}")
    print(line)


def run(
    args: list[str],
    expect: int = 0,
    pause: bool = False,
    contains: str | None = None,
) -> bool:
    printable = " ".join(
        f'"{part}"' if " " in str(part) else str(part) for part in args
    )
    print(f"\n$ {printable}\n")
    result = subprocess.run(
        args,
        cwd=ROOT,
        env=_env(),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    output = (result.stdout or "") + (result.stderr or "")
    print(output.rstrip())
    ok = result.returncode == expect
    print(
        f"\n-> 退出码 {result.returncode}（预期 {expect}）"
        f"{'  [符合预期]' if ok else '  [不符合预期]'}"
    )
    if contains is not None:
        found = contains in output
        ok = ok and found
        print(f"-> 输出包含「{contains}」：{'是' if found else '否'}  [{'符合预期' if found else '不符合预期'}]")
    if pause:
        input("\n按回车继续...")
    return ok


def narrow_track(project: Path) -> None:
    """把一条 NET_OUT 走线从 10 mil 改成 3 mil，制造 P18 走线宽度违规。"""
    pcb_file = next((project / "pcb").glob("*.epcb2"))
    lines = pcb_file.read_text(encoding="utf-8").splitlines()
    output = []
    changed = False
    for line in lines:
        if (
            not changed
            and '"type":"LINE"' in line
            and '"netName":"NET_OUT"' in line
            and '"width":10' in line
        ):
            head, rest = line.split("||", 1)
            body = rest[:-1] if rest.endswith("|") else rest
            data = json.loads(body)
            data["width"] = 3
            line = (
                head
                + "||"
                + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
                + "|"
            )
            changed = True
        output.append(line)
    if not changed:
        raise SystemExit("没有找到可修改的 NET_OUT 走线，fixture 可能已变更")
    pcb_file.write_text("\n".join(output) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="AudioBoard Copilot 演示脚本")
    parser.add_argument(
        "--pause", action="store_true", help="每步按回车再继续（录屏用）"
    )
    parser.add_argument(
        "--keep", action="store_true", help="保留临时工程目录"
    )
    args = parser.parse_args()

    if not FIXTURE.exists():
        print(f"缺少 fixture: {FIXTURE}", file=sys.stderr)
        return 1

    if PROJECT.exists():
        shutil.rmtree(PROJECT)
    WORK.mkdir(parents=True, exist_ok=True)
    shutil.copytree(FIXTURE, PROJECT)

    print("\nAudioBoard Copilot 演示：从全 PASS 到发现缺陷再到修复")
    print(f"临时工程：{PROJECT}")
    if args.pause:
        input("\n按回车开始...")

    cli = [PYTHON, "-m", "audioboard_copilot"]
    ok = True

    banner(1, "工程概览", "先看解析出了什么：器件、网络、走线、过孔、覆铜")
    ok &= run(cli + ["project", str(PROJECT)], pause=args.pause)

    banner(2, "跑全部规则", "预期：31 条规则全 PASS")
    ok &= run(cli + ["check-project", str(PROJECT)], pause=args.pause)

    banner(3, "注入一个真实缺陷", "把一条 NET_OUT 走线从 10 mil 改成 3 mil")
    narrow_track(PROJECT)
    print("已修改：pcb/*.epcb2 中一条 NET_OUT 走线的 width 10 -> 3")

    banner(4, "再跑规则", "预期：P18 走线宽度 FAIL，并给出证据与修复建议")
    ok &= run(
        cli + ["check-project", str(PROJECT), "--rules", "P18"],
        expect=1,
        pause=args.pause,
    )

    banner(5, "修复后复跑", "把宽度改回 10 mil，预期重新 PASS")
    shutil.rmtree(PROJECT)
    shutil.copytree(FIXTURE, PROJECT)
    ok &= run(cli + ["check-project", str(PROJECT)], pause=args.pause)

    banner(
        6,
        "改版影响对比",
        "两份工程对比：直接告诉你这次改版新增了哪条 FAIL",
    )
    if MODIFIED.exists():
        shutil.rmtree(MODIFIED)
    shutil.copytree(FIXTURE, MODIFIED)
    narrow_track(MODIFIED)
    ok &= run(
        cli
        + [
            "project-diff",
            str(PROJECT),
            str(MODIFIED),
            "--rules",
        ],
        contains="新增 FAIL",
        pause=args.pause,
    )

    report = WORK / "demo_report.html"
    run(
        cli
        + [
            "check-project",
            str(PROJECT),
            "--format",
            "html",
            "--out",
            str(report),
        ]
    )
    print(f"\nHTML 报告：{report}")

    if not args.keep:
        shutil.rmtree(PROJECT, ignore_errors=True)
        shutil.rmtree(MODIFIED, ignore_errors=True)

    print("\n" + "=" * 64)
    print(" 演示结束：" + ("全部符合预期" if ok else "有步骤不符合预期，检查上面输出"))
    print("=" * 64)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
