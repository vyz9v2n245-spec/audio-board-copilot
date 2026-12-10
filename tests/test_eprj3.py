import json
import shutil
from pathlib import Path

from audioboard_copilot.eprj3 import load_eprj3
from audioboard_copilot.eprj3.parser import _first_polygon_points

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


def test_pcb_pad_and_silk_geometry() -> None:
    pcb = load_eprj3(FIXTURE).pcbs[0]
    components = {component.ref: component for component in pcb.components}
    u1 = components["U1"]
    assert len(u1.pads) == 8
    pad1 = next(pad for pad in u1.pads if pad.number == "1")
    assert pad1.net == "GND"
    assert pad1.width_mil > 0 and pad1.height_mil > 0
    assert u1.silk_segments
    assert sum(len(component.pads) for component in pcb.components) == 63
    assert sum(len(component.silk_segments) for component in pcb.components) == 295
    assert pcb.outline_bbox_mil is not None


def test_first_polygon_points() -> None:
    path = [[100, -4550, "L", 2050, -4550, 2050, -2350, 100, -2350, 100, -4550]]
    points = _first_polygon_points(path)
    assert len(points) == 5
    assert points[0] == (100.0, -4550.0)
    assert points[2] == (2050.0, -2350.0)

    rectangle = _first_polygon_points([["R", 0, 0, 100, 50, 0, 0]])
    assert rectangle == [
        (0.0, 0.0),
        (100.0, 0.0),
        (100.0, 50.0),
        (0.0, 50.0),
    ]


def test_parse_copper_pour_record(tmp_path: Path) -> None:
    destination = tmp_path / "555_pour"
    shutil.copytree(FIXTURE, destination)
    pcb_file = next((destination / "pcb").glob("*.epcb2"))
    lines = pcb_file.read_text(encoding="utf-8").splitlines()
    start = next(
        index
        for index, line in enumerate(lines)
        if '"docType":"PCB"' in line
    )
    end = next(
        (
            index
            for index in range(start + 1, len(lines))
            if '"type":"DOCHEAD"' in lines[index]
        ),
        len(lines),
    )
    record = {
        "type": "POUR",
        "ticket": 9999,
        "id": "abcdef0123456789",
    }
    body = {
        "partitionId": None,
        "groupId": 0,
        "layerId": 1,
        "locked": False,
        "zIndex": -1,
        "netName": "GND",
        "width": 10,
        "name": "GND_POUR",
        "order": 1,
        "path": [
            [
                100,
                -4550,
                "L",
                2050,
                -4550,
                2050,
                -2350,
                100,
                -2350,
                100,
                -4550,
            ]
        ],
        "pourType": "SOLID",
        "keepIsland": False,
    }
    line = (
        json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        + "||"
        + json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        + "|"
    )
    lines.insert(end, line)
    pcb_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    project = load_eprj3(destination)
    pours = project.pcbs[0].pours
    assert len(pours) == 1
    assert pours[0].net == "GND"
    assert pours[0].layer_id == 1
    assert len(pours[0].polygon) == 5
