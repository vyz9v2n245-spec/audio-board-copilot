# AudioBoard Copilot

[![ci](https://github.com/vyz9v2n245-spec/audio-board-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/vyz9v2n245-spec/audio-board-copilot/actions/workflows/ci.yml)

音频测量 / 声卡板设计助手。输入一份板级需求 `spec`（YAML），输出板级摘要、规则检查报告和改版差异。

嘉立创 EDA「AI 驱动硬件开发工具生态热身赛」工具生态赛道参赛项目。

> 赛事话题：#嘉立创EDA AI生态热身赛

## 当前状态（v0.1，2026-12-13）

阶段 2：真工程解析与深 DFM 规则已完成。

已完成：

- spec v0.1 模型与校验（pydantic，字段严格校验）
- 8 条 spec 级规则，输出 PASS / FAIL / UNKNOWN 与可追溯依据
- `inspect` / `check` / `diff` 三个命令
- 3 个场景案例 + 1 个故意失败案例
- 116 个测试（+1 个需本机 EDA 的集成测试）
- `.eprj3` 解析器：工程索引、器件/BOM、引脚网络、PCB 概况、放置后焊盘与丝印几何
- 多板/多页：按板分组核对原理图与 PCB
- 工程级规则 31 条：BOM、去耦、单引脚网络、原理图/PCB 一致性、板框、电源短路、焊盘数、电源脚悬空、布线完整性、USB 差分、连接器地、I2S 总线、过孔 DFM、晶振负载电容、地网络、工程结构、走线宽度、焊盘尺寸、距板边、丝印压焊盘、差分等长、过孔到焊盘、模拟/数字地隔离，以及 A01–A07 音频板专项规则
- BOM 导出：按供应商编号合并，输出 CSV / Markdown
- 工程差异：换料后对比器件、网络、PCB 统计与走线宽度变化；`project-diff --rules` 输出新增 FAIL / 已修复 / 仍失败
- EDA CLI 封装与 DRC 集成：真实打开工程、跑 DRC、自动关闭会话
- 修复建议（fix plan）：每条 FAIL 输出可执行建议和证据，不自动改工程
- 自包含 HTML 报告：`check-project --format html`，带板框/焊盘/走线/覆铜板图，适合演示和评审；示例见 [docs/report_sample.html](docs/report_sample.html)
  <br>
  <img src="docs/report_screenshot.png" width="720" alt="HTML 报告截图">
  <img src="docs/board_map_screenshot.png" width="520" alt="板图截图">
- SARIF 输出：`check-project --format sarif`，可接 GitHub Code Scanning / CI
- Agent 接入：最小 MCP stdio 服务（`mcp` 命令）+ Agent Skill 说明
- 官方 555 呼吸灯练习：EDA CLI 建工程 → 原理图 → PCB → DRC 0 违规 → BOM/Gerber 导出
- 演示与复核脚本：`scripts/demo_sequence.py`（PASS → 注入缺陷 → FAIL → 修复 → PASS）、`scripts/verify_release.py`（测试/自检/报告/Git 状态）
- 网页版演示：`python scripts/build_demo_page.py` 生成自包含幻灯片 [docs/demo_page.html](docs/demo_page.html)，8 页，数据来自当场运行结果，双击即开、不联网
- 模型兼容性实测：`scripts/model_compat.py` 用同一任务实测 2 家厂商通过，记录见 [model_compat/README.md](model_compat/README.md)
- GitHub 公开仓库与 Actions CI：Python 3.11/3.12/3.13 全部通过（https://github.com/vyz9v2n245-spec/audio-board-copilot）

剩余：

- 3–5 分钟演示视频（脚本见 [docs/demo.md](docs/demo.md)，逐句讲稿见 [docs/script.md](docs/script.md)）
- 真实音频板 `.eprj3` 验证（本地开源工程没有 EDA 工程文件）

本工具不做全自动布局布线，也不做“一句话生成整块可投产 PCB”。它解决的是：换主控、换麦、换 codec 后，电源树、电平、偏置、去耦、BOM 等约束需要重新核对、人工容易漏的问题。

## 快速开始

要求 Python 3.11+。

```powershell
python -m pip install -e .
abcopilot --help
```

不安装也可以直接运行：

```powershell
$env:PYTHONPATH = "src"
python -m audioboard_copilot --help
```

运行测试：

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q
```

一键自检（评委/CI 用）：

```powershell
$env:PYTHONPATH = "src"
python -m audioboard_copilot selfcheck --fixtures fixtures
```

自检会跑 3 个正常 spec、1 个故意失败 spec、spec diff、555 工程解析、31 条工程规则、BOM、工程差异、HTML 报告和 SARIF 输出；全部通过时退出码 0。

## 持续集成

仓库带 GitHub Actions：[ci.yml](.github/workflows/ci.yml)，在 Python 3.11 / 3.12 / 3.13 上安装包、跑 `pytest` 和 `selfcheck`。推送到 GitHub 后自动生效。

## 命令

| 命令 | 作用 | 失败行为 |
|---|---|---|
| `inspect` | 解析 spec，输出板级摘要（器件、电源、接口） | spec 非法时报错退出 |
| `check` | 跑 8 条规则，输出 PASS/FAIL/UNKNOWN 报告 | 存在 FAIL 时退出码为 1 |
| `diff` | 比较两份 spec 的器件、电源轨、接口差异 | 始终退出码 0 |
| `project` | 解析嘉立创 EDA `.eprj3` 工程，输出器件、网络与 PCB 摘要 | 工程非法时报错退出 |
| `check-project` | 对 `.eprj3` 工程跑 31 条工程规则；支持 `--rules` / `--skip` 筛选、Markdown / HTML / SARIF | 存在 FAIL 时退出码为 1 |
| `bom` | 从 `.eprj3` 汇总 BOM，输出 CSV / Markdown | 工程非法时报错退出 |
| `project-diff` | 比较两份 `.eprj3` 工程的器件、网络、PCB 统计与走线宽度变化；`--rules` 输出规则影响 | 工程非法时报错退出 |
| `drc` | 调用嘉立创 EDA CLI 打开工程并跑 DRC，可选 `--all-boards` | 存在违规时退出码为 1 |
| `eda-doctor` | 检查本机 EDA CLI 与编辑器连接状态 | CLI 不可用时退出 |
| `mcp` | 启动最小 MCP stdio 服务，供 AI Agent 调用 | 协议错误时返回 JSON-RPC error |
| `selfcheck` | 一条命令跑完 spec、工程、BOM、差异自检 | 有失败时退出码为 1 |

报告类命令支持 `--json` 和 `--out <文件>`；`check-project` 额外支持 `--format html` 与 `--format sarif`。

### Agent 接入

MCP 配置示例：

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

MCP 工具：`check_project`、`project_summary`、`bom`、`drc_check`。Agent Skill 说明见 [skills/audioboard-copilot/SKILL.md](skills/audioboard-copilot/SKILL.md)。

### 模型兼容性验证

用同一作品版本、同一任务（`model_compat/task.md`）、同一组 fixture 实测不同模型厂商能否通过 MCP 工具
完成同一件检查工作，判分自动进行：

| 厂商 | 模型名称 / 版本 | 结果 |
|---|---|---|
| DeepSeek 官方 API | `DeepSeek-V4-Pro` / `deepseek-v4-pro` | PASS |
| Agnes API Hub | `Agnes-3.0-Pro` / `agnes-3.0-pro` | PASS |

复现：`python scripts/model_compat.py --provider deepseek`（或 `--provider agnes` / `--all`）。
完整方法、测试样例、预期结果与逐家记录见 [model_compat/README.md](model_compat/README.md)。
智谱 GLM 因账号余额不足未完成实测，不计入。

## 测试案例

### 案例 1：验证阶段音频板

输入：[fixtures/specs/case1_validation.yaml](fixtures/specs/case1_validation.yaml)

```powershell
abcopilot inspect fixtures/specs/case1_validation.yaml
abcopilot check fixtures/specs/case1_validation.yaml
```

预期：

- `inspect` 输出 4 个器件、2 个电源轨、4 条连接
- `check` 输出 8 条 PASS，结论“通过：全部规则 PASS”，退出码 0

### 案例 2：测量阶段音频板

输入：[fixtures/specs/case2_measurement.yaml](fixtures/specs/case2_measurement.yaml)

```powershell
abcopilot check fixtures/specs/case2_measurement.yaml --out out/case2_report.md
```

预期：

- 8 条规则全部 PASS
- 报告写入 `out/case2_report.md`，包含 spec SHA-256、规则结果、器件清单、电源与接口表

### 案例 3：换料改版差异

输入：

- 旧版：[case2_measurement.yaml](fixtures/specs/case2_measurement.yaml)（版本 A）
- 新版：[case3_measurement_swap.yaml](fixtures/specs/case3_measurement_swap.yaml)（版本 B）

```powershell
abcopilot diff fixtures/specs/case2_measurement.yaml fixtures/specs/case3_measurement_swap.yaml
```

预期输出：

- 器件：新增 `U5`、`J1`；`U1`、`MK1`、`U2`、`U3`、`U4` 变更
- 电源轨：新增 `5V_A`
- 连接：新增 `LINE_OUT`、`HP_OUT`

### 故意失败案例

输入：[fixtures/specs/case1_invalid_level.yaml](fixtures/specs/case1_invalid_level.yaml)

```powershell
abcopilot check fixtures/specs/case1_invalid_level.yaml
```

预期：`R03`（去耦缺失）与 `R04`（IO 电平不匹配）为 FAIL，退出码 1。

## 官方 555 呼吸灯练习（阶段 0，已完成）

按赛事页面的热身要求，用嘉立创 EDA CLI 完成了一块「锂电池供电、Type-C 充电的 555 呼吸灯板」：

- 客户端：嘉立创 EDA 专业版 4.1.126（CLI `lceda-pro`）
- 原理图：17 个器件（TLC555、TP4056、USB-C、电池座、阻容、LED），用网络标签连接
- PCB：50 × 56 mm 板框，自动布局 + 自动布线
- 验证：DRC 0 违规；网表逐脚核对通过；BOM 与 Gerber 已导出
- Fixture：[fixtures/eprj3/555呼吸灯板](fixtures/eprj3/555呼吸灯板)（自制，可公开）

复现打开：

```powershell
lceda-pro open --path "fixtures/eprj3/555呼吸灯板/555呼吸灯板.eprj3"
```

该练习用于验证 EDA CLI 工具链，并作为后续 `.eprj3` 解析器的真实样例；它不是 AudioBoard Copilot 的功能本体。练习板的 PCB 曾用 EDA 自带自动布局/布线做冒烟验证；后续正式板卡改为手动布局/布线，工具本身不提供自动布线功能。

### 用工具解析这个工程

```powershell
abcopilot project fixtures/eprj3/555呼吸灯板
abcopilot project fixtures/eprj3/555呼吸灯板 --json
```

预期输出：

- 板子 `555_breathing_led`，1 个原理图页，1 个 PCB
- 17 个器件及供应商编号（如 U1 = C7707、J1 = C165948）
- 11 个网络及每个网络的引脚（如 `BAT_P` 包含 `U1.8 VDD`、`U2.5 BAT`）
- PCB 概况：172 段走线、15 个过孔、板框 49.53 × 55.88 mm

### 用工具检查这个工程

```powershell
abcopilot check-project fixtures/eprj3/555呼吸灯板
abcopilot check-project fixtures/eprj3/555呼吸灯板 --json
```

预期：31 条工程级规则全部 PASS（A01–A07 因非音频工程跳过，报告中按 PASS 计），退出码 0；有 FAIL 时退出码 1。

### 用工具跑真实 DRC

前提：本机安装嘉立创 EDA 专业版 4.1.70+，工程处于本地半离线模式。

```powershell
abcopilot eda-doctor
abcopilot drc fixtures/eprj3/555呼吸灯板
abcopilot drc fixtures/eprj3/555呼吸灯板 --all-boards
abcopilot drc fixtures/eprj3/555呼吸灯板 --json
```

预期：

- `eda-doctor` 输出 CLI endpoint、版本匹配与连接状态
- `drc` 输出板子 `555_breathing_led`、PCB `PCB_555`、结果 PASS、违规 0
- 工具自己创建无头会话，跑完自动关闭；不会关闭你手动打开的窗口

### 导出 BOM

```powershell
abcopilot bom fixtures/eprj3/555呼吸灯板
abcopilot bom fixtures/eprj3/555呼吸灯板 --format md
abcopilot bom fixtures/eprj3/555呼吸灯板 --out out/555_BOM.csv
```

CSV 表头兼容嘉立创下单习惯：`Comment, Designator, Footprint, LCSC Part #, Manufacturer, Manufacturer Part, Quantity`。相同供应商编号的器件会合并成一行，位号用逗号连接。

### 比较两份工程

```powershell
abcopilot project-diff 旧工程目录 新工程目录
abcopilot project-diff 旧工程目录 新工程目录 --json
```

输出器件增删改、网络增删与引脚变化、PCB 器件与走线/过孔/板框统计变化。该项不比较布局坐标，避免自动布局造成的噪声。

## 规则表（v0.1）

| 规则 | 内容 | 判据 |
|---|---|---|
| R01 | 电源轨存在性 | 器件引用的电源网络必须在 `power.inputs` 或 `power.rails` 中定义 |
| R02 | 供电电压范围 | 电源轨电压必须落在器件的 `supply_range_v` 内 |
| R03 | 电源去耦 | 有源器件必须声明 100 nF 级去耦电容 |
| R04 | 接口电平一致性 | 连接上各端点 `io_voltage_v` 与网络电平一致（容差 0.05 V） |
| R05 | 电源电流预算 | 已知负载之和不超过电源轨上限的 80% |
| R06 | 音频链路完整性 | 按阶段检查麦克风、前置、ADC/codec、DAC/功放的组合 |
| R07 | BOM 与引用完整性 | part/package 齐全、连接端点存在、网络名不重复 |
| R08 | 麦克风偏置与配置 | 模拟麦偏置在要求范围内；数字麦声明 L/R 选通 |

规则只依赖 spec 声明，不依赖 `.eprj3` 工程，因此可以在画板之前先做一轮约束检查。

### 工程级规则（直接读 `.eprj3`）

| 规则 | 内容 | 判据 |
|---|---|---|
| P01 | BOM 完整性 | 位号唯一，供应商编号与封装齐全 |
| P02 | 电源脚去耦 | 按板核对每个 IC 电源脚所在网络都有电容接到 GND |
| P03 | 单引脚网络 | 非地网络至少连接 2 个引脚 |
| P04 | 原理图/PCB 器件一致性 | 按板分组核对两边位号集合 |
| P05 | 原理图/PCB 网络一致性 | 按板分组核对原理图网络与 PCB 焊盘/走线 |
| P06 | 板框存在性 | 每个 PCB 都有板框尺寸 |
| P07 | 电源对地短路 | 电源脚没有被直接连到地网络 |
| P08 | 封装焊盘数一致性 | 按板分组核对原理图引脚数与 PCB 焊盘数 |
| P09 | IC 电源脚悬空 | 电源脚必须连接到网络 |
| P10 | 布线完整性 | 按板分组核对非地网络是否至少有一段走线 |
| P11 | USB 差分对完整性 | D+/D- 要么都不接（只充电），要么成对接且不短接 |
| P12 | 连接器地引脚 | 连接器的 GND/EH/SHIELD 引脚必须接到地网络 |
| P13 | I2S 总线完整性 | 拆分后的 I2S 网络必须同时有时钟和数据 |
| P14 | 过孔 DFM | 钻孔 ≥0.3 mm、外径 ≥0.6 mm、环宽 ≥0.13 mm |
| P15 | 晶振负载电容 | 晶振两端网络都要有电容到 GND |
| P16 | 地网络存在性 | 每块板至少有一个地网络 |
| P17 | 工程结构完整性 | 索引、原理图页、PCB 文件都存在 |
| P18 | 走线宽度 DFM | 普通走线 ≥0.15 mm，电源走线 ≥0.25 mm |
| P19 | 焊盘尺寸 DFM | 焊盘宽、高均 ≥0.2 mm（从封装 PAD 几何解析） |
| P20 | 器件距板边 | 非连接器焊盘到板框 ≥0.2 mm，连接器允许贴边 |
| P21 | 丝印压焊盘 | 封装顶层/底层丝印线段（含圆弧、圆形标记）不得压焊盘 |
| P22 | 差分对等长 | 自动识别 DP/DN、D+/D- 网络，已布线差分对长度差 ≤5 mm |
| P23 | 过孔到焊盘间距 | 不同网络过孔外径到焊盘矩形 ≥0.1 mm；同网络视为直接相连 |
| P24 | 模拟/数字地隔离 | 存在 AGND 与 GND/DGND/VSS 时，普通器件不得同时连接两类地 |

P02 只核对“同一网络内是否有电容到 GND”，不分析磁珠/电感分隔后的去耦拓扑；P13 在工程只有一个 I2S 总线占位网络时跳过；P15 跳过带电源脚的有源晶振；P20/P21/P23 的焊盘几何来自封装 PAD/POLY 记录，P21 对圆弧做折线近似，P24 是启发式检查，允许电容/磁珠/0R 跨接地，不追踪分割地/星形接地拓扑。

### 音频板专项规则（A01–A07）

| 规则 | 内容 | 判据 |
|---|---|---|
| A01 | 音频电源就近去耦 | 音频器件电源脚到同网络去耦电容焊盘 ≤5 mm |
| A02 | AVDD/DVDD 电源分离 | 同时有 AVDD 与 DVDD 的音频器件，两类电源不得共用网络 |
| A03 | 基准/偏置脚去耦 | VREF/VMID/VCOM/VBIAS 等引脚不得悬空，必须有电容到地 |
| A04 | 模拟地归属 | 存在 AGND 时，音频器件的接地脚必须接到 AGND |
| A05 | I2S 布线与等长 | I2S 网络必须布线，同组网络长度差 ≤20 mm |
| A06 | 模拟/数字区域隔离 | 数字走线不得穿越模拟器件包围盒（终止于器件焊盘的除外） |
| A07 | 覆铜与地连通性 | 覆铜必须有有效网络；地焊盘在覆铜内或有走线/过孔连接；不同地网络覆铜不得同层重叠 |

A 系列规则只在能识别到音频器件（PCM/ES/WM/AK/CS/MS/OPA/NE5532 等）、I2S/AGND 网络或覆铜时生效，否则跳过。它们做的是**结构性排除**：能排掉电源、地、基准、时钟/总线、分区上的常见硬伤，不计算 SNR、THD+N、PSRR，也不替代仿真和实测。

验证状态（2026-12-10）：

- 555 练习板：A01–A07 因非音频工程跳过（报告中按 PASS 计），原 24 条规则无回归
- 合成音频用例：A01–A07 均有 FAIL/PASS 单元测试（去耦过远/过近、AVDD 与 DVDD 共用/分离、VREF 无电容、接地错网、I2S 未布线/已布线、数字走线穿越模拟区、覆铜网络无效/地焊盘未覆盖/地覆铜重叠）
- 真实音频板：本地开源工程（F407/H743 固件、PEQFit）不含 `.eprj3`；OSHWHub 音频工程的公开附件目前只有 3D 文件。拿到真实 `.eprj3` 后可直接跑 `check-project` 验证

## spec 写法

最小示例：

```yaml
schema_version: "0.1"
board:
  name: my-audio-board
  revision: A
  stage: validation        # validation / measurement / final

power:
  inputs:
    - { name: USB_5V, voltage_v: 5.0, max_current_a: 0.5 }
  rails:
    - { name: 3V3, voltage_v: 3.3, max_current_a: 0.3, source: U1 }

components:
  - ref: U1
    role: mcu              # mcu/dac/adc/codec/amp/mic/preamp/ldo/clock/connector/other
    part: 通用主控模块
    package: Module
    supply_rails: [USB_5V]
    supply_range_v: [4.5, 5.5]
    io_voltage_v: 3.3
    current_a: 0.08
    decoupling: [100nF, 10uF]

connections:
  - net: I2S_MIC
    type: i2s
    voltage_v: 3.3
    endpoints:
      - { ref: U1, pin: I2S_IN }
```

完整字段定义见 [model.py](src/audioboard_copilot/spec/model.py)，可运行样例见 [fixtures/specs](fixtures/specs)。

`params` 是器件角色相关的自由字段，例如：

- 模拟麦：`mic_type: analog_measurement`、`bias_v`、`bias_range_v`
- 数字麦：`mic_type: digital_mems`、`lr_pin`
- 前置：`gain_db`
- codec：`adc_bits`、`dac_bits`

## 目录结构

```text
audio-board-copilot/
├─ README.md
├─ acceptance.md
├─ LICENSE
├─ pyproject.toml
├─ src/audioboard_copilot/
│  ├─ cli.py              # 全部 CLI 命令（含 mcp / check-project --format html）
│  ├─ diff.py             # spec 差异
│  ├─ spec/               # spec 模型与加载
│  ├─ eprj3/              # .eprj3 工程解析（索引/原理图/PCB）
│  ├─ eda/                # lceda-pro CLI 封装与 DRC
│  ├─ rules/              # 8 条 spec 规则 + 31 条工程规则（含 A01–A07 音频专项）
│  └─ report/             # Markdown / CSV / HTML 报告
├─ fixtures/
│  ├─ specs/              # 3 个场景案例 + 1 个故意失败案例
│  └─ eprj3/555呼吸灯板/  # 自制的 EDA CLI 练习工程
├─ docs/demo.md           # 演示脚本与真实音频板验证指引
├─ docs/report_sample.html # 555 工程 HTML 检查报告示例
├─ skills/audioboard-copilot/SKILL.md  # Agent Skill 说明
└─ tests/                 # 116 个测试 + 1 个集成测试
```

## 可复现设计

- 不依赖网络、不依赖在线器件库、不依赖 LLM；规则结果确定
- 固定 fixture；报告写入 spec SHA-256，便于核对输入版本
- 固定命令与预期结果；`check` 的退出码可直接用于 CI
- 后续接入嘉立创 EDA 时固定客户端版本（4.1.70+），并记录 DRC 配置
- `.eprj3` fixture 由本仓库自制（555 呼吸灯练习板），不含第三方未公开工程

## 路线图

| 阶段 | 内容 | 状态 |
|---|---|---|
| 0. 骨架 | spec v0.1、8 条 spec 级规则、3 个案例、CLI、官方 555 练习 | 已完成 |
| 1. EDA 接入 | `.eprj3` 解析、初始 9 条工程规则、CLI 封装与 DRC 集成 | 已完成 |
| 2. 规则扩展 | 模拟/数字分区、地、时钟、过孔、DFM 等规则扩展；工程规则最终 31 条 | 已完成 |
| 3. 交付 | 完整 README/验收表、GitHub 仓库/CI、演示视频、提交材料 | 进行中（仓库/CI 已完成，视频待录） |

`.eprj3` 是嘉立创 EDA 专业版的文件夹工程格式（JSON + 纯文本）。CLI 内置于客户端，通过 `lceda-pro` 命令打开工程、执行 JavaScript、调用扩展 API、导出网表/BOM、跑 DRC。

参考：

- 赛事：https://oshwhub.com/activities/ai-hardware-tool-ecosystem
- CLI 文档：https://prodocs.lceda.cn/cn/api/guide/cli.html
- easyeda-cli-skill：https://github.com/easyeda/easyeda-cli-skill

## 与嵌赛项目的关系

- 本仓库是嘉立创参赛作品，工具为新立项，不包含嵌赛板工程文件。
- 团队自己的音频测量板是第一个内部验证对象；公开仓库只使用简化 fixture。
- 换主控、换麦、换 codec 的改版场景来自真实设计需求，但案例数据为自造，可公开复现。

## 许可证

MIT，见 [LICENSE](LICENSE)。
