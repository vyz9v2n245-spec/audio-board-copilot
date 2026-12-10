"""最小 MCP stdio 服务：把工程检查能力暴露给 AI Agent。

不依赖第三方 MCP SDK，按 JSON-RPC 2.0 逐行读写，方便离线环境运行。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .bom import build_bom
from .eda import EdaCliError, run_drc
from .eprj3 import Eprj3Error, load_eprj3
from .fixplan import build_fix_plan
from .report import render_bom_csv
from .rules import RuleStatus, run_project_rules

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "audioboard-copilot"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "check_project",
        "description": (
            "对嘉立创 EDA .eprj3 工程跑 31 条工程规则，返回 PASS/FAIL/UNKNOWN、"
            "证据和修复建议。适合在改板、换料、打样前做结构化设计审查。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "工程文件夹路径或 .eprj3 索引文件路径",
                }
            },
            "required": ["path"],
        },
    },
    {
        "name": "project_summary",
        "description": "读取 .eprj3 工程，返回板子、原理图页、PCB、器件、走线、过孔和板框摘要。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "工程文件夹或索引文件路径"}
            },
            "required": ["path"],
        },
    },
    {
        "name": "bom",
        "description": "从 .eprj3 工程汇总 BOM，返回 CSV 文本。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "工程文件夹或索引文件路径"}
            },
            "required": ["path"],
        },
    },
    {
        "name": "drc_check",
        "description": (
            "调用本机嘉立创 EDA CLI 对工程跑真实 DRC。需要安装 EDA 专业版并保持 CLI 可用。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "工程文件夹或索引文件路径"}
            },
            "required": ["path"],
        },
    },
]


def _text_result(text: str, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


def _request_path(arguments: dict[str, Any]) -> Path:
    raw = str(arguments.get("path") or "").strip()
    if not raw:
        raise ValueError("缺少 path 参数")
    return Path(raw).expanduser()


def _project_summary(project) -> dict[str, Any]:
    return {
        "name": project.name,
        "index": str(project.index_file),
        "boards": project.boards,
        "warnings": project.warnings,
        "pages": [
            {
                "name": page.name,
                "board": page.board,
                "components": len(page.components),
                "nets": len(page.nets),
                "wire_groups": page.wire_count,
            }
            for page in project.pages
        ],
        "pcbs": [
            {
                "name": pcb.name,
                "board": pcb.board,
                "components": len(pcb.components),
                "tracks": pcb.track_count,
                "vias": pcb.via_count,
                "pours": len(pcb.pours),
                "nets": pcb.net_count,
                "outline_mm": pcb.outline_mm,
            }
            for pcb in project.pcbs
        ],
    }


def _call_check_project(arguments: dict[str, Any]) -> dict[str, Any]:
    project = load_eprj3(_request_path(arguments))
    results = run_project_rules(project)
    counts = {status.value: 0 for status in RuleStatus}
    for result in results:
        counts[result.status.value] += 1
    payload = {
        "project": project.name,
        "index": str(project.index_file),
        "summary": counts,
        "fix_plan": build_fix_plan(results),
        "results": [
            {
                "rule_id": result.rule_id,
                "title": result.title,
                "status": result.status.value,
                "message": result.message,
                "evidence": list(result.evidence),
            }
            for result in results
        ],
    }
    return _text_result(json.dumps(payload, ensure_ascii=False, indent=2))


def _call_project_summary(arguments: dict[str, Any]) -> dict[str, Any]:
    project = load_eprj3(_request_path(arguments))
    return _text_result(
        json.dumps(_project_summary(project), ensure_ascii=False, indent=2)
    )


def _call_bom(arguments: dict[str, Any]) -> dict[str, Any]:
    project = load_eprj3(_request_path(arguments))
    return _text_result(render_bom_csv(build_bom(project)))


def _call_drc(arguments: dict[str, Any]) -> dict[str, Any]:
    project = load_eprj3(_request_path(arguments))
    result = run_drc(project.index_file)
    payload = {
        "project": project.name,
        "board": result.board,
        "pcb": result.pcb,
        "passed": result.passed,
        "details": result.details,
    }
    return _text_result(json.dumps(payload, ensure_ascii=False, indent=2))


_TOOL_HANDLERS = {
    "check_project": _call_check_project,
    "project_summary": _call_project_summary,
    "bom": _call_bom,
    "drc_check": _call_drc,
}


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def handle_request(request: dict[str, Any]) -> dict[str, Any] | None:
    """处理一条 JSON-RPC 请求；通知返回 None。"""
    if not isinstance(request, dict):
        return _error(None, -32600, "Invalid Request")
    request_id = request.get("id")
    method = request.get("method")
    if not isinstance(method, str):
        return _error(request_id, -32600, "Invalid Request")

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": __version__},
            },
        }

    if method in ("notifications/initialized", "initialized"):
        return None

    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        params = request.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        handler = _TOOL_HANDLERS.get(str(name))
        if handler is None:
            return _error(request_id, -32602, f"未知工具: {name}")
        if not isinstance(arguments, dict):
            return _error(request_id, -32602, "arguments 必须是对象")
        try:
            result = handler(arguments)
        except (Eprj3Error, EdaCliError, ValueError, OSError) as exc:
            result = _text_result(f"{type(exc).__name__}: {exc}", is_error=True)
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    return _error(request_id, -32601, f"Method not found: {method}")


def serve() -> None:
    """从 stdin 读 JSON-RPC，从 stdout 写响应。"""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            response = _error(None, -32700, f"Parse error: {exc}")
        else:
            response = handle_request(request)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
