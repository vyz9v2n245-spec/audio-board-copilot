import json
import shutil
from pathlib import Path

from scripts.demo_sequence import narrow_track

FIXTURE = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eprj3" / "555呼吸灯板"
)


def test_narrow_track_changes_width(tmp_path: Path) -> None:
    project = tmp_path / "555"
    shutil.copytree(FIXTURE, project)

    narrow_track(project)

    pcb_file = next((project / "pcb").glob("*.epcb2"))
    widths = []
    for line in pcb_file.read_text(encoding="utf-8").splitlines():
        if '"type":"LINE"' not in line or '"netName":"NET_OUT"' not in line:
            continue
        head, rest = line.split("||", 1)
        body = rest[:-1] if rest.endswith("|") else rest
        widths.append(json.loads(body)["width"])

    assert widths, "没有解析到 NET_OUT 走线"
    assert 3 in widths
