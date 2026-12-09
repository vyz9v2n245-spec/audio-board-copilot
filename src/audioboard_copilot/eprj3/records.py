"""`.eprj3` 源文件记录读取。

`esch2` / `epcb2` / `epan2` 都是一行一条 JSON 记录，格式为：

    {"type":"...","ticket":...,"id":"..."}||{"...":"..."}

本模块只负责把文件拆成结构化记录，字段含义由 parser 解释。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Record:
    type: str
    id: str
    body: dict[str, Any]


def read_records(path: Path) -> list[Record]:
    records: list[Record] = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise OSError(f"无法读取工程源文件: {path} ({exc})") from exc

    for line in text.splitlines():
        if not line.strip():
            continue
        head_text, _, body_text = line.partition("||")
        try:
            head = json.loads(head_text)
        except json.JSONDecodeError:
            continue
        body: dict[str, Any] = {}
        if body_text.strip("|"):
            try:
                parsed = json.loads(body_text.rstrip("|"))
            except json.JSONDecodeError:
                parsed = {}
            if isinstance(parsed, dict):
                body = parsed
        records.append(
            Record(
                type=str(head.get("type", "")),
                id=str(head.get("id", "")),
                body=body,
            )
        )
    return records
