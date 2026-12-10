"""`.eprj3` 工程级规则（v0.1）。

与 spec 级规则的区别：这些规则直接读真实工程的器件、引脚网络和 PCB 数据，
不依赖用户填写的 YAML 声明。
"""

from __future__ import annotations

import re
from collections import Counter

from ..eprj3 import MIL_PER_MM, Eprj3Project
from .base import RuleResult, RuleStatus

GROUND_NETS = {"GND", "AGND", "DGND", "VSS", "0V", "GROUND"}

POWER_PIN_PATTERN = re.compile(
    r"^(VCC|VDD|VBAT|BAT|VIN|VBUS|AVDD|DVDD|VDDA|VDDIO|IOVDD|VREF|V\+|3V3|5V)",
    re.IGNORECASE,
)

USB_NAME_PATTERN = re.compile(r"USB|TYPE-?C", re.IGNORECASE)
USB_DP_PATTERN = re.compile(r"^(DP|D\+|D_P|USB_DP)", re.IGNORECASE)
USB_DN_PATTERN = re.compile(r"^(DN|D-|D_N|USB_DN)", re.IGNORECASE)
CONNECTOR_NAME_PATTERN = re.compile(r"CONN|连接器|插座|TYPE-?C|USB", re.IGNORECASE)
GROUND_PIN_NAMES = {"GND", "VSS", "EH", "SHIELD", "SH"}
I2S_NET_PATTERN = re.compile(
    r"I2S|BCLK|LRCLK|MCLK|SCK|SDATA|SDIN|SDOUT|WS", re.IGNORECASE
)
I2S_CLOCK_PATTERN = re.compile(r"BCLK|LRCLK|MCLK|SCK|WS", re.IGNORECASE)
I2S_DATA_PATTERN = re.compile(r"SDIN|SDOUT|SDATA|DIN|DOUT|SD_?IN|SD_?OUT", re.IGNORECASE)
CRYSTAL_PATTERN = re.compile(r"XTAL|CRYSTAL|晶振|OSC", re.IGNORECASE)


def _is_ground_net(net: str) -> bool:
    return net.strip().upper() in GROUND_NETS


def _is_power_pin(pin_name: str) -> bool:
    return bool(POWER_PIN_PATTERN.match(pin_name.strip()))


def _is_ic(ref: str) -> bool:
    return ref.strip().upper().startswith("U")


def _is_capacitor(ref: str) -> bool:
    return ref.strip().upper().startswith("C")


def _board_groups(project: Eprj3Project) -> dict[str, tuple[list, list]]:
    """按板子归属分组：board 名 -> ([原理图页], [PCB])。"""
    groups: dict[str, tuple[list, list]] = {}
    for page in project.pages:
        key = page.board or ""
        groups.setdefault(key, ([], []))[0].append(page)
    for pcb in project.pcbs:
        key = pcb.board or ""
        groups.setdefault(key, ([], []))[1].append(pcb)
    return groups


def rule_p01_bom_completeness(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    total = 0

    for page in project.pages:
        page_refs: set[str] = set()
        for component in page.components:
            total += 1
            if component.ref in page_refs:
                issues.append(f"{page.name}: 位号重复 {component.ref}")
            page_refs.add(component.ref)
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

    for board, (pages, _pcbs) in sorted(_board_groups(project).items()):
        label = board or "未命名板"
        components = [
            component for page in pages for component in page.components
        ]
        capacitors = [
            component
            for component in components
            if _is_capacitor(component.ref) and len(component.pins) >= 2
        ]
        for component in components:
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
                        f"{label}: {component.ref}.{pin.number} {pin.name}"
                        f"（{pin.net}）没有去耦电容到 GND"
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
    groups = _board_groups(project)
    if not groups:
        return RuleResult(
            rule_id="P04",
            title="原理图/PCB 器件一致性",
            status=RuleStatus.UNKNOWN,
            message="工程内没有原理图或 PCB",
        )

    issues: list[str] = []
    unknown: list[str] = []
    compared = 0
    for board, (pages, pcbs) in sorted(groups.items()):
        label = board or "未命名板"
        if not pages or not pcbs:
            unknown.append(f"{label} 缺少原理图或 PCB")
            continue
        compared += 1
        schematic_refs = {
            component.ref for page in pages for component in page.components
        }
        pcb_refs = {
            component.ref for pcb in pcbs for component in pcb.components
        }
        missing_on_pcb = sorted(schematic_refs - pcb_refs)
        missing_on_schematic = sorted(pcb_refs - schematic_refs)
        if missing_on_pcb:
            issues.append(f"{label} PCB 缺少: {', '.join(missing_on_pcb)}")
        if missing_on_schematic:
            issues.append(f"{label} 原理图缺少: {', '.join(missing_on_schematic)}")

    if issues:
        return RuleResult(
            rule_id="P04",
            title="原理图/PCB 器件一致性",
            status=RuleStatus.FAIL,
            message="原理图与 PCB 的位号集合不一致",
            evidence=tuple(issues + unknown),
        )
    if unknown:
        return RuleResult(
            rule_id="P04",
            title="原理图/PCB 器件一致性",
            status=RuleStatus.UNKNOWN,
            message="部分板子缺少原理图或 PCB，无法完全核对",
            evidence=tuple(unknown),
        )
    return RuleResult(
        rule_id="P04",
        title="原理图/PCB 器件一致性",
        status=RuleStatus.PASS,
        message=f"{compared} 块板的原理图与 PCB 位号完全一致",
    )


def rule_p05_net_match(project: Eprj3Project) -> RuleResult:
    groups = _board_groups(project)
    if not groups:
        return RuleResult(
            rule_id="P05",
            title="原理图/PCB 网络一致性",
            status=RuleStatus.UNKNOWN,
            message="工程内没有原理图或 PCB",
        )

    issues: list[str] = []
    unknown: list[str] = []
    compared = 0
    for board, (pages, pcbs) in sorted(groups.items()):
        label = board or "未命名板"
        if not pages or not pcbs:
            unknown.append(f"{label} 缺少原理图或 PCB")
            continue
        compared += 1
        schematic_nets: set[str] = set()
        for page in pages:
            schematic_nets.update(page.nets)
        pcb_nets: set[str] = set()
        for pcb in pcbs:
            pcb_nets.update(
                net for pads in pcb.pad_nets.values() for net in pads.values()
            )
            pcb_nets.update(pcb.tracks_by_net)
        missing_on_pcb = sorted(schematic_nets - pcb_nets)
        if missing_on_pcb:
            issues.append(f"{label}: {', '.join(missing_on_pcb)}")

    if issues:
        return RuleResult(
            rule_id="P05",
            title="原理图/PCB 网络一致性",
            status=RuleStatus.FAIL,
            message="有原理图网络没有出现在对应 PCB 上",
            evidence=tuple(issues + unknown),
        )
    if unknown:
        return RuleResult(
            rule_id="P05",
            title="原理图/PCB 网络一致性",
            status=RuleStatus.UNKNOWN,
            message="部分板子缺少原理图或 PCB，无法完全核对",
            evidence=tuple(unknown),
        )
    return RuleResult(
        rule_id="P05",
        title="原理图/PCB 网络一致性",
        status=RuleStatus.PASS,
        message=f"{compared} 块板的原理图网络均已同步到 PCB",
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
    groups = _board_groups(project)
    if not groups:
        return RuleResult(
            rule_id="P08",
            title="封装焊盘数一致性",
            status=RuleStatus.UNKNOWN,
            message="工程内没有原理图或 PCB",
        )

    issues: list[str] = []
    unknown: list[str] = []
    checked = 0
    for board, (pages, pcbs) in sorted(groups.items()):
        label = board or "未命名板"
        if not pages or not pcbs:
            unknown.append(f"{label} 缺少原理图或 PCB")
            continue
        schematic_pins: dict[str, int] = {}
        for page in pages:
            for component in page.components:
                schematic_pins[component.ref] = len(component.pins)
        pcb_pads: dict[str, int] = {}
        for pcb in pcbs:
            for component in pcb.components:
                pcb_pads[component.ref] = component.pad_count

        for ref in sorted(set(schematic_pins) & set(pcb_pads)):
            checked += 1
            if (
                schematic_pins[ref]
                and pcb_pads[ref]
                and schematic_pins[ref] != pcb_pads[ref]
            ):
                issues.append(
                    f"{label}: {ref} 原理图 {schematic_pins[ref]} 个引脚，"
                    f"PCB {pcb_pads[ref]} 个焊盘"
                )

    if issues:
        return RuleResult(
            rule_id="P08",
            title="封装焊盘数一致性",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个器件的引脚数与焊盘数不一致",
            evidence=tuple(issues + unknown),
        )
    if unknown:
        return RuleResult(
            rule_id="P08",
            title="封装焊盘数一致性",
            status=RuleStatus.UNKNOWN,
            message="部分板子缺少原理图或 PCB，无法完全核对",
            evidence=tuple(unknown),
        )
    return RuleResult(
        rule_id="P08",
        title="封装焊盘数一致性",
        status=RuleStatus.PASS,
        message=f"{checked} 个器件的原理图引脚数与 PCB 焊盘数一致",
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
    groups = _board_groups(project)
    if not groups:
        return RuleResult(
            rule_id="P10",
            title="布线完整性",
            status=RuleStatus.UNKNOWN,
            message="工程内没有原理图或 PCB",
        )

    issues: list[str] = []
    unknown: list[str] = []
    compared = 0
    for board, (pages, pcbs) in sorted(groups.items()):
        label = board or "未命名板"
        if not pages or not pcbs:
            unknown.append(f"{label} 缺少原理图或 PCB")
            continue
        compared += 1
        schematic_nets: set[str] = set()
        for page in pages:
            schematic_nets.update(page.nets)
        tracks: Counter[str] = Counter()
        for pcb in pcbs:
            tracks.update(pcb.tracks_by_net)
        missing = [
            net
            for net in schematic_nets
            if not _is_ground_net(net) and tracks.get(net, 0) == 0
        ]
        if missing:
            issues.append(f"{label}: {', '.join(sorted(missing))}")

    if issues:
        return RuleResult(
            rule_id="P10",
            title="布线完整性",
            status=RuleStatus.FAIL,
            message="有非地网络没有走线",
            evidence=tuple(issues + unknown),
        )
    if unknown:
        return RuleResult(
            rule_id="P10",
            title="布线完整性",
            status=RuleStatus.UNKNOWN,
            message="部分板子缺少原理图或 PCB，无法完全核对",
            evidence=tuple(unknown),
        )
    return RuleResult(
        rule_id="P10",
        title="布线完整性",
        status=RuleStatus.PASS,
        message=f"{compared} 块板的所有非地网络都有走线",
    )


def rule_p11_usb_differential(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for page in project.pages:
        for component in page.components:
            if not (USB_NAME_PATTERN.search(component.name) or USB_NAME_PATTERN.search(component.ref)):
                continue
            dp_pins = [pin for pin in component.pins if USB_DP_PATTERN.match(pin.name)]
            dn_pins = [pin for pin in component.pins if USB_DN_PATTERN.match(pin.name)]
            if not dp_pins or not dn_pins:
                continue
            checked += 1
            dp_nets = {pin.net for pin in dp_pins if pin.net}
            dn_nets = {pin.net for pin in dn_pins if pin.net}
            if not dp_nets and not dn_nets:
                continue  # 只充电、不走 USB 数据，允许悬空
            if not dp_nets or not dn_nets:
                issues.append(f"{component.ref}: D+ / D- 只有一侧连接")
            elif dp_nets & dn_nets:
                issues.append(f"{component.ref}: D+ 与 D- 短接在同一网络")

    if not checked:
        return RuleResult(
            rule_id="P11",
            title="USB 差分对完整性",
            status=RuleStatus.UNKNOWN,
            message="没有识别到 USB 连接器的 D+/D- 引脚",
        )
    if issues:
        return RuleResult(
            rule_id="P11",
            title="USB 差分对完整性",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 处 USB 差分连接问题",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P11",
        title="USB 差分对完整性",
        status=RuleStatus.PASS,
        message=f"检查 {checked} 个 USB 连接器，D+/D- 连接关系合理",
    )


def rule_p12_connector_ground(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for page in project.pages:
        for component in page.components:
            is_connector = component.ref.strip().upper().startswith("J") or bool(
                CONNECTOR_NAME_PATTERN.search(component.name)
            )
            if not is_connector:
                continue
            for pin in component.pins:
                if pin.name.strip().upper() not in GROUND_PIN_NAMES:
                    continue
                checked += 1
                if not pin.net or not _is_ground_net(pin.net):
                    issues.append(
                        f"{component.ref}.{pin.number} {pin.name} 未接到地网络"
                    )

    if not checked:
        return RuleResult(
            rule_id="P12",
            title="连接器地引脚",
            status=RuleStatus.UNKNOWN,
            message="没有识别到连接器的地引脚",
        )
    if issues:
        return RuleResult(
            rule_id="P12",
            title="连接器地引脚",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个连接器地引脚未接地",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P12",
        title="连接器地引脚",
        status=RuleStatus.PASS,
        message=f"检查 {checked} 个连接器地引脚，均已接到地网络",
    )


def rule_p13_i2s_bus(project: Eprj3Project) -> RuleResult:
    groups = _board_groups(project)
    if not groups:
        return RuleResult(
            rule_id="P13",
            title="I2S 总线完整性",
            status=RuleStatus.UNKNOWN,
            message="工程内没有原理图或 PCB",
        )

    issues: list[str] = []
    checked = 0
    for board, (pages, _pcbs) in sorted(groups.items()):
        label = board or "未命名板"
        nets: set[str] = set()
        for page in pages:
            nets.update(page.nets)
        i2s_nets = sorted(net for net in nets if I2S_NET_PATTERN.search(net))
        if len(i2s_nets) < 2:
            continue
        checked += 1
        clocks = [net for net in i2s_nets if I2S_CLOCK_PATTERN.search(net)]
        data = [net for net in i2s_nets if I2S_DATA_PATTERN.search(net)]
        if not clocks:
            issues.append(f"{label}: I2S 缺少时钟网络（BCLK/LRCLK/MCLK）")
        if not data:
            issues.append(f"{label}: I2S 缺少数据网络（SDIN/SDOUT/SDATA）")

    if issues:
        return RuleResult(
            rule_id="P13",
            title="I2S 总线完整性",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 处 I2S 总线不完整",
            evidence=tuple(issues),
        )
    if not checked:
        return RuleResult(
            rule_id="P13",
            title="I2S 总线完整性",
            status=RuleStatus.PASS,
            message="未发现拆分后的 I2S 总线，跳过检查",
        )
    return RuleResult(
        rule_id="P13",
        title="I2S 总线完整性",
        status=RuleStatus.PASS,
        message=f"{checked} 块板的 I2S 总线同时具备时钟与数据网络",
    )


def rule_p14_via_dfm(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for pcb in project.pcbs:
        for via in pcb.vias:
            checked += 1
            hole_mm = via.hole_mil / MIL_PER_MM
            diameter_mm = via.diameter_mil / MIL_PER_MM
            ring_mm = (via.diameter_mil - via.hole_mil) / 2 / MIL_PER_MM
            if hole_mm < 0.3:
                issues.append(f"{pcb.name}: 过孔钻孔 {hole_mm:.3f} mm < 0.3 mm")
            if diameter_mm < 0.6:
                issues.append(f"{pcb.name}: 过孔外径 {diameter_mm:.3f} mm < 0.6 mm")
            if ring_mm < 0.13:
                issues.append(f"{pcb.name}: 过孔环宽 {ring_mm:.3f} mm < 0.13 mm")

    if not checked:
        return RuleResult(
            rule_id="P14",
            title="过孔 DFM",
            status=RuleStatus.PASS,
            message="工程内没有过孔，跳过检查",
        )
    if issues:
        return RuleResult(
            rule_id="P14",
            title="过孔 DFM",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 处过孔尺寸不符合工艺",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P14",
        title="过孔 DFM",
        status=RuleStatus.PASS,
        message=f"{checked} 个过孔的钻孔、外径、环宽均符合 0.3/0.6/0.13 mm 下限",
    )


def rule_p15_crystal_load_caps(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for page in project.pages:
        capacitors = [
            component
            for component in page.components
            if _is_capacitor(component.ref) and len(component.pins) >= 2
        ]
        for component in page.components:
            if not (
                CRYSTAL_PATTERN.search(component.name)
                or CRYSTAL_PATTERN.search(component.ref)
            ):
                continue
            checked += 1
            nets = {
                pin.net
                for pin in component.pins
                if pin.net and not _is_ground_net(pin.net)
            }
            if len(nets) < 2:
                issues.append(f"{component.ref}: 晶振有效网络少于 2 个")
            for net in sorted(nets):
                has_cap = False
                for capacitor in capacitors:
                    cap_nets = {pin.net for pin in capacitor.pins if pin.net}
                    if net in cap_nets and any(
                        _is_ground_net(cap_net) for cap_net in cap_nets
                    ):
                        has_cap = True
                        break
                if not has_cap:
                    issues.append(f"{component.ref}: {net} 缺少负载电容到 GND")

    if not checked:
        return RuleResult(
            rule_id="P15",
            title="晶振负载电容",
            status=RuleStatus.PASS,
            message="工程内没有识别到晶振，跳过检查",
        )
    if issues:
        return RuleResult(
            rule_id="P15",
            title="晶振负载电容",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 处晶振负载电容问题",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P15",
        title="晶振负载电容",
        status=RuleStatus.PASS,
        message=f"{checked} 个晶振的两端均有负载电容到 GND",
    )


def rule_p16_ground_net(project: Eprj3Project) -> RuleResult:
    groups = _board_groups(project)
    if not groups:
        return RuleResult(
            rule_id="P16",
            title="地网络存在性",
            status=RuleStatus.UNKNOWN,
            message="工程内没有原理图或 PCB",
        )

    issues: list[str] = []
    compared = 0
    for board, (pages, _pcbs) in sorted(groups.items()):
        if not pages:
            continue
        compared += 1
        nets: set[str] = set()
        for page in pages:
            nets.update(page.nets)
        if not any(_is_ground_net(net) for net in nets):
            issues.append(f"{board or '未命名板'}: 没有地网络")

    if not compared:
        return RuleResult(
            rule_id="P16",
            title="地网络存在性",
            status=RuleStatus.UNKNOWN,
            message="工程内没有原理图，无法检查地网络",
        )
    if issues:
        return RuleResult(
            rule_id="P16",
            title="地网络存在性",
            status=RuleStatus.FAIL,
            message=f"{len(issues)} 块板没有地网络",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P16",
        title="地网络存在性",
        status=RuleStatus.PASS,
        message=f"{compared} 块板均已定义地网络",
    )


def rule_p17_project_integrity(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    if not project.boards:
        issues.append("工程索引没有板子")
    if not project.pages:
        issues.append("工程没有可用原理图页")
    if not project.pcbs:
        issues.append("工程没有可用 PCB")
    issues.extend(project.warnings)

    if issues:
        return RuleResult(
            rule_id="P17",
            title="工程结构完整性",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 处工程结构问题",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P17",
        title="工程结构完整性",
        status=RuleStatus.PASS,
        message=(
            f"索引、{len(project.pages)} 个原理图页、"
            f"{len(project.pcbs)} 个 PCB 均可用"
        ),
    )


def rule_p18_track_width(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for pcb in project.pcbs:
        for track in pcb.tracks:
            checked += 1
            width_mm = track.width_mil / MIL_PER_MM
            if width_mm < 0.15:
                issues.append(
                    f"{pcb.name}: {track.net or '-'} 线宽 {width_mm:.3f} mm < 0.15 mm"
                )
            elif track.net and POWER_PIN_PATTERN.match(track.net) and width_mm < 0.25:
                issues.append(
                    f"{pcb.name}: 电源网络 {track.net} 线宽 {width_mm:.3f} mm < 0.25 mm"
                )

    if not checked:
        return RuleResult(
            rule_id="P18",
            title="走线宽度 DFM",
            status=RuleStatus.PASS,
            message="工程内没有走线，跳过检查",
        )
    if issues:
        return RuleResult(
            rule_id="P18",
            title="走线宽度 DFM",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 段走线宽度不足",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P18",
        title="走线宽度 DFM",
        status=RuleStatus.PASS,
        message=f"{checked} 段走线均满足 0.15 mm（电源 0.25 mm）下限",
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
    rule_p11_usb_differential,
    rule_p12_connector_ground,
    rule_p13_i2s_bus,
    rule_p14_via_dfm,
    rule_p15_crystal_load_caps,
    rule_p16_ground_net,
    rule_p17_project_integrity,
    rule_p18_track_width,
]


def run_project_rules(project: Eprj3Project) -> list[RuleResult]:
    return [rule(project) for rule in PROJECT_RULES]
