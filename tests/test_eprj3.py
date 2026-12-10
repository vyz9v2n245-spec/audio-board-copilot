from pathlib import Path

from audioboard_copilot.eprj3 import load_eprj3

FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
)


def test_load_project() -> None:
    project = load_eprj3(FIXTURE)
    assert project.name == "555呼吸灯板"
    assert project.format == "folder"
    assert project.boards == ["555_breathing_led"]
    assert len(project.pages) == 1
    assert len(project.pcbs) == 1
    assert project.warnings == []
    assert project.pages[0].board == "555_breathing_led"
    assert project.pcbs[0].board == "555_breathing_led"


def test_components_and_bom() -> None:
    page = load_eprj3(FIXTURE).pages[0]
    assert len(page.components) == 17
    components = {component.ref: component for component in page.components}
    assert components["U1"].supplier_part == "C7707"
    assert components["U2"].supplier_part == "C9900002169"
    assert components["J1"].supplier_part == "C165948"
    assert components["C4"].name == "0603B103K500NT"
    assert components["U1"].footprint == "SOIC-8_L4.9-W3.9-P1.27-LS6.0-BL"


def test_netlist() -> None:
    page = load_eprj3(FIXTURE).pages[0]
    assert set(page.nets) == {
        "BAT_P",
        "GND",
        "LED_A",
        "NET_CC1",
        "NET_CC2",
        "NET_CV",
        "NET_DISCH",
        "NET_OUT",
        "NET_PROG",
        "NET_TRIG",
        "VBUS_5V",
    }
    assert {"U1.8 VDD", "U1.4 RESET", "U2.5 BAT"} <= set(page.nets["BAT_P"])
    assert {"U1.2 TRIG", "U1.6 THRES", "R2.2 2"} <= set(page.nets["NET_TRIG"])
    assert {"U1.3 OUT", "R3.1 1", "R4.1 1"} <= set(page.nets["NET_OUT"])
    assert {"J1.B4A9 VBUS", "U2.4 VCC", "U2.8 CE"} <= set(page.nets["VBUS_5V"])


def test_pcb_summary() -> None:
    pcb = load_eprj3(FIXTURE).pcbs[0]
    assert len(pcb.components) == 17
    assert len(pcb.vias) == 15
    assert len(pcb.tracks) == 172
    assert pcb.track_count == 172
    assert pcb.via_count == 15
    assert pcb.net_count == 11
    assert pcb.outline_mm == (49.53, 55.88)
    assert pcb.pad_nets["U1"]["8"] == "BAT_P"
    assert pcb.pad_nets["U1"]["2"] == "NET_TRIG"
    assert pcb.pad_nets["U1"]["1"] == "GND"
