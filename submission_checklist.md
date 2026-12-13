# 嘉立创 AI 工具生态热身赛提交核对表

> 仓库：`d:\Desktop\嵌赛2027立项\02_嘉立创AI工具赛\audio-board-copilot`
> 当前 commit：`550ec7c`（本表与 README/demo 的 31 条口径修正尚未提交）
> 最后复核：2026-12-13，`python scripts/verify_release.py` 通过
> 未完成项不勾选；真实音频板未提供时，不把 555 练习板写成真实音频板验证。

## 赛事硬要求

| 完成 | 项目 | 当前状态 | 证据/待办 |
|---|---|---|---|
| [ ] | GitHub 仓库 Public | 未完成 | 本机 `remote` 未配置；需要用户先建空仓库并给 URL |
| [x] | README 有话题标签 | 已完成 | `README.md` 顶部 `#嘉立创EDA AI生态热身赛` |
| [x] | ≥3 个可运行案例 | 已完成 | 3 个 spec 案例（含 1 个故意失败）+ 555 `.eprj3` 工程案例 |
| [x] | 真实 EDA 接入记录（DRC 0 违规） | 已完成（555 练习板） | `lceda-pro` 打开工程、跑 DRC、自动关闭；555 DRC 0 违规 |
| [ ] | 3–5 分钟视频链接 | 未完成 | 按 `docs/demo.md` 录制；需要用户出镜/录屏/上传 |
| [ ] | 视频标题/简介带 `#嘉立创EDA AI生态热身赛` | 未完成 | 上传时填写 |
| [ ] | 选择工具生态赛道 | 未完成 | 只能报一个赛道；需要用户本人账号确认 |
| [ ] | 截止 2027-02-12 前提交 | 未完成 | 提交后保存截图 |

## 仓库与 CI

| 完成 | 项目 | 当前状态 | 证据/待办 |
|---|---|---|---|
| [x] | 本地 git 历史连续 | 已完成 | `550ec7c` 及之前 commit |
| [ ] | 推送 GitHub | 未完成 | 前置：用户提供 Public 空仓库 URL |
| [ ] | GitHub Actions `ci` 绿 | 未完成 | 推送后在 Actions 检查 pytest / selfcheck / Build reports |
| [ ] | `audioboard-reports` artifact 可下载 | 未完成 | 推送后检查 |
| [ ] | 打 tag / release | 未确认 | 需用户确认后再执行 `v0.1.0` |
| [x] | README 截图可显示 | 已完成 | `docs/report_screenshot.png` 1440×1000、`docs/board_map_screenshot.png` 1054×1189 |
| [x] | 示例报告链接可点开 | 已完成 | `docs/report_sample.html` |

## 可复现与测试

| 完成 | 项目 | 当前状态 | 证据 |
|---|---|---|---|
| [x] | 测试通过 | 已完成 | 109 passed, 1 skipped |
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
- 没有 GitHub remote、公开仓库和视频；这三项不能写成已完成。
