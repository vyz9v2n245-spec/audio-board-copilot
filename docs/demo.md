# 演示脚本与真实音频板验证

目标：3–5 分钟讲清楚“问题 → 工具 → 证据 → 修复 → 复验 → 边界”。

## 视频分镜

| 时间 | 画面 | 说什么 |
|---|---|---|
| 0:00–0:25 | 标题 + 一块改版音频板 | 改主控/换 codec 后，电源、地、去耦、I2S 容易漏检查，打样返工成本高 |
| 0:25–1:10 | `project --json` | 工具直接读 `.eprj3`：17 器件、11 网络、172 段走线、15 过孔，不靠截图和手工数 |
| 1:10–2:10 | `check-project` 全 PASS | 31 条规则：BOM、去耦、AGND/DGND、I2S、焊盘/丝印/过孔 DFM、音频 A01–A07 |
| 2:10–2:50 | 制造一个 P18 FAIL | 把一段 `NET_OUT` 走线改到 3 mil，重新检查；展示 FAIL 证据和“修复建议” |
| 2:50–3:20 | 改回 10 mil，复跑 PASS；`drc` | 规则检查 + 真实 DRC 双重确认；退出码可直接进 CI |
| 3:20–3:50 | HTML 板图 + MCP 调用 | 同一份结果给人和 Agent 看：HTML 带板图，MCP 给 Agent 调用；`project-diff --rules` 展示改版影响 |
| 3:50–4:20 | 限制 | 不计算 SNR/THD，不替代仿真和实测；真实音频板验证方法 |

## 口播稿

- 0:00–0:25：这是 AudioBoard Copilot，一个给嘉立创 EDA 工程做设计审查的工具。它不做自动布局布线，解决的是改主控、换 codec、打样前人工容易漏检查的问题。
- 0:25–1:10：它直接解析 `.eprj3` 工程文件，不靠截图：17 个器件、11 个网络、172 段走线、15 个过孔，都能读出来。
- 1:10–2:10：然后跑 31 条工程规则，覆盖 BOM、电源去耦、AGND/DGND、I2S、焊盘/丝印/过孔 DFM，以及音频专项 A01 到 A07。现在这块练习板全部 PASS。
- 2:10–2:50：我故意把一段 `NET_OUT` 走线改到 3 mil，再跑一次。P18 报 FAIL，证据是 0.076 mm 小于 0.15 mm，报告里直接给出修复建议。
- 2:50–3:20：改回 10 mil，复跑 PASS；再跑真实 DRC，也是 0 违规。规则检查和 DRC 都通过再考虑打样。
- 3:20–3:50：同一份结果可以输出 HTML 给评审看，也可以走 MCP 给 Agent 调用；退出码可以直接进 CI。
- 3:50–4:20：边界要说清楚：它做的是结构性排除，不算 SNR、THD，不替代仿真和实测。

## 录制建议

- 分辨率 1920×1080，终端字号调到 18–20，避免评委看不清。
- 先隐藏桌面个人信息和无关窗口；命令逐条执行，留 1–2 秒看结果。
- 录完检查：FAIL 证据、修复建议、复跑 PASS、DRC PASS 四个画面都要出现。

## 演示命令

### 网页版演示（推荐：体面、可停顿、可回翻）

```powershell
python scripts/build_demo_page.py --desktop
```

生成一份自包含的幻灯片页面（双击即开、不联网、无外部依赖）：
`docs/demo_page.html`，加 `--desktop` 会再复制一份到 `D:\Desktop\AudioBoard演示.html`。

页面共 8 页，数据全部来自当场运行的工具输出，不是手写截图：

1. 封面：规则数、器件数、走线数、过孔数
2. 输入：解析出的板图 + 工程结构
3. 检查：31 条规则一览，全 PASS
4. 注入缺陷：把一条 `NET_OUT` 走线改成 3 mil，右侧是 8 × 8 mm 局部放大图，缺陷走线红框标注
5. 抓到 FAIL：P18、证据 `0.076 mm < 0.15 mm`、修复建议
6. 闭环：三步流程 + 修复前后对比 + 31 格规则状态条
7. 改版影响：走线宽度变化表 + 规则影响表（新增 FAIL 1 条）
8. 边界：做什么 / 不做什么 + 四条命令速查

操作：`←` `→` / `空格` 翻页，`1`–`8` 直接跳页，点左侧导航也可切换，点空白处下一页。
录屏时用这个页面当"幻灯片"，终端演示当"现场证据"，两条线交替剪。

### 一条命令跑完整个演示（终端版，录屏用）

```powershell
python scripts/demo_sequence.py --pause
```

脚本会自动完成：工程概览 → 全 PASS → 注入 3 mil 缺陷 → P18 FAIL → 恢复 → PASS → 改版影响对比 → 生成 HTML 报告。
`--pause` 每步按回车再继续，方便边录边讲；不加则一次跑完。

### 手工逐条执行

```powershell
$env:PYTHONPATH = "src"

# 1. 工程解析
python -m audioboard_copilot project fixtures/eprj3/555呼吸灯板 --json

# 2. 正常检查
python -m audioboard_copilot check-project fixtures/eprj3/555呼吸灯板

# 3. 生成 HTML 报告（带板图）
python -m audioboard_copilot check-project fixtures/eprj3/555呼吸灯板 `
  --format html --out "$env:TEMP\555_pass.html"

# 4. 改版规则影响：新增 FAIL / 已修复 / 仍失败
python -m audioboard_copilot project-diff 旧工程 新工程 --rules
```

## 制造一个可复现的 FAIL

复制 fixture，把一条 `NET_OUT` 走线改窄到 3 mil：

```powershell
$demo = "$env:TEMP\555_demo"
Remove-Item -Recurse -Force $demo -ErrorAction SilentlyContinue
Copy-Item -Recurse fixtures/eprj3/555呼吸灯板 $demo

@'
import json
import sys
from pathlib import Path

pcb = next(Path(sys.argv[1]).glob("pcb/*.epcb2"))
lines = pcb.read_text(encoding="utf-8").splitlines()
out = []
for line in lines:
    if '"type":"LINE"' in line and '"netName":"NET_OUT"' in line and '"width":10' in line:
        head, rest = line.split("||", 1)
        body = rest[:-1] if rest.endswith("|") else rest
        data = json.loads(body)
        data["width"] = 3
        line = head + "||" + json.dumps(
            data, ensure_ascii=False, separators=(",", ":")
        ) + "|"
    out.append(line)
pcb.write_text("\n".join(out) + "\n", encoding="utf-8")
'@ | python - $demo

python -m audioboard_copilot check-project $demo
```

预期：退出码 1，`P18 走线宽度 DFM — FAIL`，证据里能看到 `3 mil`；报告末尾出现“修复建议”。

改回 10 mil 或重新复制 fixture，再跑一次：

```powershell
python -m audioboard_copilot check-project fixtures/eprj3/555呼吸灯板
```

预期：`PASS 31`，退出码 0。

## MCP 演示

```powershell
$env:PYTHONPATH = "src"
@'
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"check_project","arguments":{"path":"fixtures/eprj3/555呼吸灯板"}}}
'@ | python -m audioboard_copilot mcp
```

Agent 看到的是同一份 `summary`、`results` 和 `fix_plan`。

## 真实音频板验证

拿到一块真实音频板的 `.eprj3` 后：

```powershell
# 先确认解析正确
python -m audioboard_copilot project "D:\path\to\audio_board" --json

# 跑 31 条规则并留报告
python -m audioboard_copilot check-project "D:\path\to\audio_board" `
  --json --out audio_report.json

# 需要时再跑真实 DRC
python -m audioboard_copilot drc "D:\path\to\audio_board"
```

重点看：

- A01：音频器件电源脚到去耦电容是否 ≤5 mm
- A03：VREF/VMID/VCOM 是否有电容到地
- A04：AGND 存在时，音频器件接地脚是否在 AGND
- A05：I2S 是否布通、长度差是否 ≤20 mm
- A06：数字走线是否穿过模拟区
- A07：覆铜网络是否有效，地焊盘是否被覆铜/走线/过孔连接

如果 A 系列全部跳过，先看 `project --json` 里的器件名称：在 `rules/project.py` 的 `AUDIO_PART_PATTERN` 里补上实际型号前缀即可。如果 P21/P23/A06 出现可疑误报，把对应 evidence 发回来，按真实几何调阈值。

## 边界说明

- 只做静态结构检查，不计算噪声、SNR、THD+N、PSRR。
- 不自动改工程文件；修复建议只供人工确认。
- 没有解析覆铜/地平面，回流路径和 A06 分区判断是近似。
- 最终仍要以真实 DRC、仿真和实测为准。
