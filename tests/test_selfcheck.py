from pathlib import Path

from click.testing import CliRunner

from audioboard_copilot.cli import main

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_selfcheck_passes() -> None:
    result = CliRunner().invoke(main, ["selfcheck", "--fixtures", str(FIXTURES)])
    assert result.exit_code == 0
    assert "全部通过" in result.output
    assert "spec:check:invalid" in result.output
    assert "project:bom" in result.output
