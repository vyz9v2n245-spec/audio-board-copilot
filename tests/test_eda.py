from pathlib import Path

import pytest
from click.testing import CliRunner

import audioboard_copilot.cli as cli_module
import audioboard_copilot.eda.cli as eda_cli
from audioboard_copilot.cli import main

PROJECT_DIR = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
)


def test_run_drc_passes_and_closes_session(monkeypatch) -> None:
    closed: list[str] = []
    monkeypatch.setattr(eda_cli, "open_project", lambda path: "session-1")
    monkeypatch.setattr(
        eda_cli,
        "invoke",
        lambda session, code, timeout=240: {
            "board": "board",
            "pcb": "pcb",
            "passed": True,
            "details": [],
        },
    )
    monkeypatch.setattr(eda_cli, "close_session", lambda session: closed.append(session))

    result = eda_cli.run_drc(Path("dummy.eprj3"))
    assert result.passed is True
    assert closed == ["session-1"]


def test_run_drc_error_closes_session(monkeypatch) -> None:
    closed: list[str] = []
    monkeypatch.setattr(eda_cli, "open_project", lambda path: "session-1")
    monkeypatch.setattr(
        eda_cli, "invoke", lambda session, code, timeout=240: {"error": "no board"}
    )
    monkeypatch.setattr(eda_cli, "close_session", lambda session: closed.append(session))

    with pytest.raises(eda_cli.EdaCliError, match="no board"):
        eda_cli.run_drc(Path("dummy.eprj3"))
    assert closed == ["session-1"]


def test_run_drc_all(monkeypatch) -> None:
    closed: list[str] = []
    monkeypatch.setattr(eda_cli, "open_project", lambda path: "session-1")
    monkeypatch.setattr(
        eda_cli,
        "invoke",
        lambda session, code, timeout=360: {
            "results": [
                {"board": "B1", "pcb": "P1", "passed": True, "details": []},
                {"board": "B2", "pcb": "P2", "passed": False, "details": ["clearance"]},
            ]
        },
    )
    monkeypatch.setattr(eda_cli, "close_session", lambda session: closed.append(session))

    results = eda_cli.run_drc_all(Path("dummy.eprj3"))
    assert len(results) == 2
    assert results[0].passed is True
    assert results[1].passed is False
    assert results[1].details == ["clearance"]
    assert closed == ["session-1"]


def test_close_session_retries_then_aborts(monkeypatch) -> None:
    calls: list[list[str]] = []

    def fake_run(command, timeout=30):
        calls.append(command)
        raise eda_cli.EdaCliError("close failed")

    monkeypatch.setattr(eda_cli, "run_command", fake_run)
    monkeypatch.setattr(eda_cli.time, "sleep", lambda seconds: None)

    eda_cli.close_session("session-x")
    assert len(calls) == 3
    assert calls[0][:2] == ["session", "close"]
    assert calls[1][:2] == ["session", "close"]
    assert calls[2][:2] == ["session", "abort"]


def test_drc_cli_pass(monkeypatch) -> None:
    monkeypatch.setattr(
        cli_module,
        "run_drc",
        lambda path: eda_cli.DrcResult("board", "pcb", True, []),
    )
    result = CliRunner().invoke(main, ["drc", str(PROJECT_DIR)])
    assert result.exit_code == 0
    assert "PASS" in result.output


def test_drc_cli_fail(monkeypatch) -> None:
    monkeypatch.setattr(
        cli_module,
        "run_drc",
        lambda path: eda_cli.DrcResult("board", "pcb", False, ["clearance"]),
    )
    result = CliRunner().invoke(main, ["drc", str(PROJECT_DIR)])
    assert result.exit_code == 1
    assert "FAIL" in result.output
    assert "clearance" in result.output


def test_drc_cli_all_boards_fail(monkeypatch) -> None:
    monkeypatch.setattr(
        cli_module,
        "run_drc_all",
        lambda path: [
            eda_cli.DrcResult("B1", "P1", True, []),
            eda_cli.DrcResult("B2", "P2", False, ["clearance"]),
        ],
    )
    result = CliRunner().invoke(main, ["drc", str(PROJECT_DIR), "--all-boards"])
    assert result.exit_code == 1
    assert "B1" in result.output
    assert "B2" in result.output
    assert "clearance" in result.output


def test_eda_doctor_cli(monkeypatch) -> None:
    monkeypatch.setattr(cli_module, "doctor", lambda: {"connected": True, "versionMatch": True})
    result = CliRunner().invoke(main, ["eda-doctor"])
    assert result.exit_code == 0
    assert '"connected": true' in result.output
