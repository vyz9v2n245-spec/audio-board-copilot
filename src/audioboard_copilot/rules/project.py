"""`.eprj3` 工程级规则（v0.1）。

与 spec 级规则的区别：这些规则直接读真实工程的器件、引脚网络和 PCB 数据，
不依赖用户填写的 YAML 声明。
"""

from __future__ import annotations

import re

from ..eprj3 import Eprj3Project
from .base import RuleResult, RuleStatus

GROUND_NETS = {"GND", "AGND", "DGND", "VSS", "0V", "GROUND"}

POWER_PIN_PATTERN = re.compile(
    r"^(VCC|VDD|VBAT|BAT|VIN|VBUS|AVDD|DVDD|VDDA|VDDIO|IOVDD|VREF|V\+|3V3|5V)",
    re.IGNORECASE,
)


def _is_ground_net(net: str) -> bool:
    return net.strip().upper() in GROUND_NETS


def _is_power_pin(pin_name: str) -> bool:
    return bool(POWER_PIN_PATTERN.match(pin_name.strip()))


def _is_ic(ref: str) -> bool:
    return ref.strip().upper().startswith("U")


def _is_capacitor(ref: str) -> bool:
    return ref.strip().upper().startswith("C")


def rule_p01_bom_completeness(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    total = 0
    seen_refs: set[str] = set()

    for page in project.pages:
        for component in page.components:
            total += 1
            if component.ref in seen_refs:
                issues.append(f"位号重复: {component.ref}")
            seen_refs.add(component.ref)
            if not component.supplier_part:
                issues.append(f"{component.ref} 缺少供应商编号")
            if not component.footprint:
                issues.append(f"{component.ref} 缺少封装")

    if not total:
        return RuleResult(
            rule_id="P01",
            title="BOM 完整性",
            status=RuleStatus.UNKNOWN,
            message="工程内没有解析到器件",
        )
    if issues:
        return RuleResult(
            rule_id="P01",
            title="BOM 完整性",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 处 BOM 问题",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P01",
        title="BOM 完整性",
        status=RuleStatus.PASS,
        message=f"{total} 个器件的位号、供应商编号、封装齐全",
    )


def rule_p02_decoupling(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0

    for page in project.pages:
        capacitors = [
            component
            for component in page.components
            if _is_capacitor(component.ref) and len(component.pins) >= 2
        ]
        for component in page.components:
            if not _is_ic(component.ref):
                continue
            for pin in component.pins:
                if not _is_power_pin(pin.name) or not pin.net:
                    continue
                if _is_ground_net(pin.net):
                    continue
                checked += 1
                has_decoupling = False
                for capacitor in capacitors:
                    nets = {item.net for item in capacitor.pins if item.net}
                    if pin.net in nets and any(_is_ground_net(net) for net in nets):
                        has_decoupling = True
                        break
                if not has_decoupling:
                    issues.append(
                        f"{component.ref}.{pin.number} {pin.name}（{pin.net}）"
                        f" 没有去耦电容到 GND"
                    )

    if not checked:
        return RuleResult(
            rule_id="P02",
            title="电源脚去耦",
            status=RuleStatus.UNKNOWN,
            message="没有识别到 IC 的电源脚，无法检查去耦",
        )
    if issues:
        return RuleResult(
            rule_id="P02",
            title="电源脚去耦",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个电源脚缺少去耦电容",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P02",
        title="电源脚去耦",
        status=RuleStatus.PASS,
        message=f"检查 {checked} 个 IC 电源脚，均有电容连接到 GND",
    )


def rule_p03_single_pin_nets(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    for page in project.pages:
        for net, members in page.nets.items():
            if _is_ground_net(net):
                continue
            if len(members) == 1:
                issues.append(f"{net} 只有 1 个引脚: {members[0]}")

    if issues:
        return RuleResult(
            rule_id="P03",
            title="单引脚网络",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个只连接了 1 个引脚的网络",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P03",
        title="单引脚网络",
        status=RuleStatus.PASS,
        message="所有非地网络都连接了至少 2 个引脚",
    )


def rule_p04_reference_match(project: Eprj3Project) -> RuleResult:
    if len(project.pages) != 1 or len(project.pcbs) != 1:
        return RuleResult(
            rule_id="P04",
            title="原理图/PCB 器件一致性",
            status=RuleStatus.UNKNOWN,
            message="当前只支持单页原理图 + 单 PCB 的逐板核对",
        )

    schematic_refs = {component.ref for component in project.pages[0].components}
    pcb_refs = {component.ref for component in project.pcbs[0].components}
    missing_on_pcb = sorted(schematic_refs - pcb_refs)
    missing_on_schematic = sorted(pcb_refs - schematic_refs)

    if missing_on_pcb or missing_on_schematic:
        evidence = [f"PCB 缺少: {', '.join(missing_on_pcb)}"] if missing_on_pcb else []
        if missing_on_schematic:
            evidence.append(f"原理图缺少: {', '.join(missing_on_schematic)}")
        return RuleResult(
            rule_id="P04",
            title="原理图/PCB 器件一致性",
            status=RuleStatus.FAIL,
            message="原理图与 PCB 的位号集合不一致",
            evidence=tuple(evidence),
        )
    return RuleResult(
        rule_id="P04",
        title="原理图/PCB 器件一致性",
        status=RuleStatus.PASS,
        message=f"原理图与 PCB 的 {len(schematic_refs)} 个位号完全一致",
    )


def rule_p05_net_match(project: Eprj3Project) -> RuleResult:
    if len(project.pages) != 1 or len(project.pcbs) != 1:
        return RuleResult(
            rule_id="P05",
            title="原理图/PCB 网络一致性",
            status=RuleStatus.UNKNOWN,
            message="当前只支持单页原理图 + 单 PCB 的逐板核对",
        )

    schematic_nets = set(project.pages[0].nets)
    pcb = project.pcbs[0]
    pcb_nets = {
        net for pads in pcb.pad_nets.values() for net in pads.values()
    } | set(pcb.tracks_by_net)
    missing_on_pcb = sorted(schematic_nets - pcb_nets)

    if missing_on_pcb:
        return RuleResult(
            rule_id="P05",
            title="原理图/PCB 网络一致性",
            status=RuleStatus.FAIL,
            message=f"有 {len(missing_on_pcb)} 个原理图网络没有出现在 PCB 上",
            evidence=tuple(missing_on_pcb),
        )
    return RuleResult(
        rule_id="P05",
        title="原理图/PCB 网络一致性",
        status=RuleStatus.PASS,
        message=f"{len(schematic_nets)} 个原理图网络均已同步到 PCB",
    )


def rule_p06_board_outline(project: Eprj3Project) -> RuleResult:
    if not project.pcbs:
        return RuleResult(
            rule_id="P06",
            title="板框存在性",
            status=RuleStatus.UNKNOWN,
            message="工程内没有 PCB，无法检查板框",
        )
    missing = [pcb.name for pcb in project.pcbs if not pcb.outline_mm]
    if missing:
        return RuleResult(
            rule_id="P06",
            title="板框存在性",
            status=RuleStatus.FAIL,
            message=f"{len(missing)} 个 PCB 没有板框",
            evidence=tuple(missing),
        )
    return RuleResult(
        rule_id="P06",
        title="板框存在性",
        status=RuleStatus.PASS,
        message="所有 PCB 均已定义板框",
    )


def rule_p07_power_ground_short(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    for page in project.pages:
        for component in page.components:
            for pin in component.pins:
                if not _is_power_pin(pin.name) or not pin.net:
                    continue
                if _is_ground_net(pin.net):
                    issues.append(
                        f"{component.ref}.{pin.number} {pin.name} 被直接连到 {pin.net}"
                    )

    if issues:
        return RuleResult(
            rule_id="P07",
            title="电源对地短路",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个电源脚直接连到地网络",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P07",
        title="电源对地短路",
        status=RuleStatus.PASS,
        message="没有发现电源脚直接连到地网络",
    )


def rule_p08_pad_count(project: Eprj3Project) -> RuleResult:
    if len(project.pages) != 1 or len(project.pcbs) != 1:
        return RuleResult(
            rule_id="P08",
            title="封装焊盘数一致性",
            status=RuleStatus.UNKNOWN,
            message="当前只支持单页原理图 + 单 PCB 的逐板核对",
        )

    schematic_pins = {
        component.ref: len(component.pins)
        for component in project.pages[0].components
    }
    pcb_pads = {
        component.ref: component.pad_count
        for component in project.pcbs[0].components
    }
    issues = [
        f"{ref}: 原理图 {schematic_pins[ref]} 个引脚，PCB {pcb_pads[ref]} 个焊盘"
        for ref in sorted(set(schematic_pins) & set(pcb_pads))
        if schematic_pins[ref] and pcb_pads[ref] and schematic_pins[ref] != pcb_pads[ref]
    ]
    if issues:
        return RuleResult(
            rule_id="P08",
            title="封装焊盘数一致性",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个器件的引脚数与焊盘数不一致",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P08",
        title="封装焊盘数一致性",
        status=RuleStatus.PASS,
        message=f"{len(schematic_pins)} 个器件的原理图引脚数与 PCB 焊盘数一致",
    )


def rule_p09_power_pin_floating(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for page in project.pages:
        for component in page.components:
            if not _is_ic(component.ref):
                continue
            for pin in component.pins:
                if not _is_power_pin(pin.name):
                    continue
                checked += 1
                if not pin.net:
                    issues.append(
                        f"{component.ref}.{pin.number} {pin.name} 没有连接任何网络"
                    )

    if not checked:
        return RuleResult(
            rule_id="P09",
            title="IC 电源脚悬空",
            status=RuleStatus.UNKNOWN,
            message="没有识别到 IC 电源脚，无法检查",
        )
    if issues:
        return RuleResult(
            rule_id="P09",
            title="IC 电源脚悬空",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个 IC 电源脚悬空",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P09",
        title="IC 电源脚悬空",
        status=RuleStatus.PASS,
        message=f"检查 {checked} 个 IC 电源脚，均已连接网络",
    )


def rule_p10_routing_completeness(project: Eprj3Project) -> RuleResult:
    if len(project.pages) != 1 or len(project.pcbs) != 1:
        return RuleResult(
            rule_id="P10",
            title="布线完整性",
            status=RuleStatus.UNKNOWN,
            message="当前只支持单页原理图 + 单 PCB 的逐板核对",
        )

    page = project.pages[0]
    pcb = project.pcbs[0]
    if not page.nets:
        return RuleResult(
            rule_id="P10",
            title="布线完整性",
            status=RuleStatus.UNKNOWN,
            message="原理图没有解析到网络，无法检查布线",
        )

    missing = [
        net
        for net in page.nets
        if not _is_ground_net(net) and pcb.tracks_by_net.get(net, 0) == 0
    ]
    if missing:
        return RuleResult(
            rule_id="P10",
            title="布线完整性",
            status=RuleStatus.FAIL,
            message=f"有 {len(missing)} 个非地网络没有走线",
            evidence=tuple(sorted(missing)),
        )
    return RuleResult(
        rule_id="P10",
        title="布线完整性",
        status=RuleStatus.PASS,
        message="所有非地网络都有走线",
    )


PROJECT_RULES = [
    rule_p01_bom_completeness,
    rule_p02_decoupling,
    rule_p03_single_pin_nets,
    rule_p04_reference_match,
    rule_p05_net_match,
    rule_p06_board_outline,
    rule_p07_power_ground_short,
    rule_p08_pad_count,
    rule_p09_power_pin_floating,
    rule_p10_routing_completeness,
]


def run_project_rules(project: Eprj3Project) -> list[RuleResult]:
    return [rule(project) for rule in PROJECT_RULES]
