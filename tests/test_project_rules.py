import copy
from pathlib import Path

from audioboard_copilot.eprj3 import (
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
    assert len(results) == 24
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
