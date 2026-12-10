"""`.eprj3` 工程级规则（v0.1）。

与 spec 级规则的区别：这些规则直接读真实工程的器件、引脚网络和 PCB 数据，
不依赖用户填写的 YAML 声明。
"""

from __future__ import annotations

import math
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


def _rotate_point(x: float, y: float, angle: float) -> tuple[float, float]:
    radians = math.radians(angle)
    cos_v = math.cos(radians)
    sin_v = math.sin(radians)
    return x * cos_v - y * sin_v, x * sin_v + y * cos_v


def _pad_polygon(pad, component_rotation: float, shrink_mil: float = 2.0):
    half_w = max(0.0, pad.width_mil / 2 - shrink_mil)
    half_h = max(0.0, pad.height_mil / 2 - shrink_mil)
    points = [(-half_w, -half_h), (half_w, -half_h), (half_w, half_h), (-half_w, half_h)]
    polygon = []
    for x, y in points:
        rotated_x, rotated_y = _rotate_point(x, y, component_rotation)
        polygon.append((pad.x + rotated_x, pad.y + rotated_y))
    return polygon


def _point_to_pad_distance(point, pad, component_rotation: float) -> float:
    """点到旋转矩形焊盘的距离（点在焊盘内时为 0）。"""
    local_x, local_y = _rotate_point(
        point[0] - pad.x, point[1] - pad.y, -component_rotation
    )
    dx = max(abs(local_x) - pad.width_mil / 2, 0.0)
    dy = max(abs(local_y) - pad.height_mil / 2, 0.0)
    return math.hypot(dx, dy)


def _orientation(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _segments_intersect(p1, p2, p3, p4) -> bool:
    d1 = _orientation(p3, p4, p1)
    d2 = _orientation(p3, p4, p2)
    d3 = _orientation(p1, p2, p3)
    d4 = _orientation(p1, p2, p4)
    return (
        (d1 > 0 and d2 < 0 or d1 < 0 and d2 > 0)
        and (d3 > 0 and d4 < 0 or d3 < 0 and d4 > 0)
    )


def _point_in_polygon(point, polygon) -> bool:
    x, y = point
    inside = False
    count = len(polygon)
    for index in range(count):
        x1, y1 = polygon[index]
        x2, y2 = polygon[(index + 1) % count]
        if (y1 > y) != (y2 > y):
            cross_x = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < cross_x:
                inside = not inside
    return inside


def _segment_hits_polygon(segment, polygon) -> bool:
    p1 = (segment[0], segment[1])
    p2 = (segment[2], segment[3])
    if _point_in_polygon(p1, polygon) or _point_in_polygon(p2, polygon):
        return True
    count = len(polygon)
    for index in range(count):
        if _segments_intersect(
            p1, p2, polygon[index], polygon[(index + 1) % count]
        ):
            return True
    return False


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
            # 有源晶振自带电源脚，不需要外部负载电容
            if any(
                pin.net
                and not _is_ground_net(pin.net)
                and _is_power_pin(pin.name)
                for pin in component.pins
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


def rule_p19_pad_size(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for pcb in project.pcbs:
        for component in pcb.components:
            for pad in component.pads:
                checked += 1
                width_mm = pad.width_mil / MIL_PER_MM
                height_mm = pad.height_mil / MIL_PER_MM
                if width_mm <= 0 or height_mm <= 0:
                    issues.append(f"{component.ref}.{pad.number}: 焊盘尺寸缺失")
                elif width_mm < 0.2 or height_mm < 0.2:
                    issues.append(
                        f"{component.ref}.{pad.number}: 焊盘 "
                        f"{width_mm:.3f} × {height_mm:.3f} mm 小于 0.2 mm"
                    )

    if not checked:
        return RuleResult(
            rule_id="P19",
            title="焊盘尺寸 DFM",
            status=RuleStatus.UNKNOWN,
            message="没有解析到放置后的焊盘几何",
        )
    if issues:
        return RuleResult(
            rule_id="P19",
            title="焊盘尺寸 DFM",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个焊盘尺寸不足",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P19",
        title="焊盘尺寸 DFM",
        status=RuleStatus.PASS,
        message=f"{checked} 个焊盘的宽高均不小于 0.2 mm",
    )


def rule_p20_board_edge_clearance(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    checked_pcbs = 0
    for pcb in project.pcbs:
        if not pcb.outline_bbox_mil:
            continue
        checked_pcbs += 1
        min_x, min_y, max_x, max_y = pcb.outline_bbox_mil
        for component in pcb.components:
            if component.ref.upper().startswith("J"):
                continue  # 连接器允许贴边
            for pad in component.pads:
                checked += 1
                angle = math.radians(component.rotation)
                half_w = pad.width_mil / 2
                half_h = pad.height_mil / 2
                extent_x = abs(half_w * math.cos(angle)) + abs(
                    half_h * math.sin(angle)
                )
                extent_y = abs(half_w * math.sin(angle)) + abs(
                    half_h * math.cos(angle)
                )
                clearance_mil = min(
                    pad.x - extent_x - min_x,
                    max_x - pad.x - extent_x,
                    pad.y - extent_y - min_y,
                    max_y - pad.y - extent_y,
                )
                clearance_mm = clearance_mil / MIL_PER_MM
                if clearance_mm < 0.2:
                    issues.append(
                        f"{pcb.name}: {component.ref}.{pad.number} 距板边 "
                        f"{clearance_mm:.3f} mm < 0.2 mm"
                    )

    if not checked_pcbs:
        return RuleResult(
            rule_id="P20",
            title="器件距板边",
            status=RuleStatus.UNKNOWN,
            message="PCB 没有板框，无法检查距板边",
        )
    if not checked:
        return RuleResult(
            rule_id="P20",
            title="器件距板边",
            status=RuleStatus.UNKNOWN,
            message="没有解析到非连接器焊盘",
        )
    if issues:
        return RuleResult(
            rule_id="P20",
            title="器件距板边",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个焊盘距板边不足 0.2 mm",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P20",
        title="器件距板边",
        status=RuleStatus.PASS,
        message=f"{checked} 个非连接器焊盘距板边不小于 0.2 mm",
    )


def rule_p21_silk_over_pad(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for pcb in project.pcbs:
        for component in pcb.components:
            for segment in component.silk_segments:
                checked += 1
                for other in pcb.components:
                    hit = False
                    for pad in other.pads:
                        polygon = _pad_polygon(pad, other.rotation)
                        if _segment_hits_polygon(segment, polygon):
                            issues.append(
                                f"{pcb.name}: {component.ref} 丝印压到 "
                                f"{other.ref}.{pad.number}"
                            )
                            hit = True
                            break
                    if hit:
                        break

    if not checked:
        return RuleResult(
            rule_id="P21",
            title="丝印压焊盘",
            status=RuleStatus.UNKNOWN,
            message="没有解析到封装丝印几何",
        )
    if issues:
        return RuleResult(
            rule_id="P21",
            title="丝印压焊盘",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 处丝印与焊盘重叠",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P21",
        title="丝印压焊盘",
        status=RuleStatus.PASS,
        message=f"检查 {checked} 段丝印，未发现压焊盘",
    )


def _diff_pair_key(net: str) -> str | None:
    upper = net.upper()
    if "DNP" in upper:
        return None
    for token in ("DP", "D+", "DN", "D-"):
        if token in upper:
            return upper.replace(token, "D?")
    return None


def rule_p22_differential_length(project: Eprj3Project) -> RuleResult:
    lengths: dict[str, float] = {}
    for pcb in project.pcbs:
        for track in pcb.tracks:
            if not track.net:
                continue
            length = math.hypot(
                track.end_x - track.start_x, track.end_y - track.start_y
            )
            lengths[track.net] = lengths.get(track.net, 0.0) + length

    pairs: dict[str, list[str]] = {}
    for net in lengths:
        key = _diff_pair_key(net)
        if key:
            pairs.setdefault(key, []).append(net)

    issues: list[str] = []
    checked = 0
    for nets in pairs.values():
        if len(nets) < 2:
            continue
        checked += 1
        values = [lengths[net] / MIL_PER_MM for net in nets]
        delta = max(values) - min(values)
        if delta > 5.0:
            issues.append(
                f"{', '.join(sorted(nets))}: 长度差 {delta:.2f} mm > 5 mm"
            )

    if not checked:
        return RuleResult(
            rule_id="P22",
            title="差分对等长",
            status=RuleStatus.PASS,
            message="未发现已布线的差分对，跳过检查",
        )
    if issues:
        return RuleResult(
            rule_id="P22",
            title="差分对等长",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 组差分对长度差超限",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P22",
        title="差分对等长",
        status=RuleStatus.PASS,
        message=f"{checked} 组差分对长度差不超过 5 mm",
    )


def rule_p23_via_pad_clearance(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for pcb in project.pcbs:
        for via in pcb.vias:
            for component in pcb.components:
                for pad in component.pads:
                    # 同网络的过孔与焊盘通常由走线直接相连，不做间距约束
                    if via.net and pad.net and via.net.upper() == pad.net.upper():
                        continue
                    checked += 1
                    distance = _point_to_pad_distance(
                        (via.x, via.y), pad, component.rotation
                    )
                    clearance = (
                        distance - via.diameter_mil / 2
                    ) / MIL_PER_MM
                    if clearance < 0.1:
                        issues.append(
                            f"{pcb.name}: 过孔与 {component.ref}.{pad.number} "
                            f"间距 {clearance:.3f} mm < 0.1 mm"
                        )

    if not checked:
        return RuleResult(
            rule_id="P23",
            title="过孔到焊盘间距",
            status=RuleStatus.UNKNOWN,
            message="没有过孔或焊盘几何",
        )
    if issues:
        return RuleResult(
            rule_id="P23",
            title="过孔到焊盘间距",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 处过孔与焊盘间距不足",
            evidence=tuple(issues[:20]),
        )
    return RuleResult(
        rule_id="P23",
        title="过孔到焊盘间距",
        status=RuleStatus.PASS,
        message=f"{checked} 组不同网络过孔/焊盘间距均不小于 0.1 mm",
    )


ANALOG_GROUND_PREFIX = "AGND"
DIGITAL_GROUND_NETS = {"GND", "DGND", "VSS", "0V"}


def rule_p24_ground_separation(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for page in project.pages:
        analog = {
            net for net in page.nets if net.upper().startswith(ANALOG_GROUND_PREFIX)
        }
        digital = {
            net
            for net in page.nets
            if net.upper() in DIGITAL_GROUND_NETS
            or net.upper().startswith("DGND")
        }
        if not analog or not digital:
            continue
        checked += 1
        for component in page.components:
            nets = {pin.net for pin in component.pins if pin.net}
            if nets & analog and nets & digital:
                name = component.name.upper()
                if _is_capacitor(component.ref) or any(
                    token in name
                    for token in ("NETTIE", "NET TIE", "0R", "BEAD", "磁珠")
                ):
                    continue  # 电容/网络连接件/磁珠允许跨接地
                issues.append(f"{component.ref} 同时连接模拟地与数字地")

    if not checked:
        return RuleResult(
            rule_id="P24",
            title="模拟/数字地隔离",
            status=RuleStatus.PASS,
            message="工程未区分模拟地/数字地，跳过检查",
        )
    if issues:
        return RuleResult(
            rule_id="P24",
            title="模拟/数字地隔离",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个器件跨接模拟地与数字地",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="P24",
        title="模拟/数字地隔离",
        status=RuleStatus.PASS,
        message=f"{checked} 块板的模拟地与数字地未通过普通器件直接短接",
    )


AUDIO_PART_PATTERN = re.compile(
    r"ADC|DAC|CODEC|音频|AUDIO|SOUND|OPA\d|OPAMP|运放|NE5532|LM358|TL07\d|TL08\d|"
    r"PCM\d|ES9\d|ES8\d|WM8\d|WM9\d|AK4\d|AK5\d|CS4\d|CS5\d|MAX98\d|TLV320|"
    r"MS4344|MCP6\d|NJM\d|ADA4\d",
    re.IGNORECASE,
)
ANALOG_REGION_PART_PATTERN = re.compile(
    r"ADC|DAC|CODEC|音频|AUDIO|SOUND|OPA|OPAMP|运放|AMP|MIC|PHONE|JACK|"
    r"PCM\d|ES9|WM8|AK4|CS4|MAX98|TLV320|MS4344|NE5532|LM358|TL07|TL08",
    re.IGNORECASE,
)
ANALOG_SUPPLY_PATTERN = re.compile(
    r"^(AVDD|AVCC|VDDA|VDD_A|VCC_A|AV\+)", re.IGNORECASE
)
DIGITAL_SUPPLY_PATTERN = re.compile(
    r"^(DVDD|DVCC|VDDIO|IOVDD|VDD_D|VCC_D|DV\+)", re.IGNORECASE
)
REFERENCE_PIN_PATTERN = re.compile(
    r"^(VREF|VMID|VCOM|VBIAS|REFIO|REFIN|REFOUT)", re.IGNORECASE
)
GROUND_PIN_PATTERN = re.compile(
    r"^(A?GND|D?GND|VSS|AVSS|DVSS|GROUND|0V)", re.IGNORECASE
)
ANALOG_NET_PATTERN = re.compile(
    r"^(A(IN|OUT|GND|VDD|VCC|REF)|AGND|VREF|VMID|VCOM|VBIAS|"
    r"MIC|LINE|PHONE|JACK|AUX|SIG)",
    re.IGNORECASE,
)
DIGITAL_AGGRESSOR_PATTERN = re.compile(
    r"I2S|BCLK|LRCLK|MCLK|SCK|SDATA|SDIN|SDOUT|WS|USB|DP|DN|SPI|MOSI|MISO|"
    r"UART|TXD|RXD|CLK|SW|LX|PWM",
    re.IGNORECASE,
)
MCU_PART_PATTERN = re.compile(
    r"MCU|STM32|ESP32|ESP8266|CH340|CP210|FT232|FPGA|CPLD|单片机|主控|"
    r"TYPE-?C|USB",
    re.IGNORECASE,
)
DECOUPLING_DISTANCE_LIMIT_MM = 5.0
I2S_LENGTH_SKEW_LIMIT_MM = 20.0


def _is_audio_component(component) -> bool:
    return bool(
        AUDIO_PART_PATTERN.search(component.name or "")
        or AUDIO_PART_PATTERN.search(component.ref or "")
    )


def _is_analog_component(component) -> bool:
    if ANALOG_REGION_PART_PATTERN.search(component.name or ""):
        return True
    return any(
        pin.net
        and not _is_ground_net(pin.net)
        and ANALOG_NET_PATTERN.search(pin.net)
        for pin in component.pins
    )


def _is_digital_component(component) -> bool:
    if MCU_PART_PATTERN.search(component.name or ""):
        return True
    return any(
        pin.net
        and DIGITAL_AGGRESSOR_PATTERN.search(pin.net)
        for pin in component.pins
    )


def _has_ground_capacitor(net: str, capacitors) -> bool:
    for capacitor in capacitors:
        nets = {pin.net for pin in capacitor.pins if pin.net}
        if net in nets and any(_is_ground_net(item) for item in nets):
            return True
    return False


def _component_bbox(components, margin_mil: float):
    xs = [component.x for component in components]
    ys = [component.y for component in components]
    for component in components:
        for pad in component.pads:
            xs.append(pad.x)
            ys.append(pad.y)
    return (
        min(xs) - margin_mil,
        min(ys) - margin_mil,
        max(xs) + margin_mil,
        max(ys) + margin_mil,
    )


def _segment_intersects_bbox(segment, bbox) -> bool:
    x1, y1, x2, y2 = segment
    min_x, min_y, max_x, max_y = bbox
    if min_x <= x1 <= max_x and min_y <= y1 <= max_y:
        return True
    if min_x <= x2 <= max_x and min_y <= y2 <= max_y:
        return True
    edges = (
        ((min_x, min_y), (max_x, min_y)),
        ((max_x, min_y), (max_x, max_y)),
        ((max_x, max_y), (min_x, max_y)),
        ((min_x, max_y), (min_x, min_y)),
    )
    return any(
        _segments_intersect((x1, y1), (x2, y2), start, end)
        for start, end in edges
    )


def _point_in_bbox(point, bbox) -> bool:
    return bbox[0] <= point[0] <= bbox[2] and bbox[1] <= point[1] <= bbox[3]


def _component_in_bbox(component, bbox) -> bool:
    if _point_in_bbox((component.x, component.y), bbox):
        return True
    return any(_point_in_bbox((pad.x, pad.y), bbox) for pad in component.pads)


def _point_near_components(point, components, limit_mil: float) -> bool:
    for component in components:
        if math.hypot(point[0] - component.x, point[1] - component.y) <= limit_mil:
            return True
        for pad in component.pads:
            if math.hypot(point[0] - pad.x, point[1] - pad.y) <= limit_mil:
                return True
    return False


def rule_a01_decoupling_distance(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for board, (pages, pcbs) in sorted(_board_groups(project).items()):
        if not pages or not pcbs:
            continue
        label = board or "未命名板"
        components = [component for page in pages for component in page.components]
        capacitors = [
            component
            for component in components
            if _is_capacitor(component.ref) and len(component.pins) >= 2
        ]
        audio_components = [
            component for component in components if _is_audio_component(component)
        ]
        for pcb in pcbs:
            pcb_by_ref = {component.ref: component for component in pcb.components}
            for component in audio_components:
                pcb_component = pcb_by_ref.get(component.ref)
                if pcb_component is None:
                    continue
                for pin in component.pins:
                    if (
                        not pin.net
                        or _is_ground_net(pin.net)
                        or not _is_power_pin(pin.name)
                    ):
                        continue
                    cap_refs = {
                        capacitor.ref
                        for capacitor in capacitors
                        if _has_ground_capacitor(pin.net, [capacitor])
                    }
                    if not cap_refs:
                        continue  # 缺少去耦由 P02 负责
                    checked += 1
                    ic_pad = next(
                        (
                            pad
                            for pad in pcb_component.pads
                            if pad.number == pin.number and pad.net == pin.net
                        ),
                        None,
                    )
                    if ic_pad is None:
                        ic_pad = next(
                            (pad for pad in pcb_component.pads if pad.net == pin.net),
                            None,
                        )
                    if ic_pad is None:
                        continue
                    nearest: float | None = None
                    for cap_ref in cap_refs:
                        cap_component = pcb_by_ref.get(cap_ref)
                        if cap_component is None:
                            continue
                        for pad in cap_component.pads:
                            if pad.net != pin.net:
                                continue
                            distance = math.hypot(
                                pad.x - ic_pad.x, pad.y - ic_pad.y
                            ) / MIL_PER_MM
                            if nearest is None or distance < nearest:
                                nearest = distance
                    if (
                        nearest is not None
                        and nearest > DECOUPLING_DISTANCE_LIMIT_MM
                    ):
                        issues.append(
                            f"{label}: {component.ref}.{pin.number} {pin.name}"
                            f"（{pin.net}）最近去耦电容 {nearest:.2f} mm"
                            f" > {DECOUPLING_DISTANCE_LIMIT_MM:.0f} mm"
                        )

    if not checked:
        return RuleResult(
            rule_id="A01",
            title="音频电源就近去耦",
            status=RuleStatus.PASS,
            message="没有可检查的音频器件电源脚，跳过检查",
        )
    if issues:
        return RuleResult(
            rule_id="A01",
            title="音频电源就近去耦",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个音频电源脚的去耦电容过远",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="A01",
        title="音频电源就近去耦",
        status=RuleStatus.PASS,
        message=f"检查 {checked} 个音频电源脚，去耦电容均在 5 mm 内",
    )


def rule_a02_analog_digital_supply(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for page in project.pages:
        for component in page.components:
            if not _is_audio_component(component):
                continue
            analog_nets = {
                pin.net
                for pin in component.pins
                if pin.net
                and not _is_ground_net(pin.net)
                and ANALOG_SUPPLY_PATTERN.match(pin.name.strip())
            }
            digital_nets = {
                pin.net
                for pin in component.pins
                if pin.net
                and not _is_ground_net(pin.net)
                and DIGITAL_SUPPLY_PATTERN.match(pin.name.strip())
            }
            if not analog_nets or not digital_nets:
                continue
            checked += 1
            shared = analog_nets & digital_nets
            if shared:
                issues.append(
                    f"{component.ref}: 模拟电源与数字电源共用网络 "
                    f"{', '.join(sorted(shared))}"
                )

    if not checked:
        return RuleResult(
            rule_id="A02",
            title="AVDD/DVDD 电源分离",
            status=RuleStatus.PASS,
            message="没有同时标注 AVDD 与 DVDD 的音频器件，跳过检查",
        )
    if issues:
        return RuleResult(
            rule_id="A02",
            title="AVDD/DVDD 电源分离",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个音频器件的模拟/数字电源未分离",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="A02",
        title="AVDD/DVDD 电源分离",
        status=RuleStatus.PASS,
        message=f"{checked} 个音频器件的模拟电源与数字电源使用不同网络",
    )


def rule_a03_reference_decoupling(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for page in project.pages:
        capacitors = [
            component
            for component in page.components
            if _is_capacitor(component.ref) and len(component.pins) >= 2
        ]
        for component in page.components:
            if not _is_audio_component(component):
                continue
            for pin in component.pins:
                if not REFERENCE_PIN_PATTERN.match(pin.name.strip()):
                    continue
                checked += 1
                if not pin.net:
                    issues.append(
                        f"{component.ref}.{pin.number} {pin.name} 悬空"
                    )
                    continue
                if not _has_ground_capacitor(pin.net, capacitors):
                    issues.append(
                        f"{component.ref}.{pin.number} {pin.name}"
                        f"（{pin.net}）没有去耦电容到地"
                    )

    if not checked:
        return RuleResult(
            rule_id="A03",
            title="基准/偏置脚去耦",
            status=RuleStatus.PASS,
            message="音频器件没有 VREF/VMID/VCOM 等基准脚，跳过检查",
        )
    if issues:
        return RuleResult(
            rule_id="A03",
            title="基准/偏置脚去耦",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个基准脚缺少去耦或悬空",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="A03",
        title="基准/偏置脚去耦",
        status=RuleStatus.PASS,
        message=f"{checked} 个基准/偏置脚均有电容到地",
    )


def rule_a04_analog_ground_assignment(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for page in project.pages:
        has_analog_ground = any(
            net.upper().startswith(ANALOG_GROUND_PREFIX) for net in page.nets
        )
        if not has_analog_ground:
            continue
        for component in page.components:
            if not _is_audio_component(component):
                continue
            has_analog_pin = any(
                ANALOG_SUPPLY_PATTERN.match(pin.name.strip())
                or REFERENCE_PIN_PATTERN.match(pin.name.strip())
                for pin in component.pins
            )
            if not has_analog_pin:
                continue
            ground_nets = {
                pin.net
                for pin in component.pins
                if pin.net and GROUND_PIN_PATTERN.match(pin.name.strip())
            }
            if not ground_nets:
                continue
            checked += 1
            if not any(
                net.upper().startswith(ANALOG_GROUND_PREFIX)
                for net in ground_nets
            ):
                issues.append(
                    f"{component.ref}: 模拟器件接地脚未接到 AGND"
                    f"（当前 {', '.join(sorted(ground_nets))}）"
                )

    if not checked:
        return RuleResult(
            rule_id="A04",
            title="模拟地归属",
            status=RuleStatus.PASS,
            message="工程未区分 AGND 或没有音频器件接地脚，跳过检查",
        )
    if issues:
        return RuleResult(
            rule_id="A04",
            title="模拟地归属",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 个音频器件接地归属错误",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="A04",
        title="模拟地归属",
        status=RuleStatus.PASS,
        message=f"{checked} 个音频器件的接地脚均连接到 AGND",
    )


def rule_a05_i2s_routing(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for board, (pages, pcbs) in sorted(_board_groups(project).items()):
        if not pages or not pcbs:
            continue
        label = board or "未命名板"
        nets = {
            net
            for page in pages
            for net in page.nets
            if I2S_NET_PATTERN.search(net) and not _is_ground_net(net)
        }
        if len(nets) < 2:
            continue
        checked += 1
        net_keys = {net.upper() for net in nets}
        lengths: dict[str, float] = {}
        for pcb in pcbs:
            for track in pcb.tracks:
                if track.net and track.net.upper() in net_keys:
                    key = track.net.upper()
                    lengths[key] = lengths.get(key, 0.0) + math.hypot(
                        track.end_x - track.start_x,
                        track.end_y - track.start_y,
                    )
        missing = sorted(net for net in nets if net.upper() not in lengths)
        for net in missing:
            issues.append(f"{label}: I2S 网络 {net} 没有走线")
        if lengths and not missing:
            # MCLK 是独立主时钟，不参与 BCLK/LRCLK/SDATA 的组内等长
            skew_lengths = [
                value for key, value in lengths.items() if "MCLK" not in key
            ]
            if len(skew_lengths) >= 2:
                values = [value / MIL_PER_MM for value in skew_lengths]
                skew = max(values) - min(values)
                if skew > I2S_LENGTH_SKEW_LIMIT_MM:
                    issues.append(
                        f"{label}: I2S 网络长度差 {skew:.2f} mm"
                        f" > {I2S_LENGTH_SKEW_LIMIT_MM:.0f} mm"
                    )

    if not checked:
        return RuleResult(
            rule_id="A05",
            title="I2S 布线与等长",
            status=RuleStatus.PASS,
            message="未发现 I2S 总线，跳过检查",
        )
    if issues:
        return RuleResult(
            rule_id="A05",
            title="I2S 布线与等长",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 处 I2S 布线问题",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="A05",
        title="I2S 布线与等长",
        status=RuleStatus.PASS,
        message=f"{checked} 块板的 I2S 网络均已布线且长度差不超过 20 mm",
    )


def rule_a06_analog_digital_partition(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for _board, (pages, pcbs) in sorted(_board_groups(project).items()):
        if not pages or not pcbs:
            continue
        analog_refs = {
            component.ref
            for page in pages
            for component in page.components
            if _is_analog_component(component)
        }
        digital_refs = {
            component.ref
            for page in pages
            for component in page.components
            if _is_digital_component(component) and component.ref not in analog_refs
        }
        for pcb in pcbs:
            pcb_by_ref = {component.ref: component for component in pcb.components}
            analog_components = [
                pcb_by_ref[ref] for ref in analog_refs if ref in pcb_by_ref
            ]
            digital_components = [
                pcb_by_ref[ref] for ref in digital_refs if ref in pcb_by_ref
            ]
            if len(analog_components) < 2 or not digital_components:
                continue
            bbox = _component_bbox(analog_components, 3 * MIL_PER_MM)
            if pcb.outline_bbox_mil:
                min_x, min_y, max_x, max_y = pcb.outline_bbox_mil
                board_area = (max_x - min_x) * (max_y - min_y)
                region_area = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
                if board_area > 0 and region_area / board_area > 0.7:
                    continue  # 模拟区几乎覆盖整板，无法用包围盒判断
            digital_nets = {
                track.net.upper()
                for track in pcb.tracks
                if track.net and DIGITAL_AGGRESSOR_PATTERN.search(track.net)
            }
            if not digital_nets:
                continue
            region_components = [
                component
                for component in pcb.components
                if _component_in_bbox(component, bbox)
            ]
            checked += 1
            flagged: set[str] = set()
            for track in pcb.tracks:
                if not track.net or track.net.upper() not in digital_nets:
                    continue
                segment = (
                    track.start_x,
                    track.start_y,
                    track.end_x,
                    track.end_y,
                )
                if not _segment_intersects_bbox(segment, bbox):
                    continue
                if _point_near_components(
                    (track.start_x, track.start_y),
                    region_components,
                    2 * MIL_PER_MM,
                ) or _point_near_components(
                    (track.end_x, track.end_y),
                    region_components,
                    2 * MIL_PER_MM,
                ):
                    continue
                if track.net.upper() in flagged:
                    continue
                flagged.add(track.net.upper())
                issues.append(f"{pcb.name}: 数字走线 {track.net} 穿越模拟区")

    if not checked:
        return RuleResult(
            rule_id="A06",
            title="模拟/数字区域隔离",
            status=RuleStatus.PASS,
            message="未识别到可划分的模拟区与数字走线，跳过检查",
        )
    if issues:
        return RuleResult(
            rule_id="A06",
            title="模拟/数字区域隔离",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 条数字走线穿越模拟区",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="A06",
        title="模拟/数字区域隔离",
        status=RuleStatus.PASS,
        message=f"{checked} 块板未发现数字走线穿越模拟区",
    )


def _polygons_overlap(first, second) -> bool:
    if any(_point_in_polygon(point, second) for point in first):
        return True
    if any(_point_in_polygon(point, first) for point in second):
        return True
    for index in range(len(first)):
        start = first[index]
        end = first[(index + 1) % len(first)]
        if _segment_hits_polygon(
            (start[0], start[1], end[0], end[1]), second
        ):
            return True
    return False


def rule_a07_copper_pour(project: Eprj3Project) -> RuleResult:
    issues: list[str] = []
    checked = 0
    for pcb in project.pcbs:
        if not pcb.pours:
            continue
        known_nets = {
            net for pads in pcb.pad_nets.values() for net in pads.values()
        } | {track.net for track in pcb.tracks if track.net}
        known_upper = {net.upper() for net in known_nets}

        for pour in pcb.pours:
            checked += 1
            if not pour.net:
                issues.append(
                    f"{pcb.name}: 覆铜 {pour.name or '-'} 未指定网络"
                )
            elif pour.net.upper() not in known_upper:
                issues.append(
                    f"{pcb.name}: 覆铜网络 {pour.net} 在 PCB 中不存在"
                )

        for pour in pcb.pours:
            if not pour.net or not _is_ground_net(pour.net):
                continue
            for component in pcb.components:
                for pad in component.pads:
                    if not pad.net or pad.net.upper() != pour.net.upper():
                        continue
                    if not pad.through_hole and pad.layer_id != pour.layer_id:
                        continue
                    if _point_in_polygon((pad.x, pad.y), pour.polygon):
                        continue
                    connected = False
                    for track in pcb.tracks:
                        if (
                            not track.net
                            or track.net.upper() != pour.net.upper()
                        ):
                            continue
                        if (
                            _point_to_pad_distance(
                                (track.start_x, track.start_y),
                                pad,
                                component.rotation,
                            )
                            <= 0.01
                            or _point_to_pad_distance(
                                (track.end_x, track.end_y),
                                pad,
                                component.rotation,
                            )
                            <= 0.01
                        ):
                            connected = True
                            break
                    if not connected:
                        for via in pcb.vias:
                            if (
                                not via.net
                                or via.net.upper() != pour.net.upper()
                            ):
                                continue
                            if math.hypot(
                                via.x - pad.x, via.y - pad.y
                            ) <= max(pad.width_mil, pad.height_mil) / 2 + 2 * MIL_PER_MM:
                                connected = True
                                break
                    if not connected:
                        issues.append(
                            f"{pcb.name}: 地焊盘 {component.ref}.{pad.number}"
                            f" 不在 {pour.net} 覆铜内且无走线/过孔连接"
                        )

        ground_pours = [
            pour
            for pour in pcb.pours
            if pour.net and _is_ground_net(pour.net)
        ]
        for index, first in enumerate(ground_pours):
            for second in ground_pours[index + 1 :]:
                if first.layer_id != second.layer_id:
                    continue
                if first.net.upper() == second.net.upper():
                    continue
                if _polygons_overlap(first.polygon, second.polygon):
                    issues.append(
                        f"{pcb.name}: {first.net} 与 {second.net} 覆铜"
                        f"在层 {first.layer_id} 重叠"
                    )

    if not checked:
        return RuleResult(
            rule_id="A07",
            title="覆铜与地连通性",
            status=RuleStatus.PASS,
            message="工程内没有覆铜，跳过检查",
        )
    if issues:
        return RuleResult(
            rule_id="A07",
            title="覆铜与地连通性",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 处覆铜问题",
            evidence=tuple(issues[:20]),
        )
    return RuleResult(
        rule_id="A07",
        title="覆铜与地连通性",
        status=RuleStatus.PASS,
        message=f"检查 {checked} 块覆铜，网络与地连通性正常",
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
    rule_p19_pad_size,
    rule_p20_board_edge_clearance,
    rule_p21_silk_over_pad,
    rule_p22_differential_length,
    rule_p23_via_pad_clearance,
    rule_p24_ground_separation,
    rule_a01_decoupling_distance,
    rule_a02_analog_digital_supply,
    rule_a03_reference_decoupling,
    rule_a04_analog_ground_assignment,
    rule_a05_i2s_routing,
    rule_a06_analog_digital_partition,
    rule_a07_copper_pour,
]


def run_project_rules(project: Eprj3Project) -> list[RuleResult]:
    return [rule(project) for rule in PROJECT_RULES]
