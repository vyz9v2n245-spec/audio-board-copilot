"""嘉立创 EDA 专业版 CLI（`lceda-pro`）封装。

只用于打开工程、执行只读检查与导出，不做自动布局 / 自动布线。
所有会话由本模块创建并负责关闭，绝不关闭用户手动打开的窗口。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CLI_NAME = "lceda-pro"

COMMON_PATHS = (
    Path(r"D:\lceda-pro\lceda-pro.exe"),
    Path(r"C:\Program Files\lceda-pro\lceda-pro.exe"),
    Path(r"C:\Program Files (x86)\lceda-pro\lceda-pro.exe"),
)


class EdaCliError(Exception):
    """CLI 不可用、命令失败或返回结构异常。"""


@dataclass
class EdaEnvelope:
    ok: bool
    value: Any = None
    error: dict[str, Any] | None = None
    logs: list[Any] = field(default_factory=list)
    duration_ms: int | None = None


@dataclass
class DrcResult:
    board: str
    pcb: str
    passed: bool
    details: list[Any] = field(default_factory=list)


def find_executable() -> str | None:
    found = shutil.which(CLI_NAME)
    if found:
        return found
    for candidate in COMMON_PATHS:
        if candidate.is_file():
            return str(candidate)
    return None


def require_executable() -> str:
    executable = find_executable()
    if not executable:
        raise EdaCliError(
            "找不到 lceda-pro。请安装嘉立创 EDA 专业版 4.1.70+，"
            "并确认安装目录已加入 PATH。"
        )
    return executable


def _parse_envelope(stdout: str) -> EdaEnvelope:
    text = stdout.strip()
    data: dict[str, Any] | None = None
    if text:
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                data = parsed
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}")
            if start >= 0 and end > start:
                try:
                    parsed = json.loads(text[start : end + 1])
                    if isinstance(parsed, dict):
                        data = parsed
                except json.JSONDecodeError:
                    data = None
    if data is None:
        raise EdaCliError(f"CLI 返回的不是 JSON:\n{stdout[:2000]}")
    return EdaEnvelope(
        ok=bool(data.get("ok")),
        value=data.get("value"),
        error=data.get("error"),
        logs=data.get("logs") or [],
        duration_ms=data.get("durationMs"),
    )


def run_command(args: list[str], timeout: int = 120) -> EdaEnvelope:
    executable = require_executable()
    env = os.environ.copy()
    try:
        completed = subprocess.run(
            [executable, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise EdaCliError(f"lceda-pro 命令超时（{timeout}s）: {' '.join(args)}") from exc
    except OSError as exc:
        raise EdaCliError(f"无法启动 lceda-pro: {exc}") from exc

    if not completed.stdout.strip() and completed.returncode != 0:
        raise EdaCliError(
            f"lceda-pro 返回码 {completed.returncode}，且没有输出。\n"
            f"stderr: {completed.stderr[:2000]}"
        )
    envelope = _parse_envelope(completed.stdout)
    if not envelope.ok:
        message = (envelope.error or {}).get("message") or "未知错误"
        code = (envelope.error or {}).get("code") or "ERROR"
        raise EdaCliError(f"{code}: {message}")
    return envelope


def doctor() -> dict[str, Any]:
    envelope = run_command(["doctor"], timeout=30)
    value = envelope.value
    return value if isinstance(value, dict) else {"raw": value}


def open_project(project_index: Path, timeout: int = 180) -> str:
    envelope = run_command(
        ["open", "--path", str(project_index.resolve()), "--headless", "true"],
        timeout=timeout,
    )
    value = envelope.value or {}
    session_id = value.get("sessionId") if isinstance(value, dict) else None
    if not session_id:
        raise EdaCliError(f"打开工程失败，CLI 未返回 sessionId: {value}")
    return str(session_id)


def close_session(session_id: str) -> None:
    for attempt in range(2):
        try:
            run_command(
                ["session", "close", "--session", session_id, "--destroy"],
                timeout=30,
            )
            return
        except EdaCliError:
            if attempt == 0:
                time.sleep(1)
    # 关闭失败时兜底 abort；只针对本模块自己创建的会话
    try:
        run_command(["session", "abort", "--session", session_id], timeout=30)
    except EdaCliError:
        pass


def invoke(session_id: str, code: str, timeout: int = 180) -> Any:
    handle = tempfile.NamedTemporaryFile(
        mode="w", suffix=".js", delete=False, encoding="utf-8"
    )
    try:
        handle.write(code)
        handle.close()
        envelope = run_command(
            [
                "invoke",
                "--session",
                session_id,
                "--code-file",
                handle.name,
                "--timeout",
                str(timeout * 1000),
                "--ext-uuid",
                "eda",
            ],
            timeout=timeout + 30,
        )
        return envelope.value
    finally:
        try:
            os.unlink(handle.name)
        except OSError:
            pass


DRC_CODE = r"""
let boards = [];
for (let attempt = 0; attempt < 10; attempt += 1) {
  try {
    await eda.dmt_Project.waitForReady();
  } catch (e) {
    // 工程树可能仍在初始化，继续重试
  }
  boards = await eda.dmt_Board.getAllBoardsInfo();
  if (boards && boards.length) break;
  await new Promise((resolve) =>
    eda.sys_Timer.setTimeoutTimer("drc-wait-" + attempt + "-" + Math.random(), 1000, resolve)
  );
}
if (!boards || !boards.length) {
  return { error: "工程内没有板子（工程树未就绪或工程为空）" };
}
const board = boards[0];
if (!board.pcb || !board.pcb.uuid) {
  return { error: "板子没有关联 PCB" };
}
const tabId = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
const ready = await eda.dmt_EditorControl.waitForDocumentReady(tabId);
if (!ready) {
  return { error: "PCB 文档未就绪" };
}
const details = await eda.pcb_Drc.check(true, false, true);
const passed = await eda.pcb_Drc.check(true, false, false);
return {
  board: board.name,
  pcb: board.pcb.name,
  passed: !!passed,
  details: details || [],
};
"""


def run_drc(project_index: Path, timeout: int = 240) -> DrcResult:
    session_id = open_project(project_index)
    try:
        value = invoke(session_id, DRC_CODE, timeout=timeout)
    finally:
        close_session(session_id)

    if not isinstance(value, dict):
        raise EdaCliError(f"DRC 返回结构异常: {value}")
    if value.get("error"):
        raise EdaCliError(str(value["error"]))
    return DrcResult(
        board=str(value.get("board") or ""),
        pcb=str(value.get("pcb") or ""),
        passed=bool(value.get("passed")),
        details=list(value.get("details") or []),
    )


DRC_ALL_CODE = r"""
let boards = [];
for (let attempt = 0; attempt < 10; attempt += 1) {
  try {
    await eda.dmt_Project.waitForReady();
  } catch (e) {
    // 工程树可能仍在初始化，继续重试
  }
  boards = await eda.dmt_Board.getAllBoardsInfo();
  if (boards && boards.length) break;
  await new Promise((resolve) =>
    eda.sys_Timer.setTimeoutTimer("drc-all-wait-" + attempt + "-" + Math.random(), 1000, resolve)
  );
}
if (!boards || !boards.length) {
  return { error: "工程内没有板子（工程树未就绪或工程为空）" };
}
const results = [];
for (const board of boards) {
  if (!board.pcb || !board.pcb.uuid) {
    results.push({
      board: board.name,
      pcb: "",
      passed: false,
      details: ["板子没有关联 PCB"],
    });
    continue;
  }
  try {
    const tabId = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
    const ready = await eda.dmt_EditorControl.waitForDocumentReady(tabId);
    if (!ready) {
      results.push({
        board: board.name,
        pcb: board.pcb.name,
        passed: false,
        details: ["PCB 文档未就绪"],
      });
      continue;
    }
    const details = await eda.pcb_Drc.check(true, false, true);
    const passed = await eda.pcb_Drc.check(true, false, false);
    results.push({
      board: board.name,
      pcb: board.pcb.name,
      passed: !!passed,
      details: details || [],
    });
  } catch (e) {
    results.push({
      board: board.name,
      pcb: board.pcb.name,
      passed: false,
      details: [String(e)],
    });
  }
}
return { results };
"""


def run_drc_all(project_index: Path, timeout: int = 360) -> list[DrcResult]:
    session_id = open_project(project_index)
    try:
        value = invoke(session_id, DRC_ALL_CODE, timeout=timeout)
    finally:
        close_session(session_id)

    if not isinstance(value, dict):
        raise EdaCliError(f"DRC 返回结构异常: {value}")
    if value.get("error"):
        raise EdaCliError(str(value["error"]))
    raw_results = value.get("results")
    if not isinstance(raw_results, list):
        raise EdaCliError(f"DRC 结果结构异常: {value}")
    return [
        DrcResult(
            board=str(item.get("board") or ""),
            pcb=str(item.get("pcb") or ""),
            passed=bool(item.get("passed")),
            details=list(item.get("details") or []),
        )
        for item in raw_results
        if isinstance(item, dict)
    ]
