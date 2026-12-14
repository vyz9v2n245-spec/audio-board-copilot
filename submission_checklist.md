# 嘉立创 AI 工具生态热身赛提交核对表

> 本地仓库：`d:\Desktop\嵌赛2027立项\02_嘉立创AI工具赛\audio-board-copilot`
> GitHub：`https://github.com/vyz9v2n245-spec/audio-board-copilot`
> 核对基线：`6a4e04b`（GitHub Actions `ci` 成功）
> 最后复核：2026-12-13，`python scripts/verify_release.py` 通过
> 未完成项不勾选；真实音频板未提供时，不把 555 练习板写成真实音频板验证。

## 赛事硬要求

| 完成 | 项目 | 当前状态 | 证据/待办 |
|---|---|---|---|
| [x] | GitHub 仓库 Public | 已完成 | `https://github.com/vyz9v2n245-spec/audio-board-copilot`，API 确认 `private=false` |
| [x] | README 有话题标签 | 已完成 | `README.md` 顶部 `#嘉立创EDA AI生态热身赛` |
| [x] | ≥3 个可运行案例 | 已完成 | 3 个 spec 案例（含 1 个故意失败）+ 555 `.eprj3` 工程案例 |
| [x] | 真实 EDA 接入记录（DRC 0 违规） | 已完成（555 练习板） | `lceda-pro` 打开工程、跑 DRC、自动关闭；555 DRC 0 违规 |
| [ ] | 3–5 分钟视频链接 | 已录制 1 分 42 秒，待上传 | 文件 `D:\Desktop\QQ20261214-193006.mp4`；官方未写最短时长，不要求露脸/专业剪辑 |
| [ ] | 视频标题/简介带 `#嘉立创EDA AI生态热身赛` | 未完成 | 上传时填写 |
| [ ] | 选择工具生态赛道 | 未完成 | 只能报一个赛道；需要用户本人账号确认 |
| [ ] | 截止 2027-02-12 前提交 | 未完成 | 提交后保存截图 |
| [x] | 模型兼容性加分（可选） | 已完成 2 家实测通过 | `model_compat/README.md`：DeepSeek-V4-Pro、Agnes-3.0-Pro；同一任务/同一样例自动判分；GLM 余额不足未计入 |
| [x] | 立项目标完成情况文案 | 已完成 | `submission_summary.md`，可直接复制到提交表单 |

## 仓库与 CI

| 完成 | 项目 | 当前状态 | 证据/待办 |
|---|---|---|---|
| [x] | 本地 git 历史连续 | 已完成 | 推送时本地与 `origin/main` 均为 `6a4e04b` |
| [x] | 推送 GitHub | 已完成 | `main` 已推送并跟踪 `origin/main` |
| [x] | GitHub Actions `ci` 绿 | 已完成 | Python 3.11/3.12/3.13 三个 job 全成功：`https://github.com/vyz9v2n245-spec/audio-board-copilot/actions/runs/49113604545` |
| [x] | `audioboard-reports` artifact 可下载 | 已完成 | Actions run 产物 `audioboard-reports`（8734 B，未过期） |
| [ ] | 打 tag / release | 未确认 | 需用户确认后再执行 `v0.1.0` |
| [x] | README 截图可显示 | 已完成 | `docs/report_screenshot.png` 1440×1000、`docs/board_map_screenshot.png` 1054×1189 |
| [x] | 示例报告链接可点开 | 已完成 | `docs/report_sample.html` |

## 可复现与测试

| 完成 | 项目 | 当前状态 | 证据 |
|---|---|---|---|
| [x] | 测试通过 | 已完成 | 116 passed, 1 skipped |
| [x] | 一键自检 | 已完成 | `python -m audioboard_copilot selfcheck --fixtures fixtures` 全部通过 |
| [x] | 发布复核 | 已完成 | `python scripts/verify_release.py` 最后输出“全部通过” |
| [x] | 报告产物 | 已完成 | `artifacts/report.html`、`report.sarif`、`report.json`、`rule_impact.md` |
| [x] | 命令/规则/测试数一致 | 已完成（本轮修正） | README 555 检查改为 31 PASS；demo 复跑改为 PASS 31 |

## 真实音频板（条件项）

| 完成 | 项目 | 当前状态 | 证据/待办 |
|---|---|---|---|
| [ ] | 用户提供真实音频板 `.eprj3` | 未提供 | 没有工程文件时跳过 A5，不用 555 冒充 |
| [ ] | 解析器件/网络/焊盘/走线 | 未开始 | 拿到工程后按 `docs/demo.md` 跑 `project --json` |
| [ ] | A01–A07 有明确 PASS/FAIL/UNKNOWN | 未开始 | 不允许全 UNKNOWN；记录误报，先不调阈值 |
| [ ] | 报告写明真实音频板与自由场/耳机口径 | 未开始 | 结论必须带数据口径 |

## 边界声明（提交材料必须保留）

- 当前只有 555 练习板 fixture；真实音频板 `.eprj3` 未验证。
- A07 基于 `POUR` 边框，不是 `POURED` 最终铜皮；孤岛/热焊盘/回流路径仍是近似。
- MCP 是最小 stdio 服务，尚未接真实客户端做端到端演示。
- 工具不做自动布局/自动布线，不计算 SNR/THD+N，不替代仿真和实测。
- GitHub 公开仓库与 CI 已完成；仍无演示视频，视频项不能写成已完成。
