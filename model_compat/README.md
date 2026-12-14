# 模型兼容性验证记录

赛事加分项要求：使用模型的作品，需用**同一作品版本 + 同一组测试样例**验证多个模型厂商；
每家注明模型名称及版本，并附测试样例、预期结果、运行命令；只统计实测通过的厂商，同一家只计一次。

本目录就是 AudioBoard Copilot 的模型兼容性验证材料：

| 文件 | 说明 |
|---|---|
| `task.md` | 同一任务说明（所有厂商共用） |
| `expected.json` | 预期结果与判分阈值 |
| `results/<provider>.md` | 单家实测记录：模型、版本、工具调用、最终输出、逐项判分 |
| `results/<provider>.json` | 同上，机器可读 |
| `results/summary.md` | 多厂商汇总表 |
| `../scripts/model_compat.py` | 实测脚本：起 MCP 子进程、按 OpenAI function calling 驱动模型、自动判分 |

## 接入方式

工具侧提供 MCP stdio 服务（`python -m audioboard_copilot mcp`，4 个工具：
`project_summary` / `check_project` / `bom` / `drc_check`）和 Agent Skill。
模型侧走各厂商的 OpenAI 兼容 Chat Completions + function calling 接口，由脚本完成工具调用回环。
全程离线之外只访问厂商 API；API Key 只从环境变量读取，不写入仓库和记录。

## 同一任务

见 [task.md](task.md)。两份工程：正常工程 `fixtures/eprj3/555呼吸灯板`；问题工程由
`scripts/demo_sequence.py` 的 `narrow_track()` 把一条 `NET_OUT` 走线从 10 mil 改成 3 mil 的副本。
模型必须调用工具检查两者，并输出约定 JSON。判分项：工具调用、正常工程 PASS 且 31 条、问题工程 FAIL、
唯一失败规则 P18、实测值 0.076 mm、阈值 0.15 mm（详见 [expected.json](expected.json)）。

## 实测结果（汇总）

| 厂商 | 模型名称 / 版本 | 实测日期 | 结果 | 复现命令 |
|---|---|---|---|---|
| DeepSeek 官方 API | `DeepSeek-V4-Pro` / `deepseek-v4-pro` | 2026-12-14 | PASS | `python scripts/model_compat.py --provider deepseek` |
| Agnes API Hub（OpenAI 兼容网关） | `Agnes-3.0-Pro` / `agnes-3.0-pro` | 2026-12-14 | PASS | `python scripts/model_compat.py --provider agnes` |

实测通过 **2 家**（同一作品版本、同一组测试样例）。逐项结果见 `results/deepseek.md`、`results/agnes.md`。

未计入的情况：
- 智谱 GLM（`open.bigmodel.cn`）：本机 key 可查到模型列表，但调用返回 HTTP 429 `余额不足或无可用资源包`，
  没有完成实测，**不计入**；充值后运行 `python scripts/model_compat.py --provider zhipu` 即可补测。
- 其余预留厂商（月之暗面 / 阿里云百炼 / 硅基流动 / OpenAI）：本机未配置 key，未实测，不计入。

## 运行命令

```powershell
$env:PYTHONPATH = "src"

# 单家
python scripts/model_compat.py --provider deepseek
python scripts/model_compat.py --provider agnes

# 所有本机已配置 key 的厂商（未配置的自动跳过）
python scripts/model_compat.py --all
```

需要的最低要求：Python 3.11+、本仓库依赖已安装、对应厂商的环境变量已设置。

| 厂商 | 环境变量 | 默认模型 ID |
|---|---|---|
| DeepSeek 官方 | `DEEPSEEK_API_KEY` | `deepseek-v4-pro` |
| 智谱 GLM 官方 | `GLM_API_KEY` | `glm-5.4` |
| Agnes API Hub | `AGNES_API_KEY`、`AGNES_BASE_URL` | `agnes-3.0-pro` |
| 月之暗面 Kimi | `MOONSHOT_API_KEY` | `kimi-k2-turbo-preview`（可用 `--model` 覆盖） |
| 阿里云百炼 | `DASHSCOPE_API_KEY` | `qwen-plus`（可用 `--model` 覆盖） |
| 硅基流动 | `SILICONFLOW_API_KEY` | `Qwen/Qwen3-235B-A22B-Instruct-2507`（可用 `--model` 覆盖） |
| OpenAI 官方 | `OPENAI_API_KEY` | `gpt-4o`（可用 `--model` 覆盖） |

指定其它模型：

```powershell
python scripts/model_compat.py --provider moonshot --model kimi-k2-turbo-preview --model-name Kimi-K2
```

## 新增一家厂商

1. 在 `scripts/model_compat.py` 的 `PROVIDERS` 里加一项（label、OpenAI 兼容 URL、key 环境变量、模型 ID）。
2. `python scripts/model_compat.py --provider <名字>` 跑通。
3. 把 `results/<名字>.md`、`results/<名字>.json` 和 `results/summary.md` 一起提交。

## 说明

- 记录只保存模型名称/ID、API 主机、工具调用、最终输出、判分、耗时与 token 用量，不保存任何密钥。
- 这里验证的是"模型能否通过 MCP 工具完成检查任务"，不是模型本身的排行榜；不同厂商可能返回不同措辞，
  判分只看约定 JSON 的字段值。
- 本工具本身不依赖大模型即可运行（工具生态赛道"模型按需接入"）；模型接入是为了让 Agent 场景可用，
  也是兼容性加分的验证材料。
