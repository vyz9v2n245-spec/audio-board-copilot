import os
from pathlib import Path

import pytest

from audioboard_copilot.eda import find_executable, run_drc

PROJECT_INDEX = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "eprj3"
    / "555呼吸灯板"
    / "555呼吸灯板.eprj3"
)


@pytest.mark.skipif(
    os.environ.get("ABC_RUN_EDA_INTEGRATION") != "1",
    reason="需要本机安装嘉立创 EDA 专业版并通过 ABC_RUN_EDA_INTEGRATION=1 启用",
)
def test_real_eda_drc() -> None:
    assert find_executable(), "找不到 lceda-pro"
    result = run_drc(PROJECT_INDEX)
    assert result.passed is True
    assert result.details == []
