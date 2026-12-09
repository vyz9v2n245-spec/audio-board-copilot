"""spec 文件加载与校验。"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from .model import BoardSpec


class SpecError(Exception):
    """spec 读取或校验失败，携带可直接展示给用户的中文信息。"""


def _format_validation_error(exc: ValidationError) -> str:
    lines = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"])
        lines.append(f"  - {location}: {error['msg']}")
    return "\n".join(lines)


def load_spec(path: Path) -> BoardSpec:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SpecError(f"无法读取 spec 文件: {path} ({exc})") from exc

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise SpecError(f"YAML 解析失败: {path}\n  {exc}") from exc

    if not isinstance(data, dict):
        raise SpecError(f"spec 顶层必须是映射（YAML 对象）: {path}")

    try:
        return BoardSpec.model_validate(data)
    except ValidationError as exc:
        raise SpecError(
            f"spec 校验失败: {path}\n{_format_validation_error(exc)}"
        ) from exc
