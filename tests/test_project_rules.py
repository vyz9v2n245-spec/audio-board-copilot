import copy
from pathlib import Path

from audioboard_copilot.eprj3 import (
    CopperPour,
    PadInfo,
    PcbComponent,
    PinInfo,
    SchematicComponent,
    TrackInfo,
    load_eprj3,
)
from audioboard_copilot.rules import RuleStatus, run_project_rules

FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
)


def _results(project):
    return {result.rule_id: result for result in run_project_rules(project)}


def test_project_rules_pass() -> None:
    results = run_project_rules(load_eprj3(FIXTURE))
    assert len(results) == 31
    assert all(result.status is not RuleStatus.FAIL for result in results)


def test_missing_decoupling_fails_p02() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    page = project.pages[0]
    page.components = [component for component in page.components if component.ref != "C1"]
    assert _results(project)["P02"].status is RuleStatus.FAIL


def test_decoupling_is_per_board() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    page = copy.deepcopy(project.pages[0])
    page.board = "Board2"
    page.name = "P1_2"
    page.components = [
        component for component in page.components if component.ref != "C1"
    ]
    project.pages.append(page)
    assert _results(project)["P02"].status is RuleStatus.FAIL


def test_pcb_reference_mismatch_fails_p04() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    pcb = project.pcbs[0]
    pcb.components = [component for component in pcb.components if component.ref != "R7"]
    assert _results(project)["P04"].status is RuleStatus.FAIL


def test_missing_net_on_pcb_fails_p05() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    pcb = project.pcbs[0]
    for pads in pcb.pad_nets.values():
        for pad, net in list(pads.items()):
            if net == "BAT_P":
                del pads[pad]
    pcb.tracks_by_net.pop("BAT_P", None)
    assert _results(project)["P05"].status is RuleStatus.FAIL


def test_single_pin_net_fails_p03() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    project.pages[0].nets["ORPHAN"] = ["R9.1 1"]
    assert _results(project)["P03"].status is RuleStatus.FAIL


def test_missing_outline_fails_p06() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    project.pcbs[0].outline_mm = None
    assert _results(project)["P06"].status is RuleStatus.FAIL


def test_power_on_ground_fails_p07() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    page = project.pages[0]
    u1 = next(component for component in page.components if component.ref == "U1")
    vdd = next(pin for pin in u1.pins if pin.name == "VDD")
    vdd.net = "GND"
    assert _results(project)["P07"].status is RuleStatus.FAIL


def test_pad_count_mismatch_fails_p08() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    pcb = project.pcbs[0]
    u1 = next(component for component in pcb.components if component.ref == "U1")
    u1.pad_count = 1
    assert _results(project)["P08"].status is RuleStatus.FAIL


def test_power_pin_floating_fails_p09() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    page = project.pages[0]
    u1 = next(component for component in page.components if component.ref == "U1")
    vdd = next(pin for pin in u1.pins if pin.name == "VDD")
    vdd.net = None
    assert _results(project)["P09"].status is RuleStatus.FAIL


def test_unrouted_net_fails_p10() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    project.pcbs[0].tracks_by_net.pop("BAT_P", None)
    assert _results(project)["P10"].status is RuleStatus.FAIL


def test_multi_board_groups_are_compared() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    page = copy.deepcopy(project.pages[0])
    page.board = "Board2"
    page.name = "P1_2"
    pcb = copy.deepcopy(project.pcbs[0])
    pcb.board = "Board2"
    pcb.name = "PCB_2"
    project.pages.append(page)
    project.pcbs.append(pcb)

    results = _results(project)
    for rule_id in (
        "P04",
        "P05",
        "P08",
        "P10",
        "P11",
        "P12",
        "P13",
        "P14",
        "P15",
        "P16",
        "P17",
        "P18",
        "P19",
        "P20",
        "P21",
        "P22",
        "P23",
        "P24",
        "A01",
        "A02",
        "A03",
        "A04",
        "A05",
        "A06",
        "A07",
    ):
        assert results[rule_id].status is RuleStatus.PASS


def _j1(project):
    return next(
        component
        for component in project.pages[0].components
        if component.ref == "J1"
    )


def test_usb_one_side_connected_fails_p11() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    j1 = _j1(project)
    dp1 = next(pin for pin in j1.pins if pin.name == "DP1")
    dp1.net = "USB_DP"
    assert _results(project)["P11"].status is RuleStatus.FAIL


def test_usb_short_fails_p11() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    j1 = _j1(project)
    dp1 = next(pin for pin in j1.pins if pin.name == "DP1")
    dn1 = next(pin for pin in j1.pins if pin.name == "DN1")
    dp1.net = "USB_D"
    dn1.net = "USB_D"
    assert _results(project)["P11"].status is RuleStatus.FAIL


def test_connector_ground_floating_fails_p12() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    j1 = _j1(project)
    gnd = next(pin for pin in j1.pins if pin.number == "A1B12")
    gnd.net = None
    assert _results(project)["P12"].status is RuleStatus.FAIL


def test_i2s_bus_passes_with_clock_and_data() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    nets = project.pages[0].nets
    nets["I2S_BCLK"] = ["U1.3 OUT"]
    nets["I2S_LRCLK"] = ["U1.2 TRIG"]
    nets["I2S_SDIN"] = ["U1.5 CONT"]
    assert _results(project)["P13"].status is RuleStatus.PASS


def test_i2s_bus_missing_data_fails_p13() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    nets = project.pages[0].nets
    nets["I2S_BCLK"] = ["U1.3 OUT"]
    nets["I2S_LRCLK"] = ["U1.2 TRIG"]
    assert _results(project)["P13"].status is RuleStatus.FAIL


def test_via_too_small_fails_p14() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    project.pcbs[0].vias[0].hole_mil = 6.0
    assert _results(project)["P14"].status is RuleStatus.FAIL


def _test_component(ref: str, name: str, pins: list[PinInfo]) -> SchematicComponent:
    return SchematicComponent(
        ref=ref,
        name=name,
        symbol=None,
        footprint="TEST",
        supplier_part="C0",
        manufacturer=None,
        manufacturer_part=None,
        x=0,
        y=0,
        rotation=0,
        pins=pins,
    )


def _add_crystal(project) -> None:
    project.pages[0].components.extend(
        [
            _test_component(
                "Y1",
                "16MHz Crystal",
                [
                    PinInfo("1", "XIN", net="XTAL_IN"),
                    PinInfo("2", "XOUT", net="XTAL_OUT"),
                ],
            ),
            _test_component(
                "C6",
                "12pF",
                [
                    PinInfo("1", "1", net="XTAL_IN"),
                    PinInfo("2", "2", net="GND"),
                ],
            ),
            _test_component(
                "C7",
                "12pF",
                [
                    PinInfo("1", "1", net="XTAL_OUT"),
                    PinInfo("2", "2", net="GND"),
                ],
            ),
        ]
    )


def test_crystal_with_load_caps_passes_p15() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    _add_crystal(project)
    assert _results(project)["P15"].status is RuleStatus.PASS


def test_crystal_missing_load_cap_fails_p15() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    _add_crystal(project)
    project.pages[0].components = [
        component for component in project.pages[0].components if component.ref != "C7"
    ]
    assert _results(project)["P15"].status is RuleStatus.FAIL


def test_missing_ground_net_fails_p16() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    nets = project.pages[0].nets
    nets["RETURN"] = nets.pop("GND")
    assert _results(project)["P16"].status is RuleStatus.FAIL


def test_project_warning_fails_p17() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    project.warnings.append("原理图页文件不存在")
    assert _results(project)["P17"].status is RuleStatus.FAIL


def test_track_too_narrow_fails_p18() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    project.pcbs[0].tracks[0].width_mil = 3.0
    assert _results(project)["P18"].status is RuleStatus.FAIL


def test_pad_too_small_fails_p19() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    u1 = next(component for component in project.pcbs[0].components if component.ref == "U1")
    u1.pads[0].width_mil = 1.0
    assert _results(project)["P19"].status is RuleStatus.FAIL


def test_pad_too_close_to_edge_fails_p20() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    pcb = project.pcbs[0]
    min_x, _min_y, _max_x, _max_y = pcb.outline_bbox_mil
    u1 = next(component for component in pcb.components if component.ref == "U1")
    u1.pads[0].x = min_x + 1
    assert _results(project)["P20"].status is RuleStatus.FAIL


def test_silk_over_pad_fails_p21() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    u1 = next(component for component in project.pcbs[0].components if component.ref == "U1")
    pad = u1.pads[0]
    u1.silk_segments = [(pad.x - 500, pad.y, pad.x + 500, pad.y)]
    assert _results(project)["P21"].status is RuleStatus.FAIL


def test_differential_length_mismatch_fails_p22() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    project.pcbs[0].tracks.extend(
        [
            TrackInfo("USB_DP", 1, 10.0, 0.0, 0.0, 1000.0, 0.0),
            TrackInfo("USB_DN", 1, 10.0, 0.0, 0.0, 2000.0, 0.0),
        ]
    )
    assert _results(project)["P22"].status is RuleStatus.FAIL


def test_via_too_close_to_pad_fails_p23() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    pcb = project.pcbs[0]
    u1 = next(component for component in pcb.components if component.ref == "U1")
    pad = next(pad for pad in u1.pads if pad.net)
    via = pcb.vias[0]
    via.x = pad.x
    via.y = pad.y
    via.net = "OTHER_NET"
    assert _results(project)["P23"].status is RuleStatus.FAIL


def test_component_bridging_analog_digital_ground_fails_p24() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    page = project.pages[0]
    r5 = next(component for component in page.components if component.ref == "R5")
    other_pin = next(pin for pin in r5.pins if pin.net != "GND")
    other_pin.net = "AGND"
    page.nets["AGND"] = ["R5.1 1"]
    assert _results(project)["P24"].status is RuleStatus.FAIL


def test_ground_bridge_capacitor_allowed_p24() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    page = project.pages[0]
    page.nets["AGND"] = ["C8.1 1"]
    page.components.append(
        _test_component(
            "C8",
            "100nF",
            [
                PinInfo("1", "1", net="AGND"),
                PinInfo("2", "2", net="GND"),
            ],
        )
    )
    assert _results(project)["P24"].status is RuleStatus.PASS


def test_active_oscillator_skips_p15() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    project.pages[0].components.append(
        _test_component(
            "Y1",
            "12.288MHz 有源晶振",
            [
                PinInfo("1", "VDD", net="BAT_P"),
                PinInfo("2", "GND", net="GND"),
                PinInfo("3", "OUT", net="MCLK_NEW"),
            ],
        )
    )
    assert _results(project)["P15"].status is RuleStatus.PASS


def _add_audio_component(
    project,
    ref: str = "U9",
    name: str = "PCM1808",
    pins: list[PinInfo] | None = None,
    x: float = 100.0,
    y: float = -2350.0,
    pads: list[PadInfo] | None = None,
) -> None:
    project.pages[0].components.append(_test_component(ref, name, pins or []))
    project.pcbs[0].components.append(
        PcbComponent(
            ref=ref,
            name=name,
            footprint="TEST",
            x=x,
            y=y,
            rotation=0,
            layer="TOP",
            pad_count=len(pads or []),
            pads=pads or [],
        )
    )


def test_audio_decoupling_too_far_fails_a01() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    _add_audio_component(
        project,
        pins=[
            PinInfo("8", "VDD", net="BAT_P"),
            PinInfo("4", "GND", net="GND"),
        ],
        pads=[PadInfo("8", 100.0, -2350.0, 30.0, 30.0, net="BAT_P")],
    )
    assert _results(project)["A01"].status is RuleStatus.FAIL


def test_audio_decoupling_near_passes_a01() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    cap = next(
        component for component in project.pcbs[0].components if component.ref == "C3"
    )
    target = next(pad for pad in cap.pads if pad.net == "BAT_P")
    _add_audio_component(
        project,
        pins=[PinInfo("8", "VDD", net="BAT_P")],
        x=target.x,
        y=target.y,
        pads=[PadInfo("8", target.x, target.y, 30.0, 30.0, net="BAT_P")],
    )
    assert _results(project)["A01"].status is RuleStatus.PASS


def test_audio_shared_analog_digital_supply_fails_a02() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    _add_audio_component(
        project,
        pins=[
            PinInfo("1", "AVDD", net="BAT_P"),
            PinInfo("2", "DVDD", net="BAT_P"),
        ],
    )
    assert _results(project)["A02"].status is RuleStatus.FAIL


def test_audio_separate_analog_digital_supply_passes_a02() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    _add_audio_component(
        project,
        pins=[
            PinInfo("1", "AVDD", net="BAT_P"),
            PinInfo("2", "DVDD", net="VBUS_5V"),
        ],
    )
    assert _results(project)["A02"].status is RuleStatus.PASS


def test_audio_reference_without_cap_fails_a03() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    _add_audio_component(
        project,
        pins=[PinInfo("3", "VREF", net="VREF_NEW")],
    )
    assert _results(project)["A03"].status is RuleStatus.FAIL


def test_audio_ground_on_digital_net_fails_a04() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    project.pages[0].nets["AGND"] = ["C1.2 2"]
    _add_audio_component(
        project,
        pins=[
            PinInfo("1", "AVDD", net="BAT_P"),
            PinInfo("4", "GND", net="GND"),
        ],
    )
    assert _results(project)["A04"].status is RuleStatus.FAIL


def test_i2s_unrouted_fails_a05() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    nets = project.pages[0].nets
    nets["I2S_BCLK"] = ["U1.1 GND"]
    nets["I2S_SDIN"] = ["U1.2 TRIG"]
    assert _results(project)["A05"].status is RuleStatus.FAIL


def test_i2s_routed_passes_a05() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    nets = project.pages[0].nets
    nets["I2S_BCLK"] = ["U1.1 GND"]
    nets["I2S_SDIN"] = ["U1.2 TRIG"]
    project.pcbs[0].tracks.extend(
        [
            TrackInfo("I2S_BCLK", 1, 10.0, 0.0, -3000.0, 100.0, -3000.0),
            TrackInfo("I2S_SDIN", 1, 10.0, 0.0, -2900.0, 100.0, -2900.0),
        ]
    )
    assert _results(project)["A05"].status is RuleStatus.PASS


def test_digital_trace_crossing_analog_region_fails_a06() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    _add_audio_component(project, ref="U9", name="OPA1612", x=500.0, y=-3000.0)
    _add_audio_component(project, ref="U10", name="PCM1808", x=500.0, y=-2500.0)
    _add_audio_component(project, ref="D1", name="STM32F407", x=2000.0, y=-3000.0)
    project.pcbs[0].tracks.append(
        TrackInfo("I2S_BCLK", 1, 10.0, 0.0, -2750.0, 1000.0, -2750.0)
    )
    assert _results(project)["A06"].status is RuleStatus.FAIL


def test_digital_trace_far_endpoints_still_fails_a06() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    _add_audio_component(project, ref="U9", name="OPA1612", x=500.0, y=-3000.0)
    _add_audio_component(project, ref="U10", name="PCM1808", x=500.0, y=-2500.0)
    _add_audio_component(
        project,
        ref="D2",
        name="STM32F407",
        x=0.0,
        y=-2750.0,
        pads=[PadInfo("1", 0.0, -2750.0, 30.0, 30.0)],
    )
    _add_audio_component(
        project,
        ref="D3",
        name="USB_TYPE_C",
        x=1000.0,
        y=-2750.0,
        pads=[PadInfo("1", 1000.0, -2750.0, 30.0, 30.0)],
    )
    project.pcbs[0].tracks.append(
        TrackInfo("I2S_BCLK", 1, 10.0, 0.0, -2750.0, 1000.0, -2750.0)
    )
    assert _results(project)["A06"].status is RuleStatus.FAIL


def test_digital_trace_ending_at_audio_pad_passes_a06() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    _add_audio_component(project, ref="U9", name="OPA1612", x=500.0, y=-3000.0)
    _add_audio_component(
        project,
        ref="U10",
        name="PCM1808",
        x=500.0,
        y=-2500.0,
        pads=[PadInfo("1", 500.0, -2500.0, 30.0, 30.0)],
    )
    _add_audio_component(project, ref="D1", name="STM32F407", x=2000.0, y=-3000.0)
    project.pcbs[0].tracks.append(
        TrackInfo("I2S_BCLK", 1, 10.0, 0.0, -2750.0, 500.0, -2500.0)
    )
    assert _results(project)["A06"].status is RuleStatus.PASS


def test_copper_pour_unknown_net_fails_a07() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    project.pcbs[0].pours.append(
        CopperPour(
            net="NOT_A_NET",
            layer_id=1,
            polygon=[(0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0), (0.0, 1000.0)],
            name="BAD",
        )
    )
    assert _results(project)["A07"].status is RuleStatus.FAIL


def test_copper_pour_covering_ground_pads_passes_a07() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    pcb = project.pcbs[0]
    min_x, min_y, max_x, max_y = pcb.outline_bbox_mil
    margin = 100.0
    pcb.pours.append(
        CopperPour(
            net="GND",
            layer_id=1,
            polygon=[
                (min_x - margin, min_y - margin),
                (max_x + margin, min_y - margin),
                (max_x + margin, max_y + margin),
                (min_x - margin, max_y + margin),
            ],
            name="GND_POUR",
        )
    )
    assert _results(project)["A07"].status is RuleStatus.PASS


def test_overlapping_ground_pours_fail_a07() -> None:
    project = copy.deepcopy(load_eprj3(FIXTURE))
    pcb = project.pcbs[0]
    pcb.tracks.append(TrackInfo("AGND", 1, 10.0, 0.0, -3000.0, 100.0, -3000.0))
    pcb.pours.extend(
        [
            CopperPour(
                net="GND",
                layer_id=1,
                polygon=[
                    (0.0, 0.0),
                    (1000.0, 0.0),
                    (1000.0, 1000.0),
                    (0.0, 1000.0),
                ],
            ),
            CopperPour(
                net="AGND",
                layer_id=1,
                polygon=[
                    (500.0, 500.0),
                    (1500.0, 500.0),
                    (1500.0, 1500.0),
                    (500.0, 1500.0),
                ],
            ),
        ]
    )
    assert _results(project)["A07"].status is RuleStatus.FAIL
