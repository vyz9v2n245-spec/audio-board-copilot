"""spec 级规则（v0.1）。

这些规则只依赖 spec 声明，不依赖 .eprj3 工程，因此可以在画板之前发现问题。
每条规则都必须给出 PASS/FAIL/UNKNOWN 与可追溯依据。
"""

from __future__ import annotations

from ..spec import ACTIVE_ROLES, BoardSpec, BoardStage, Role
from .base import RuleResult, RuleStatus

#: 电流预算保留 20% 余量
CURRENT_HEADROOM = 0.8

#: 电平比较容差（V）
LEVEL_TOLERANCE_V = 0.05

_TENTH_UF_VALUES = {"100nf", "0.1uf", "0.10uf", "100000pf"}


def _cap_is_100nf(value: str) -> bool:
    normalized = (
        value.strip()
        .lower()
        .replace("µ", "u")
        .replace("μ", "u")
        .replace(" ", "")
    )
    return normalized in _TENTH_UF_VALUES


def rule_r01_power_rail_exists(spec: BoardSpec) -> RuleResult:
    known = spec.power_net_names
    missing = [
        f"{component.ref} 引用电源 {rail}"
        for component in spec.components
        for rail in component.supply_rails
        if rail not in known
    ]
    if missing:
        return RuleResult(
            rule_id="R01",
            title="电源轨存在性",
            status=RuleStatus.FAIL,
            message=f"有 {len(missing)} 处引用了未定义的电源轨",
            evidence=tuple(missing),
        )
    return RuleResult(
        rule_id="R01",
        title="电源轨存在性",
        status=RuleStatus.PASS,
        message=f"全部 {len(known)} 个电源网络均已定义",
    )


def rule_r02_supply_voltage(spec: BoardSpec) -> RuleResult:
    rail_voltages = spec.rail_voltages
    violations: list[str] = []
    unknown: list[str] = []

    for component in spec.components:
        if not component.supply_rails:
            continue
        if component.supply_range_v is None:
            unknown.append(f"{component.ref} 未声明 supply_range_v")
            continue
        low, high = component.supply_range_v
        for rail in component.supply_rails:
            voltage = rail_voltages.get(rail)
            if voltage is None:
                continue  # R01 负责报告
            if not (low <= voltage <= high):
                violations.append(
                    f"{component.ref}: {rail} 为 {voltage:g} V，超出允许范围 "
                    f"{low:g}–{high:g} V"
                )

    if violations:
        return RuleResult(
            rule_id="R02",
            title="供电电压范围",
            status=RuleStatus.FAIL,
            message=f"有 {len(violations)} 处供电电压超出器件范围",
            evidence=tuple(violations + unknown),
        )
    if unknown:
        return RuleResult(
            rule_id="R02",
            title="供电电压范围",
            status=RuleStatus.UNKNOWN,
            message=f"有 {len(unknown)} 个器件的允许电压范围未知，无法完全判定",
            evidence=tuple(unknown),
        )
    return RuleResult(
        rule_id="R02",
        title="供电电压范围",
        status=RuleStatus.PASS,
        message="所有已声明电源范围的器件均满足要求",
    )


def rule_r03_decoupling(spec: BoardSpec) -> RuleResult:
    missing = []
    for component in spec.components:
        if component.role not in ACTIVE_ROLES:
            continue
        if not any(_cap_is_100nf(cap) for cap in component.decoupling):
            missing.append(
                f"{component.ref}（{component.role.value}）未声明 100 nF 去耦"
            )
    if missing:
        return RuleResult(
            rule_id="R03",
            title="电源去耦",
            status=RuleStatus.FAIL,
            message=f"有 {len(missing)} 个有源器件缺少 100 nF 去耦声明",
            evidence=tuple(missing),
        )
    return RuleResult(
        rule_id="R03",
        title="电源去耦",
        status=RuleStatus.PASS,
        message="所有有源器件均已声明 100 nF 去耦",
    )


def rule_r04_interface_voltage(spec: BoardSpec) -> RuleResult:
    mismatches: list[str] = []
    unknown: list[str] = []

    for connection in spec.connections:
        if connection.voltage_v is None:
            continue
        for endpoint in connection.endpoints:
            component = spec.component(endpoint.ref)
            if component is None:
                mismatches.append(
                    f"{connection.net} 引用了不存在的器件 {endpoint.ref}"
                )
                continue
            if component.io_voltage_v is None:
                unknown.append(
                    f"{component.ref} 未声明 io_voltage_v（{connection.net}）"
                )
                continue
            delta = abs(component.io_voltage_v - connection.voltage_v)
            if delta > LEVEL_TOLERANCE_V:
                mismatches.append(
                    f"{connection.net}: {component.ref} 的 IO 电平 "
                    f"{component.io_voltage_v:g} V 与网络电平 "
                    f"{connection.voltage_v:g} V 不一致"
                )

    if mismatches:
        return RuleResult(
            rule_id="R04",
            title="接口电平一致性",
            status=RuleStatus.FAIL,
            message=f"发现 {len(mismatches)} 处接口电平不一致",
            evidence=tuple(mismatches + unknown),
        )
    if unknown:
        return RuleResult(
            rule_id="R04",
            title="接口电平一致性",
            status=RuleStatus.UNKNOWN,
            message=f"有 {len(unknown)} 个端点未声明 IO 电平，无法完全判定",
            evidence=tuple(unknown),
        )
    return RuleResult(
        rule_id="R04",
        title="接口电平一致性",
        status=RuleStatus.PASS,
        message="所有已声明电平的接口端点与网络电平一致",
    )


def rule_r05_current_budget(spec: BoardSpec) -> RuleResult:
    checked: list[str] = []
    violations: list[str] = []
    unknown: list[str] = []

    for rail in spec.power.rails:
        if rail.max_current_a is None:
            continue
        consumers = [
            component
            for component in spec.components
            if rail.name in component.supply_rails
        ]
        known_current = sum(
            component.current_a
            for component in consumers
            if component.current_a is not None
        )
        missing = [
            component.ref for component in consumers if component.current_a is None
        ]
        limit = rail.max_current_a * CURRENT_HEADROOM
        checked.append(
            f"{rail.name}: 已知负载 {known_current * 1000:.1f} mA / "
            f"上限 {rail.max_current_a * 1000:.1f} mA"
        )
        if known_current > limit:
            violations.append(
                f"{rail.name} 已知负载 {known_current * 1000:.1f} mA 超过 "
                f"80% 预算 {limit * 1000:.1f} mA"
            )
        if missing:
            unknown.append(
                f"{rail.name}: {', '.join(missing)} 未声明 current_a"
            )

    if violations:
        return RuleResult(
            rule_id="R05",
            title="电源电流预算",
            status=RuleStatus.FAIL,
            message=f"有 {len(violations)} 个电源轨超出 80% 电流预算",
            evidence=tuple(violations + unknown + checked),
        )
    if unknown:
        return RuleResult(
            rule_id="R05",
            title="电源电流预算",
            status=RuleStatus.UNKNOWN,
            message=f"有 {len(unknown)} 处负载电流未声明，无法完全判定",
            evidence=tuple(unknown + checked),
        )
    if not checked:
        return RuleResult(
            rule_id="R05",
            title="电源电流预算",
            status=RuleStatus.PASS,
            message="没有声明电流上限的电源轨，跳过预算检查",
        )
    return RuleResult(
        rule_id="R05",
        title="电源电流预算",
        status=RuleStatus.PASS,
        message="所有声明了上限的电源轨均在 80% 预算内",
        evidence=tuple(checked),
    )


def rule_r06_audio_chain(spec: BoardSpec) -> RuleResult:
    roles = {component.role for component in spec.components}
    issues: list[str] = []

    if Role.MIC not in roles:
        issues.append("缺少麦克风（role: mic）")

    if spec.board.stage is BoardStage.VALIDATION:
        if not roles & {Role.DAC, Role.AMP}:
            issues.append("验证阶段至少需要 DAC 或功放之一")
    elif spec.board.stage is BoardStage.MEASUREMENT:
        if not roles & {Role.ADC, Role.CODEC}:
            issues.append("测量阶段需要 ADC 或 codec")
        if Role.PREAMP not in roles:
            issues.append("测量阶段需要麦克风前置（role: preamp）")
        mics = [c for c in spec.components if c.role is Role.MIC]
        if mics and all(
            mic.params.get("mic_type") != "analog_measurement" for mic in mics
        ):
            issues.append("测量阶段麦克风应声明 params.mic_type: analog_measurement")
    else:
        if not roles & {Role.ADC, Role.CODEC}:
            issues.append("定型阶段需要 ADC 或 codec")
        if not roles & {Role.DAC, Role.AMP}:
            issues.append("定型阶段需要 DAC 或功放")

    if issues:
        return RuleResult(
            rule_id="R06",
            title="音频链路完整性",
            status=RuleStatus.FAIL,
            message=f"当前 {spec.board.stage.value} 阶段的音频链路缺少 {len(issues)} 项",
            evidence=tuple(issues),
        )
    present = ", ".join(sorted(role.value for role in roles))
    return RuleResult(
        rule_id="R06",
        title="音频链路完整性",
        status=RuleStatus.PASS,
        message=f"音频链路满足 {spec.board.stage.value} 阶段要求",
        evidence=(f"当前角色: {present}",),
    )


def rule_r07_bom_integrity(spec: BoardSpec) -> RuleResult:
    issues: list[str] = []

    for component in spec.components:
        if not component.part.strip():
            issues.append(f"{component.ref} 未填写 part")
        if not component.package:
            issues.append(f"{component.ref} 未填写 package")

    for connection in spec.connections:
        for endpoint in connection.endpoints:
            if spec.component(endpoint.ref) is None:
                issues.append(
                    f"连接 {connection.net} 引用了不存在的器件 {endpoint.ref}"
                )

    nets = [connection.net for connection in spec.connections]
    duplicates = sorted({net for net in nets if nets.count(net) > 1})
    for net in duplicates:
        issues.append(f"连接名重复: {net}")

    if issues:
        return RuleResult(
            rule_id="R07",
            title="BOM 与引用完整性",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 处 BOM/引用问题",
            evidence=tuple(issues),
        )
    return RuleResult(
        rule_id="R07",
        title="BOM 与引用完整性",
        status=RuleStatus.PASS,
        message=f"{len(spec.components)} 个器件的 BOM 字段与连接引用完整",
    )


def rule_r08_mic_bias(spec: BoardSpec) -> RuleResult:
    analog_mics = [
        component
        for component in spec.components
        if component.role is Role.MIC
        and component.params.get("mic_type") == "analog_measurement"
    ]
    digital_mics = [
        component
        for component in spec.components
        if component.role is Role.MIC
        and component.params.get("mic_type") == "digital_mems"
    ]

    if not analog_mics and not digital_mics:
        return RuleResult(
            rule_id="R08",
            title="麦克风偏置与配置",
            status=RuleStatus.UNKNOWN,
            message="未找到声明了 mic_type 的麦克风，无法检查",
        )

    issues: list[str] = []
    unknown: list[str] = []

    for mic in analog_mics:
        bias = mic.params.get("bias_v")
        bias_range = mic.params.get("bias_range_v")
        if bias is None or bias_range is None:
            unknown.append(f"{mic.ref} 未同时声明 bias_v 与 bias_range_v")
            continue
        low, high = bias_range
        if not (low <= bias <= high):
            issues.append(
                f"{mic.ref} 偏置 {bias:g} V 超出麦克风要求 "
                f"{low:g}–{high:g} V"
            )

    for mic in digital_mics:
        if not mic.params.get("lr_pin") and not mic.params.get("lr_config"):
            unknown.append(f"{mic.ref} 未声明 L/R 选通（lr_pin 或 lr_config）")

    if issues:
        return RuleResult(
            rule_id="R08",
            title="麦克风偏置与配置",
            status=RuleStatus.FAIL,
            message=f"发现 {len(issues)} 处麦克风配置问题",
            evidence=tuple(issues + unknown),
        )
    if unknown:
        return RuleResult(
            rule_id="R08",
            title="麦克风偏置与配置",
            status=RuleStatus.UNKNOWN,
            message=f"有 {len(unknown)} 个麦克风缺少必要参数，无法完全判定",
            evidence=tuple(unknown),
        )
    return RuleResult(
        rule_id="R08",
        title="麦克风偏置与配置",
        status=RuleStatus.PASS,
        message="麦克风偏置电压与 L/R 配置均在要求范围内",
    )


RULES = [
    rule_r01_power_rail_exists,
    rule_r02_supply_voltage,
    rule_r03_decoupling,
    rule_r04_interface_voltage,
    rule_r05_current_budget,
    rule_r06_audio_chain,
    rule_r07_bom_integrity,
    rule_r08_mic_bias,
]


def run_all_rules(spec: BoardSpec) -> list[RuleResult]:
    return [rule(spec) for rule in RULES]
