import shutil
from pathlib import Path

from scripts.demo_sequence import narrow_track
from audioboard_copilot.eprj3 import diff_projects, load_eprj3

FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
)


def test_diff_reports_track_width_change(tmp_path: Path) -> None:
    modified = tmp_path / "555_modified"
    shutil.copytree(FIXTURE, modified)
    narrow_track(modified)

    diff = diff_projects(load_eprj3(FIXTURE), load_eprj3(modified))

    assert diff.has_changes
    changes = {change.net: change for change in diff.track_width_changes}
    assert "NET_OUT" in changes
    assert 10.0 in changes["NET_OUT"].old_widths
    assert 3.0 in changes["NET_OUT"].new_widths


def test_diff_no_width_change_for_identical_project() -> None:
    diff = diff_projects(load_eprj3(FIXTURE), load_eprj3(FIXTURE))
    assert not diff.has_changes
    assert diff.track_width_changes == []
