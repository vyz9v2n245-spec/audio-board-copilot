from pathlib import Path

from click.testing import CliRunner

from audioboard_copilot.cli import main

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "specs"


def test_inspect_ok() -> None:
    result = CliRunner().invoke(main, ["inspect", str(FIXTURES / "case1_validation.yaml")])
    assert result.exit_code == 0
    assert "validation-audio-board" in result.output
    assert "器件清单" in result.output


def test_check_valid_exit_zero() -> None:
    result = CliRunner().invoke(main, ["check", str(FIXTURES / "case2_measurement.yaml")])
    assert result.exit_code == 0
    assert "全部规则 PASS" in result.output


def test_check_invalid_exit_one_and_json() -> None:
    result = CliRunner().invoke(
        main,
        ["check", str(FIXTURES / "case1_invalid_level.yaml"), "--json"],
    )
    assert result.exit_code == 1
    assert '"FAIL"' in result.output
    assert '"R04"' in result.output


def test_diff_ok() -> None:
    result = CliRunner().invoke(
        main,
        [
            "diff",
            str(FIXTURES / "case2_measurement.yaml"),
            str(FIXTURES / "case3_measurement_swap.yaml"),
        ],
    )
    assert result.exit_code == 0
    assert "U5" in result.output
    assert "5V_A" in result.output


def test_project_eprj3_ok() -> None:
    project_dir = (
        Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
    )
    result = CliRunner().invoke(main, ["project", str(project_dir)])
    assert result.exit_code == 0
    assert "555_breathing_led" in result.output
    assert "C165948" in result.output


def test_project_eprj3_json() -> None:
    project_dir = (
        Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
    )
    result = CliRunner().invoke(main, ["project", str(project_dir), "--json"])
    assert result.exit_code == 0
    assert '"supplier_part": "C7707"' in result.output
    assert '"outline_mm"' in result.output


def test_check_project_ok() -> None:
    project_dir = (
        Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
    )
    result = CliRunner().invoke(main, ["check-project", str(project_dir)])
    assert result.exit_code == 0
    assert "全部规则 PASS" in result.output


def test_check_project_json() -> None:
    project_dir = (
        Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
    )
    result = CliRunner().invoke(main, ["check-project", str(project_dir), "--json"])
    assert result.exit_code == 0
    assert '"P02"' in result.output
    assert '"PASS"' in result.output
    assert '"fix_plan"' in result.output


def test_check_project_html() -> None:
    project_dir = (
        Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
    )
    result = CliRunner().invoke(
        main, ["check-project", str(project_dir), "--format", "html"]
    )
    assert result.exit_code == 0
    assert "<!DOCTYPE html>" in result.output
    assert "A06" in result.output


def test_check_project_json_and_html_conflict() -> None:
    project_dir = (
        Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
    )
    result = CliRunner().invoke(
        main,
        ["check-project", str(project_dir), "--json", "--format", "html"],
    )
    assert result.exit_code != 0
    assert "--json" in result.output
