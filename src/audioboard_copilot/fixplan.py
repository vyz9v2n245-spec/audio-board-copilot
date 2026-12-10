"""把 FAIL 规则转成可执行的修复建议。

原则：只给建议，不自动改工程文件。用户确认后再在 EDA 里修改并复跑。
"""

from __future__ import annotations

from .rules import RuleResult, RuleStatus

SPEC_FIXES = {
    "R01": "在 power.inputs 或 power.rails 中补充被引用的电源轨定义。",
    "R02": "换用满足供电范围的电源轨或器件，或调整 supply_range_v。",
    "R03": "给对应电源轨增加去耦电容声明（至少 100nF）。",
    "R04": "统一接口两端电平，或增加电平转换/分压网络。",
    "R05": "降低负载电流、提高电源轨上限，或拆分电源域。",
    "R06": "补齐音频链路中的麦克风、前置、ADC/codec、DAC/功放组合。",
    "R07": "补全 part/package/端点/网络名，保证 BOM 与引用完整。",
    "R08": "按麦克风类型补偏置范围或 L/R 选通配置。",
}

PROJECT_FIXES = {
    "P01": "补全缺失的位号、供应商编号或封装；位号重复时重新编号。",
    "P02": "在每个 IC 电源脚附近增加去耦电容并接到对应地网络。",
    "P03": "删除孤立网络，或把它连接到目标器件引脚。",
    "P04": "在 PCB 中放置/删除对应器件，保证两边位号集合一致。",
    "P05": "在 PCB 中同步原理图网络、补走线或更新焊盘网络。",
    "P06": "在 PCB 板框层绘制闭合板框。",
    "P07": "断开电源脚与地网络的直接连接，检查短路。",
    "P08": "检查封装焊盘数是否与原理图引脚数一致，必要时换封装。",
    "P09": "给悬空电源脚分配正确的电源网络。",
    "P10": "给未布线的非地网络补走线。",
    "P11": "USB D+/D- 成对连接，或两边都不接（仅充电）。",
    "P12": "把连接器的 GND/EH/SHIELD 引脚接到地网络。",
    "P13": "补齐 I2S 的时钟与数据网络，避免只接一半。",
    "P14": "调整过孔：钻孔 ≥0.3 mm、外径 ≥0.6 mm、环宽 ≥0.13 mm。",
    "P15": "给无源晶振两端各加负载电容到地；有源晶振可忽略。",
    "P16": "在每块板上定义至少一个地网络。",
    "P17": "修复工程索引、原理图页或 PCB 文件路径，保证工程完整。",
    "P18": "加宽走线：普通信号 ≥0.15 mm，电源 ≥0.25 mm。",
    "P19": "把焊盘宽高加大到至少 0.2 mm。",
    "P20": "把非连接器焊盘移离板边，保持 ≥0.2 mm 间距。",
    "P21": "移动或裁剪丝印，避免与焊盘重叠。",
    "P22": "调整差分对走线，长度差控制在 5 mm 内。",
    "P23": "移动过孔或焊盘，不同网络间距保持 ≥0.1 mm。",
    "P24": "删除普通器件跨接；需要连接时改用 net tie、0R 或磁珠。",
    "A01": "把去耦电容移到音频电源脚 5 mm 内，并缩短地回流路径。",
    "A02": "分离 AVDD 与 DVDD：独立 LDO，或用磁珠/0R 做单点隔离。",
    "A03": "给 VREF/VMID/VCOM/VBIAS 增加电容到地，避免悬空。",
    "A04": "把音频器件的接地脚改接到 AGND，数字地单独回流。",
    "A05": "补齐 I2S 走线，并把 BCLK/LRCLK/SDATA 长度差控制在 20 mm 内。",
    "A06": "让数字走线绕开模拟区，或把模拟器件/连接器移出数字区。",
}


def suggestion_for(rule_id: str) -> str:
    return (
        PROJECT_FIXES.get(rule_id)
        or SPEC_FIXES.get(rule_id)
        or "按证据逐条修复，修改后重新运行检查。"
    )


def build_fix_plan(results: list[RuleResult]) -> list[dict[str, object]]:
    plan: list[dict[str, object]] = []
    for result in results:
        if result.status is not RuleStatus.FAIL:
            continue
        plan.append(
            {
                "rule_id": result.rule_id,
                "title": result.title,
                "suggestion": suggestion_for(result.rule_id),
                "evidence": list(result.evidence),
            }
        )
    return plan


def render_fix_plan_section(plan: list[dict[str, object]]) -> list[str]:
    if not plan:
        return []
    lines = ["", "## 修复建议", ""]
    for item in plan:
        lines += [
            f"### {item['rule_id']} {item['title']}",
            "",
            f"- 建议：{item['suggestion']}",
        ]
        evidence = item.get("evidence") or []
        if evidence:
            lines.append("- 证据：")
            for entry in evidence[:5]:
                lines.append(f"  - {entry}")
        lines.append("")
    return lines
