# 目标验收表

对应嘉立创「AI 驱动硬件开发工具生态热身赛」工具生态赛道的硬要求。状态按仓库实际代码更新，不把计划写成结果。

| # | 验收项 | 赛事要求 | 状态 | 证据 |
|---|---|---|---|---|
| 1 | 新立项公开仓库 | 赛事期间新建 GitHub 公开仓库，保留真实连续 commit | 已完成 | https://github.com/vyz9v2n245-spec/audio-board-copilot；核对时 main `6a4e04b`；CI 成功 |
| 2 | 中文 README | 安装步骤、运行命令、预期结果 | 已完成 | `README.md` |
| 3 | 至少 3 个可运行测试案例 | 输入、命令、预期结果、实际结果 | 已完成 | spec 级 3 个案例（含 1 个故意失败）+ 555 `.eprj3` 工程案例；`fixtures/specs/`、`fixtures/eprj3/`、`tests/` |
| 4 | 真实接入嘉立创 EDA | 解析 `.eprj3`、调用 CLI、跑 DRC，不能 mock | 已完成 | 解析 + 31 条工程规则 + `lceda-pro` DRC 集成；555 工程 DRC PASS |
| 5 | 项目演示视频 | 真实输入、操作过程、结果、异常处理 | 已录制，待上传并填链接 | 录屏 1 分 42 秒（`QQ20261214-193006.mp4`）；上传时标题/简介带话题 |
| 6 | 话题标签 | README 与视频简介保留 `#嘉立创EDA AI生态热身赛` | README 已完成 | `README.md` 顶部 |
| 7 | 可复现 | 固定版本、fixture、命令、预期结果 | 已完成（spec 级） | 报告含 spec SHA-256；无网络、无 LLM 依赖 |
| 8 | 模型说明（可选加分） | 如接入模型，注明名称/版本并附样例、预期结果、运行命令 | 已完成（2 家通过） | `model_compat/README.md`：DeepSeek-V4-Pro、Agnes-3.0-Pro；GLM 余额不足未计入 |

## 阶段 0 验收（2026-12-09）

- [x] Python 包结构与 CLI 入口
- [x] spec v0.1 模型与 YAML 加载
- [x] 8 条 spec 级规则，PASS/FAIL/UNKNOWN + 依据
- [x] `inspect`、`check`、`diff` 三个命令
- [x] 3 个场景案例 + 1 个故意失败案例
- [x] 自动化测试通过（116 个默认运行 + 1 个 EDA 集成测试）
- [x] 推送到 GitHub 公开仓库
- [x] 安装嘉立创 EDA 专业版 4.1.126（满足 4.1.70+）
- [x] 跑通官方练习：锂电池 + Type-C 充电的 555 呼吸灯板
  - [x] 原理图 17 个器件，网表逐脚核对
  - [x] PCB 自动布局 + 自动布线，50 × 56 mm 板框
  - [x] DRC 0 违规
  - [x] BOM 与 Gerber 导出
- [x] 自制 `.eprj3` fixture 入库：`fixtures/eprj3/555呼吸灯板/`
- [x] 工具侧解析 `.eprj3`：17 个器件、11 个网络、BOM 字段、PCB 概况

## 阶段 1 验收（已完成）

- [x] `.eprj3` 解析：工程索引、器件、引脚、网络、BOM 字段
- [x] PCB 概况：器件、焊盘网络、走线/过孔数量、板框尺寸
- [x] `project` 命令输出 Markdown / JSON
- [x] `check-project` 命令：工程级规则（当前 31 条，见 README 规则表）
- [x] `bom` 命令：按供应商编号合并，输出 CSV / Markdown
- [x] `lceda-pro` CLI 封装：打开工程、跑 DRC、自动关闭会话
- [x] 工程检查报告：规则结果与真实工程数据对应
- [x] `drc` 命令：真实 DRC 违规项输出与退出码，支持 `--all-boards`
- [x] EDA 集成测试：本机 4.1.126 实测 DRC PASS
- [x] `selfcheck` 一键自检：spec、工程规则、BOM、差异、HTML/SARIF 报告全部通过

## 阶段 2 验收（已完成）

- [x] 工程差异：器件、网络、PCB 统计的增删改
- [x] 多板/多页工程按板分组核对
- [x] 工程级规则扩展到 31 条（含 USB 差分、连接器地、I2S 总线、过孔 DFM、晶振负载电容、地网络、工程结构、走线/焊盘/丝印 DFM、音频板专项 A01–A07）
- [x] 换器件后规则重新检查与影响说明：`project-diff --rules` 输出新增 FAIL / 已修复 / 仍失败
- [x] 过孔 DFM：钻孔/外径/环宽下限
- [x] 晶振负载电容：两端网络均有电容到 GND
- [x] 地网络存在性：每块板至少一个地网络
- [x] 工程结构完整性：索引/原理图/PCB 文件存在
- [x] 走线宽度 DFM：普通/电源走线下限
- [x] 焊盘尺寸 DFM：焊盘宽高 ≥0.2 mm
- [x] 器件距板边：非连接器焊盘距板框 ≥0.2 mm
- [x] 丝印压焊盘：封装 POLY 丝印（含圆弧/圆形标记）与焊盘相交检查
- [x] 差分对等长：DP/DN、D+/D- 已布线差分对长度差 ≤5 mm
- [x] 过孔到焊盘间距：不同网络 ≥0.1 mm
- [x] 模拟/数字地隔离：普通器件不得同时连接 AGND 与 GND/DGND/VSS（电容/磁珠/0R 豁免）
- [x] 音频电源就近去耦：音频器件电源脚到去耦电容 ≤5 mm
- [x] AVDD/DVDD 电源分离：同时有 AVDD 与 DVDD 时不得共用网络
- [x] 基准/偏置脚去耦：VREF/VMID/VCOM/VBIAS 必须有电容到地
- [x] 模拟地归属：存在 AGND 时音频器件接地脚必须接 AGND
- [x] I2S 布线与等长：I2S 网络必须布线，长度差 ≤20 mm
- [x] 模拟/数字区域隔离：数字走线不得穿越模拟区
- [x] 覆铜与地连通性：覆铜网络有效、地焊盘被覆铜/走线/过孔连接、不同地覆铜不重叠
- [x] 有源晶振豁免：带电源脚的晶振不再要求负载电容
- [x] 修复建议：每条 FAIL 输出可执行建议与证据，不自动改工程
- [x] HTML 报告：`check-project --format html` 自包含报告，含板框/焊盘/走线/覆铜板图（示例 `docs/report_sample.html`）
- [x] README 截图：HTML 报告与板图（`docs/report_screenshot.png`、`docs/board_map_screenshot.png`）
- [x] 规则筛选：`check-project --rules` / `--skip`，便于 CI 只跑关键规则
- [x] 发布前复核脚本：`scripts/verify_release.py`（测试/自检/报告/规则影响/Git 状态）
- [x] 一键演示脚本：`scripts/demo_sequence.py`（PASS → 注入缺陷 → FAIL → 修复 → PASS）
- [x] GitHub 推送脚本：`scripts/push_github.ps1`（检查工作区、配置 origin、推送 main）
- [x] SARIF 输出：`check-project --format sarif`，可接 GitHub Code Scanning / CI
- [x] Agent 接入：最小 MCP stdio 服务（`mcp` 命令）+ Agent Skill 说明
- [x] 演示脚本：`docs/demo.md`（分镜、命令、FAIL/PASS 复现）

## 阶段 3 验收（进行中）

- [x] GitHub Actions CI：Python 3.11/3.12/3.13 + pytest + selfcheck；已跑绿（run 49113604545）
- [x] 提交核对表：`submission_checklist.md`
- [x] README 与验收表终稿（规则表、Agent 接入、演示脚本）
- [x] 3–5 分钟演示脚本、口播稿与分镜（`docs/demo.md`）
- [x] 网页版演示：`scripts/build_demo_page.py` → `docs/demo_page.html`
- [x] 模型兼容性实测：同一任务实测 2 家通过（`scripts/model_compat.py`、`model_compat/`）
- [x] 提交说明文案：`submission_summary.md`（立项目标逐项完成情况）
- [ ] 真实音频板 `.eprj3` 验证（待提供工程文件）
- [x] 实际录制演示视频（1 分 42 秒，待上传）
- [x] 推送到 GitHub 公开仓库
- [ ] 赛事提交材料完整（待上传视频 + 赛事页提交）
