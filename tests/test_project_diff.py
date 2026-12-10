import copy
from pathlib import Path

from click.testing import CliRunner

from audioboard_copilot.cli import main
from audioboard_copilot.eprj3 import diff_projects, load_eprj3

PROJECT_DIR = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
)


def test_same_project_has_no_diff() -> None:
    project = load_eprj3(PROJECT_DIR)
    diff = diff_projects(project, project)
    assert diff.has_changes is False


def test_component_net_and_pcb_diff() -> None:
    old = load_eprj3(PROJECT_DIR)
    new = copy.deepcopy(old)

    u1 = next(component for component in new.pages[0].components if component.ref == "U1")
    u1.supplier_part = "C999999"

    new.pages[0].components = [
        component for component in new.pages[0].components if component.ref != "R7"
    ]
    new.pcbs[0].components = [
        component for component in new.pcbs[0].components if component.ref != "R7"
    ]

    new.pages[0].nets["NEW_NET"] = ["U1.1 GND"]
    new.pages[0].nets["NET_TRIG"].remove("C4.1 1")
    new.pcbs[0].track_count += 1
    new.pcbs[0].via_count += 1
    new.pcbs[0].outline_mm = (50.0, 56.0)

    diff = diff_projects(old, new)
    assert diff.has_changes is True
    assert diff.components_removed == ["R7"]
    changed_refs = {change.ref for change in diff.components_changed}
    assert "U1" in changed_refs
    u1_change = next(change for change in diff.components_changed if change.ref == "U1")
    assert any(item.field == "supplier_part" for item in u1_change.fields)

    assert diff.nets_added == ["NEW_NET"]
    net_change = next(change for change in diff.nets_changed if change.net == "NET_TRIG")
    assert net_change.removed_pins == ["C4.1 1"]

    assert diff.pcb_components_removed == ["R7"]
    assert diff.track_count == (172, 173)
    assert diff.via_count == (15, 16)
    assert diff.outline_mm == ((49.53, 55.88), (50.0, 56.0))


def test_project_diff_cli_same() -> None:
    result = CliRunner().invoke(
        main, ["project-diff", str(PROJECT_DIR), str(PROJECT_DIR)]
    )
    assert result.exit_code == 0
    assert "两个工程无差异" in result.output


def test_project_diff_cli_json() -> None:
    result = CliRunner().invoke(
        main, ["project-diff", str(PROJECT_DIR), str(PROJECT_DIR), "--json"]
    )
    assert result.exit_code == 0
    assert '"old_name"' in result.output
    assert '"has_changes"' not in result.output
