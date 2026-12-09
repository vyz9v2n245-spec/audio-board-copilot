import json
from pathlib import Path

import pytest

from audioboard_copilot.spec import SpecError, load_spec

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_ROOT / "fixtures" / "specs"
EPRJ3_FIXTURES = PROJECT_ROOT / "fixtures" / "eprj3"


def test_load_case1() -> None:
    spec = load_spec(FIXTURES / "case1_validation.yaml")
    assert spec.board.name == "validation-audio-board"
    assert spec.board.stage.value == "validation"
    assert len(spec.components) == 4
    assert spec.component("MK1") is not None


def test_duplicate_ref_rejected(tmp_path: Path) -> None:
    spec_path = tmp_path / "duplicate.yaml"
    spec_path.write_text(
        """
schema_version: "0.1"
board: { name: bad, stage: validation }
components:
  - { ref: U1, role: mcu, part: A }
  - { ref: U1, role: dac, part: B }
""",
        encoding="utf-8",
    )
    with pytest.raises(SpecError, match="ref 重复"):
        load_spec(spec_path)


def test_unknown_field_rejected(tmp_path: Path) -> None:
    spec_path = tmp_path / "typo.yaml"
    spec_path.write_text(
        """
schema_version: "0.1"
board: { name: bad, stage: validation }
component:
  - { ref: U1, role: mcu, part: A }
""",
        encoding="utf-8",
    )
    with pytest.raises(SpecError, match="校验失败"):
        load_spec(spec_path)


def test_eprj3_fixture_layout() -> None:
    root = EPRJ3_FIXTURES / "555呼吸灯板"
    index_path = root / "555呼吸灯板.eprj3"
    assert index_path.is_file()

    index = json.loads(index_path.read_text(encoding="utf-8"))
    assert index["format"] == "folder"
    boards = index["profile"]["boards"].values()
    assert any(board["title"] == "555_breathing_led" for board in boards)

    assert (root / "sch" / "SCH_555" / "P1.esch2").is_file()
    assert (root / "pcb" / "PCB_555.epcb2").is_file()
