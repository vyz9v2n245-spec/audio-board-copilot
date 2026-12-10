import json
import shutil
from pathlib import Path

from click.testing import CliRunner

from audioboard_copilot.cli import main

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "specs"
PROJECT_FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
)


def _make_narrow_track(project_dir: Path) -> None:
    pcb_file = next((project_dir / "pcb").glob("*.epcb2"))
    lines = pcb_file.read_text(encoding="utf-8").splitlines()
    output = []
    changed = False
    for line in lines:
        if (
            not changed
            and '"type":"LINE"' in line
            and '"netName":"NET_OUT"' in line
            and '"width":10' in line
        ):
            head, rest = line.split("||", 1)
            body = rest[:-1] if rest.endswith("|") else rest
            data = json.loads(body)
            data["width"] = 3
            line = (
                head
                + "||"
                + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
                + "|"
            )
            changed = True
        output.append(line)
    if not changed:
        raise AssertionError("没有找到可修改的 NET_OUT 走线")
    pcb_file.write_text("\n".join(output) + "\n", encoding="utf-8")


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


def test_check_project_rule_filter() -> None:
    result = CliRunner().invoke(
        main,
        ["check-project", str(PROJECT_FIXTURE), "--rules", "P18"],
    )
    assert result.exit_code == 0
    assert "P18" in result.output
    assert "P02" not in result.output
    assert "A07" not in result.output


def test_check_project_skip_rule() -> None:
    result = CliRunner().invoke(
        main,
        ["check-project", str(PROJECT_FIXTURE), "--skip", "A07"],
    )
    assert result.exit_code == 0
    assert "A07" not in result.output
    assert "P18" in result.output


def test_project_diff_rules_detects_new_failure(tmp_path: Path) -> None:
    old = tmp_path / "old"
    new = tmp_path / "new"
    shutil.copytree(PROJECT_FIXTURE, old)
    shutil.copytree(PROJECT_FIXTURE, new)
    _make_narrow_track(new)
    result = CliRunner().invoke(
        main, ["project-diff", str(old), str(new), "--rules"]
    )
    assert result.exit_code == 0
    assert "规则影响" in result.output
    assert "新增 FAIL" in result.output
    assert "P18" in result.output


def test_check_project_sarif() -> None:
    import json

    project_dir = (
        Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
    )
    result = CliRunner().invoke(
        main, ["check-project", str(project_dir), "--format", "sarif"]
    )
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["version"] == "2.1.0"
    rule_ids = {
        rule["id"] for rule in payload["runs"][0]["tool"]["driver"]["rules"]
    }
    assert {"P02", "A06"} <= rule_ids
    assert payload["runs"][0]["invocations"][0]["executionSuccessful"] is True


def test_sarif_fail_level() -> None:
    import json

    from audioboard_copilot.eprj3 import load_eprj3
    from audioboard_copilot.report.sarif import render_project_check_sarif
    from audioboard_copilot.rules import RuleResult, RuleStatus

    project_dir = (
        Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
    )
    project = load_eprj3(project_dir)
    results = [
        RuleResult(
            rule_id="P18",
            title="走线宽度 DFM",
            status=RuleStatus.FAIL,
            message="发现 1 段走线过窄",
            evidence=("PCB_555: NET_OUT 线宽 0.076 mm < 0.15 mm",),
        )
    ]
    payload = json.loads(render_project_check_sarif(project, results))
    entry = payload["runs"][0]["results"][0]
    assert entry["ruleId"] == "P18"
    assert entry["level"] == "error"
    assert payload["runs"][0]["invocations"][0]["executionSuccessful"] is False
