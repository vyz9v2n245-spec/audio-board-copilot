from pathlib import Path

import pytest

from audioboard_copilot.spec import SpecError, load_spec

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "specs"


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
