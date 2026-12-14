"""同一任务、多家模型厂商实测：验证 AudioBoard Copilot 的 MCP 工具能被不同模型驱动。

用法：
    python scripts/model_compat.py --provider deepseek
    python scripts/model_compat.py --provider zhipu
    python scripts/model_compat.py --provider agnes
    python scripts/model_compat.py --all

每家厂商用同一份任务说明（model_compat/task.md）、同一份 fixture、同一套判分规则，
结果写入 model_compat/results/。记录里不含任何 API Key。

环境变量：
    DEEPSEEK_API_KEY    DeepSeek 官方 API
    GLM_API_KEY         智谱 GLM 官方 API
    AGNES_API_KEY        Agnes API Hub（配合 AGNES_BASE_URL，OpenAI 兼容网关）
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "eprj3" / "555呼吸灯板"
WORK = ROOT / "artifacts" / "model_compat"
RESULTS = ROOT / "model_compat" / "results"
EXPECTED_FILE = ROOT / "model_compat" / "expected.json"

sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from demo_sequence import narrow_track  # noqa: E402

PROVIDERS: dict[str, dict[str, str]] = {
    "deepseek": {
        "label": "DeepSeek 官方 API",
        "url": "https://api.deepseek.com/chat/completions",
        "key_env": "DEEPSEEK_API_KEY",
        "model_id": "deepseek-v4-pro",
        "model_name": "DeepSeek-V4-Pro",
    },
    "zhipu": {
        "label": "智谱 GLM 官方 API",
        "url": "https://open.bigmodel.cn/api/paas/v4/chat/completions",
        "key_env": "GLM_API_KEY",
        "model_id": "glm-5.4",
        "model_name": "GLM-5.4",
    },
    "agnes": {
        "label": "Agnes API Hub（OpenAI 兼容网关）",
        "url": os.environ.get("AGNES_BASE_URL", ""),
        "key_env": "AGNES_API_KEY",
        "model_id": "agnes-3.0-pro",
        "model_name": "Agnes-3.0-Pro",
    },
    # 以下为预留入口：设置对应环境变量后可直接用 --provider 运行，
    # 用 --model 指定该厂商当前可用的模型 ID。
    "moonshot": {
        "label": "月之暗面 Kimi 官方 API",
        "url": "https://api.moonshot.cn/v1/chat/completions",
        "key_env": "MOONSHOT_API_KEY",
        "model_id": "kimi-k2-turbo-preview",
        "model_name": "Kimi-K2",
    },
    "dashscope": {
        "label": "阿里云百炼（通义千问）",
        "url": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        "key_env": "DASHSCOPE_API_KEY",
        "model_id": "qwen-plus",
        "model_name": "Qwen-Plus",
    },
    "siliconflow": {
        "label": "硅基流动（OpenAI 兼容网关）",
        "url": "https://api.siliconflow.cn/v1/chat/completions",
        "key_env": "SILICONFLOW_API_KEY",
        "model_id": "Qwen/Qwen3-235B-A22B-Instruct-2507",
        "model_name": "Qwen3-235B",
    },
    "openai": {
        "label": "OpenAI 官方 API",
        "url": "https://api.openai.com/v1/chat/completions",
        "key_env": "OPENAI_API_KEY",
        "model_id": "gpt-4o",
        "model_name": "GPT-4o",
    },
}


# ---------------------------------------------------------------- MCP 客户端


class McpSession:
    """通过 stdio 逐行 JSON-RPC 调用本工具自带的 MCP 服务。"""

    def __init__(self) -> None:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
        env.setdefault("PYTHONIOENCODING", "utf-8")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "audioboard_copilot", "mcp"],
            cwd=ROOT,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        self._id = 0
        self.request("initialize", {"protocolVersion": "2024-11-05"})
        self.notify("notifications/initialized")

    def _send(self, payload: dict) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def notify(self, method: str) -> None:
        self._send({"jsonrpc": "2.0", "method": method})

    def request(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        payload: dict = {"jsonrpc": "2.0", "id": self._id, "method": method}
        if params is not None:
            payload["params"] = params
        self._send(payload)
        assert self.proc.stdout is not None
        line = self.proc.stdout.readline()
        if not line:
            stderr = self.proc.stderr.read() if self.proc.stderr else ""
            raise RuntimeError(f"MCP 服务无响应: {stderr[:500]}")
        response = json.loads(line)
        if "error" in response:
            raise RuntimeError(f"MCP error: {response['error']}")
        return response["result"]

    def tools(self) -> list[dict]:
        return self.request("tools/list")["tools"]

    def call(self, name: str, arguments: dict) -> str:
        result = self.request("tools/call", {"name": name, "arguments": arguments})
        chunks = []
        for item in result.get("content", []):
            if item.get("type") == "text":
                chunks.append(item.get("text", ""))
        return "\n".join(chunks)

    def close(self) -> None:
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


# ---------------------------------------------------------------- 模型调用


def _to_openai_tools(tools: list[dict]) -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": tool.get("inputSchema", {"type": "object"}),
            },
        }
        for tool in tools
    ]


def _chat(url: str, key: str, payload: dict, timeout: int = 150) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:800]
        raise RuntimeError(f"HTTP {exc.code}: {body}") from exc


def _build_prompt(good_dir: str, bad_dir: str) -> str:
    return (
        "你是硬件设计审查助手。你可以调用 audioboard-copilot 的 MCP 工具检查嘉立创 EDA .eprj3 工程。\n\n"
        f"请检查下面两个工程：\n"
        f"1. 正常工程：{good_dir}\n"
        f"2. 有问题的工程：{bad_dir}\n\n"
        "要求：\n"
        "- 必须调用工具拿结果，不要凭猜测回答。\n"
        "- 最后只输出一个 JSON 对象，不要任何其它文字或代码块标记。字段如下：\n"
        '  {"good_status":"PASS 或 FAIL","good_pass_count":整数,'
        '"broken_status":"PASS 或 FAIL","broken_fail_rules":["规则ID"],'
        '"broken_measured_mm":数字,"broken_limit_mm":数字}\n'
        "- good_status / broken_status 填整体结论：只要有一条 FAIL 就是 FAIL。\n"
        "- broken_measured_mm 填导致 FAIL 的实测值（毫米，保留 3 位小数），"
        "broken_limit_mm 填对应阈值（毫米）。"
    )


def run_provider(
    provider: str,
    max_rounds: int = 8,
    model_id: str | None = None,
    model_name: str | None = None,
) -> dict:
    config = dict(PROVIDERS[provider])
    if model_id:
        config["model_id"] = model_id
        config["model_name"] = model_name or model_id
    key = os.environ.get(config["key_env"], "")
    if not key:
        raise SystemExit(f"缺少环境变量 {config['key_env']}")
    url = config["url"]
    if not url:
        raise SystemExit("缺少 AGNES_BASE_URL")

    good_dir = FIXTURE
    bad_dir = WORK / "555_broken"
    if bad_dir.exists():
        shutil.rmtree(bad_dir)
    WORK.mkdir(parents=True, exist_ok=True)
    shutil.copytree(FIXTURE, bad_dir)
    narrow_track(bad_dir)
    # 用相对路径传给模型，记录里不出现本机绝对路径（MCP 子进程 cwd = 仓库根）
    good_arg = FIXTURE.relative_to(ROOT).as_posix()
    bad_arg = bad_dir.relative_to(ROOT).as_posix()

    session = McpSession()
    started = time.time()
    tool_calls: list[dict] = []
    try:
        tools = _to_openai_tools(session.tools())
        messages: list[dict] = [
            {"role": "user", "content": _build_prompt(good_arg, bad_arg)}
        ]
        final_text = ""
        usage: dict = {}
        for _ in range(max_rounds):
            data = _chat(
                url,
                key,
                {
                    "model": config["model_id"],
                    "messages": messages,
                    "tools": tools,
                    "tool_choice": "auto",
                    "temperature": 0,
                },
            )
            if data.get("usage"):
                usage = data["usage"]
            message = data["choices"][0]["message"]
            calls = message.get("tool_calls") or []
            messages.append(message)
            if not calls:
                final_text = message.get("content") or ""
                break
            for call in calls:
                name = call["function"]["name"]
                raw_args = call["function"].get("arguments") or "{}"
                try:
                    arguments = json.loads(raw_args)
                except json.JSONDecodeError:
                    arguments = {}
                output = session.call(name, arguments)
                tool_calls.append(
                    {
                        "name": name,
                        "arguments": arguments,
                        "output_chars": len(output),
                        "output_head": output[:200],
                    }
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": output,
                    }
                )
        else:
            final_text = ""
    finally:
        session.close()

    latency = round(time.time() - started, 1)
    parsed = _parse_json(final_text)
    checks, passed = _grade(parsed, tool_calls)
    record = {
        "provider": provider,
        "provider_label": config["label"],
        "api_host": url.split("/")[2] if "://" in url else url,
        "model_id": config["model_id"],
        "model_name": config["model_name"],
        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tool_calls": tool_calls,
        "final_answer": final_text.strip(),
        "parsed": parsed,
        "checks": checks,
        "passed": passed,
        "usage": usage,
        "latency_s": latency,
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{provider}.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (RESULTS / f"{provider}.md").write_text(_render_markdown(record), encoding="utf-8")
    return record


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        lines = [line for line in text.splitlines() if not line.startswith("```")]
        text = "\n".join(lines).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return {}
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _close(value: object, target: float, tolerance: float) -> bool:
    if not isinstance(value, (int, float)):
        return False
    return abs(float(value) - target) <= tolerance


def _grade(parsed: dict, tool_calls: list[dict]) -> tuple[dict, bool]:
    expected = json.loads(EXPECTED_FILE.read_text(encoding="utf-8"))
    called = [call["name"] for call in tool_calls]
    rules = parsed.get("broken_fail_rules")
    if isinstance(rules, str):
        rules = [rules]
    checks = {
        "调用了 check_project": called.count("check_project") >= 2,
        "good_status PASS": parsed.get("good_status") == expected["good_status"],
        "good_pass_count 31": parsed.get("good_pass_count")
        == expected["good_pass_count"],
        "broken_status FAIL": parsed.get("broken_status") == expected["broken_status"],
        "broken_fail_rules 仅 P18": rules == expected["broken_fail_rules"],
        "实测值 0.076 mm": _close(
            parsed.get("broken_measured_mm"), expected["broken_measured_mm"], 0.002
        ),
        "阈值 0.15 mm": _close(
            parsed.get("broken_limit_mm"), expected["broken_limit_mm"], 0.002
        ),
    }
    return checks, all(checks.values())


def _render_markdown(record: dict) -> str:
    lines = [
        f"# 模型兼容性验证记录：{record['provider_label']}",
        "",
        f"- 模型：`{record['model_name']}`（API 模型 ID：`{record['model_id']}`）",
        f"- 接入方式：MCP stdio（`python -m audioboard_copilot mcp`）+ OpenAI 兼容 function calling",
        f"- API 主机：`{record['api_host']}`",
        f"- 时间：{record['date']}",
        f"- 耗时：{record['latency_s']} s",
        f"- 结论：**{'通过' if record['passed'] else '未通过'}**",
        "",
        "## 工具调用",
        "",
    ]
    if record["tool_calls"]:
        for index, call in enumerate(record["tool_calls"], 1):
            lines.append(
                f"{index}. `{call['name']}`({json.dumps(call['arguments'], ensure_ascii=False)})"
                f" → 返回 {call['output_chars']} 字符"
            )
    else:
        lines.append("（无工具调用）")
    lines += [
        "",
        "## 模型最终输出",
        "",
        "```json",
        record["final_answer"] or "(空)",
        "```",
        "",
        "## 判分",
        "",
        "| 检查项 | 结果 |",
        "|---|---|",
    ]
    for name, ok in record["checks"].items():
        lines.append(f"| {name} | {'PASS' if ok else 'FAIL'} |")
    if record.get("usage"):
        lines += ["", f"用量：`{json.dumps(record['usage'], ensure_ascii=False)}`"]
    lines.append("")
    return "\n".join(lines)


def write_summary() -> None:
    """从 results/*.json 汇总所有已实测厂商（不依赖本次运行了哪几家）。"""
    records = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(RESULTS.glob("*.json"))
    ]
    records.sort(key=lambda item: item["provider"])
    rows = []
    for record in records:
        rows.append(
            "| {label} | `{name}` / `{model_id}` | {date} | {passed} | `python scripts/model_compat.py --provider {provider}` |".format(
                label=record["provider_label"],
                name=record["model_name"],
                model_id=record["model_id"],
                date=record["date"][:10],
                passed="PASS" if record["passed"] else "FAIL",
                provider=record["provider"],
            )
        )
    table = "\n".join(
        [
            "| 厂商 | 模型名称 / 版本 | 实测日期 | 结果 | 复现命令 |",
            "|---|---|---|---|---|",
            *rows,
        ]
    )
    (RESULTS / "summary.md").write_text(
        "# 模型兼容性实测汇总\n\n" + table + "\n", encoding="utf-8"
    )
    print("\n" + table)


def main() -> int:
    parser = argparse.ArgumentParser(description="模型兼容性实测")
    parser.add_argument("--provider", choices=sorted(PROVIDERS), help="只测一家")
    parser.add_argument("--all", action="store_true", help="测所有已配置 key 的厂商")
    parser.add_argument("--max-rounds", type=int, default=8)
    parser.add_argument("--model", help="覆盖该厂商的默认模型 ID（如 kimi-k2-turbo-preview）")
    parser.add_argument("--model-name", help="记录里显示的模型名称")
    args = parser.parse_args()

    if not args.all and not args.provider:
        parser.error("需要 --provider 或 --all")

    targets = sorted(PROVIDERS) if args.all else [args.provider]
    records: list[dict] = []
    for name in targets:
        if not os.environ.get(PROVIDERS[name]["key_env"]):
            print(f"[跳过] {name}: 未设置 {PROVIDERS[name]['key_env']}")
            continue
        print(f"\n=== 实测 {name}（{PROVIDERS[name]['model_name']}）===")
        try:
            record = run_provider(
                name,
                args.max_rounds,
                model_id=args.model,
                model_name=args.model_name,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[失败] {name}: {exc}")
            continue
        status = "PASS" if record["passed"] else "FAIL"
        print(
            f"[{status}] {name}: 工具调用 {len(record['tool_calls'])} 次，"
            f"耗时 {record['latency_s']} s"
        )
        for check, ok in record["checks"].items():
            print(f"   {'✓' if ok else '✗'} {check}")
        if not record["passed"]:
            print("   模型输出:", record["final_answer"][:500])
        records.append(record)

    if list(RESULTS.glob("*.json")):
        write_summary()
    return 0 if all(record["passed"] for record in records) and records else 1


if __name__ == "__main__":
    raise SystemExit(main())
