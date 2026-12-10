from pathlib import Path

from click.testing import CliRunner

from audioboard_copilot.bom import build_bom
from audioboard_copilot.cli import main
from audioboard_copilot.eprj3 import load_eprj3
from audioboard_copilot.report import render_bom_csv, render_bom_markdown

PROJECT_DIR = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
)


def test_build_bom_groups_duplicates() -> None:
    lines = build_bom(load_eprj3(PROJECT_DIR))
    assert len(lines) == 14

    by_supplier = {line.supplier_part: line for line in lines}
    assert by_supplier["C7707"].comment == "TLC555QDRG4"
    assert by_supplier["C7707"].quantity == 1
    assert by_supplier["C23186"].quantity == 2
    assert by_supplier["C23186"].designators == ["R6", "R7"]
    assert by_supplier["C15850"].quantity == 2


def test_bom_renderers() -> None:
    lines = build_bom(load_eprj3(PROJECT_DIR))
    csv_text = render_bom_csv(lines)
    assert csv_text.splitlines()[0] == (
        "Comment,Designator,Footprint,LCSC Part #,Manufacturer,"
        "Manufacturer Part,Quantity"
    )
    assert len(csv_text.splitlines()) == 15
    assert "C7707" in csv_text

    md_text = render_bom_markdown(lines)
    assert "| Comment | Designator | Footprint | LCSC Part # |" in md_text
    assert "C165948" in md_text


def test_bom_cli_csv() -> None:
    result = CliRunner().invoke(main, ["bom", str(PROJECT_DIR)])
    assert result.exit_code == 0
    assert "C7707" in result.output
    assert "TLC555QDRG4" in result.output


def test_bom_cli_markdown() -> None:
    result = CliRunner().invoke(main, ["bom", str(PROJECT_DIR), "--format", "md"])
    assert result.exit_code == 0
    assert "| Comment |" in result.output
    assert "C165948" in result.output
