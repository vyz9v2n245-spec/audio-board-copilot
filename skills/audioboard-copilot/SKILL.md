---
name: audioboard-copilot
description: 对嘉立创 EDA .eprj3 音频/声卡工程做结构化设计审查。用于改板、换料、打样前检查 BOM、电源去耦、AGND/DGND、I2S、焊盘/丝印/过孔 DFM，并输出 PASS/FAIL 证据与修复建议。不用于自动布局布线、电路仿真或噪声指标预测。
---

# AudioBoard Copilot Skill

## 何时使用

- 用户有一个嘉立创 EDA 专业版 `.eprj3` 工程，想知道“这块板能不能打样/有没有硬伤”。
- 改主控、换 ADC/DAC/codec、换 LDO 后，需要重新核对电源、地、去耦和 I2S。
- 需要把设计检查接进 CI，或者让 Agent 在改板后自动复验。

## 前置条件

```powershell
python -m pip install -e .
abcopilot --help
```

不安装时：

```powershell
$env:PYTHONPATH = "src"
python -m audioboard_copilot --help
```

真实 DRC 需要本机安装嘉立创 EDA 专业版，并且 `lceda-pro` CLI 可用。

## 常用命令

```powershell
# 1. 先确认工程解析正确
abcopilot project <工程目录> --json

# 2. 跑 30 条工程规则
abcopilot check-project <工程目录> --json

# 3. 生成可演示的 HTML 报告
abcopilot check-project <工程目录> --format html --out report.html

# 4. 跑真实 DRC（需要 EDA 客户端）
abcopilot drc <工程目录>

# 5. 改完后复跑，比较差异
abcopilot project-diff <旧工程> <新工程>
```

退出码：存在 FAIL 为 1，否则为 0，可直接用于 CI。

## JSON 输出结构

`check-project --json` 返回：

```json
{
  "project": "工程名",
  "index": "xxx.eprj3",
  "summary": {"PASS": 30, "FAIL": 0, "UNKNOWN": 0},
  "fix_plan": [
    {
      "rule_id": "A01",
      "title": "音频电源就近去耦",
      "suggestion": "把去耦电容移到音频电源脚 5 mm 内，并缩短地回流路径。",
      "evidence": ["PCB: U1.8 最近去耦电容 12.00 mm > 5 mm"]
    }
  ],
  "results": [
    {
      "rule_id": "A01",
      "title": "音频电源就近去耦",
      "status": "FAIL",
      "message": "发现 1 个音频电源脚的去耦电容过远",
      "evidence": ["..."]
    }
  ]
}
```

Agent 应优先读 `summary` 和 `fix_plan`；需要逐条解释时再读 `results`。

## MCP 接入

本工具自带最小 MCP stdio 服务：

```json
{
  "mcpServers": {
    "audioboard-copilot": {
      "command": "python",
      "args": ["-m", "audioboard_copilot", "mcp"],
      "env": {"PYTHONPATH": "src"}
    }
  }
}
```

可用工具：

| 工具 | 用途 |
|---|---|
| `check_project` | 跑 30 条工程规则，返回证据与修复建议 |
| `project_summary` | 返回板子、原理图页、PCB、走线、过孔、板框摘要 |
| `bom` | 返回 BOM CSV |
| `drc_check` | 调用本机 EDA CLI 跑真实 DRC |

## 推荐工作流

1. `project_summary` 确认工程解析正确（器件数、网络数、PCB 数）。
2. `check_project` 读取 `summary`；有 FAIL 时按 `fix_plan` 修。
3. 修改后在 EDA 里重新保存工程，再跑一次 `check_project`。
4. 最后跑 `drc_check`；两者都通过再考虑打样。

## 边界

- 只做静态结构检查，不计算 SNR、THD+N、PSRR，不替代仿真和实测。
- 不自动改工程文件；`fix_plan` 只是建议。
- 规则是启发式的，阈值可按真实板调整；误报/漏报要结合证据人工确认。
- 没有解析覆铜/地平面，回流路径和 A06 分区判断是近似。
