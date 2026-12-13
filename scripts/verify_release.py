"""发布前一键复核：测试、自检、报告、规则影响、Git 状态。

用途：换人接手或推送 GitHub 前，先跑这一条，确认“代码没坏、报告能出、工作区干净”。
退出码 0 表示全部通过；非 0 表示有检查失败，按输出逐项修。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "eprj3" / "555呼吸灯板"
ARTIFACTS = ROOT / "artifacts"
PYTHON = sys.executable


def _env() -> dict[str, str]:
    env = os.environ.copy()
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(ROOT / "src") + (
        os.pathsep + existing if existing else ""
    )
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def run(name: str, args: list[str]) -> bool:
    print(f"\n=== {name} ===")
    print("$", " ".join(args))
    result = subprocess.run(
        args,
        cwd=ROOT,
        env=_env(),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if result.returncode == 0:
        tail = (result.stdout or "").strip().splitlines()[-3:]
        for line in tail:
            print(line)
        print(f"[PASS] {name}")
        return True
    print(result.stdout)
    print(result.stderr, file=sys.stderr)
    print(f"[FAIL] {name} (exit {result.returncode})")
    return False


def main() -> int:
    if not FIXTURE.exists():
        print(f"缺少 fixture: {FIXTURE}", file=sys.stderr)
        return 1
    ARTIFACTS.mkdir(exist_ok=True)

    checks = [
        ("pytest", [PYTHON, "-m", "pytest", "-q"]),
        (
            "selfcheck",
            [PYTHON, "-m", "audioboard_copilot", "selfcheck", "--fixtures", "fixtures"],
        ),
        (
            "HTML 报告",
            [
                PYTHON,
                "-m",
                "audioboard_copilot",
                "check-project",
                str(FIXTURE),
                "--format",
                "html",
                "--out",
                str(ARTIFACTS / "report.html"),
            ],
        ),
        (
            "SARIF 报告",
            [
                PYTHON,
                "-m",
                "audioboard_copilot",
                "check-project",
                str(FIXTURE),
                "--format",
                "sarif",
                "--out",
                str(ARTIFACTS / "report.sarif"),
            ],
        ),
        (
            "JSON 报告",
            [
                PYTHON,
                "-m",
                "audioboard_copilot",
                "check-project",
                str(FIXTURE),
                "--json",
                "--out",
                str(ARTIFACTS / "report.json"),
            ],
        ),
        (
            "规则影响",
            [
                PYTHON,
                "-m",
                "audioboard_copilot",
                "project-diff",
                str(FIXTURE),
                str(FIXTURE),
                "--rules",
                "--out",
                str(ARTIFACTS / "rule_impact.md"),
            ],
        ),
    ]

    failures = [name for name, args in checks if not run(name, args)]

    print("\n=== Git 状态 ===")
    head = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    ).stdout.strip()
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    ).stdout.strip()
    remote = subprocess.run(
        ["git", "remote", "-v"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    ).stdout.strip()
    print(f"commit: {head or '未知'}")
    print(f"工作区: {'干净' if not status else '有未提交改动'}")
    if status:
        print(status)
    print(f"remote: {remote or '未配置（推 GitHub 前必须配置）'}")

    print("\n=== 产物 ===")
    for path in (
        ARTIFACTS / "report.html",
        ARTIFACTS / "report.sarif",
        ARTIFACTS / "report.json",
        ARTIFACTS / "rule_impact.md",
    ):
        print(f"{'OK ' if path.exists() else 'MISS'} {path.relative_to(ROOT)}")

    print("\n=== 结论 ===")
    if failures:
        print("失败项：" + "、".join(failures))
        return 1
    print("全部通过。可以进入提交/推送/录视频。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
