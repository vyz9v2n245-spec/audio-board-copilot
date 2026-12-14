# 模型兼容性验证：同一任务说明

目的：验证 AudioBoard Copilot 的 MCP 工具能被不同厂商的大模型驱动完成同一件真实工作，
全部厂商使用**同一作品版本、同一份 fixture、同一段任务说明、同一套判分规则**。

## 任务（所有厂商共用）

给模型一个 MCP 服务（`python -m audioboard_copilot mcp`，提供 `project_summary` / `check_project` / `bom` / `drc_check` 四个工具）和两个工程路径：

1. 正常工程：`fixtures/eprj3/555呼吸灯板`
2. 问题工程：由 `scripts/demo_sequence.py` 的 `narrow_track()` 把一条 `NET_OUT` 走线从 10 mil 改成 3 mil 的临时副本

要求模型**必须调用工具**完成检查，最后只输出一个 JSON：

```json
{
  "good_status": "PASS 或 FAIL",
  "good_pass_count": 31,
  "broken_status": "PASS 或 FAIL",
  "broken_fail_rules": ["规则ID"],
  "broken_measured_mm": 0.076,
  "broken_limit_mm": 0.15
}
```

## 预期结果

见 `expected.json`：

| 字段 | 预期 |
|---|---|
| `good_status` | `PASS` |
| `good_pass_count` | `31` |
| `broken_status` | `FAIL` |
| `broken_fail_rules` | `["P18"]` |
| `broken_measured_mm` | `0.076`（容差 ±0.002） |
| `broken_limit_mm` | `0.15`（容差 ±0.002） |

另外要求工具调用中出现至少 2 次 `check_project`（两个工程各查一次）。

## 判分

`scripts/model_compat.py` 自动完成：起 MCP 子进程、把 4 个工具按 OpenAI function calling 格式交给模型、
执行模型发起的工具调用、解析模型最终 JSON、逐项与 `expected.json` 比对。
全部通过才计为"该厂商实测通过"。

## 运行命令

```powershell
# 单家
python scripts/model_compat.py --provider deepseek
python scripts/model_compat.py --provider zhipu
python scripts/model_compat.py --provider agnes

# 一次性跑完本机已配置 key 的厂商
python scripts/model_compat.py --all
```

需要的环境变量（不会写入仓库）：

| 厂商 | 环境变量 |
|---|---|
| DeepSeek 官方 API | `DEEPSEEK_API_KEY` |
| 智谱 GLM 官方 API | `GLM_API_KEY` |
| Agnes API Hub | `AGNES_API_KEY`、`AGNES_BASE_URL` |

## 记录文件

- `model_compat/results/<provider>.json`：完整记录（工具调用、模型最终输出、逐项判分、耗时、token 用量）
- `model_compat/results/<provider>.md`：可读版记录
- `model_compat/results/summary.md`：多厂商汇总表
