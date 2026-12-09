"""两份 spec 的差异：换主控、换麦、换 codec 后到底变了什么。"""

from __future__ import annotations

from typing import Any

from .spec import BoardSpec, Component, Connection, PowerRail

_COMPONENT_FIELDS = (
    "role",
    "part",
    "package",
    "supply_rails",
    "supply_range_v",
    "io_voltage_v",
    "current_a",
    "params",
)

_RAIL_FIELDS = ("voltage_v", "max_current_a", "source")

_CONNECTION_FIELDS = ("type", "voltage_v")


def _jsonable(value: Any) -> Any:
    if isinstance(value, tuple):
        return list(value)
    if hasattr(value, "value"):
        return value.value
    return value


def _component_field(component: Component, field: str) -> Any:
    return _jsonable(getattr(component, field))


def _rail_field(rail: PowerRail, field: str) -> Any:
    return _jsonable(getattr(rail, field))


def _connection_field(connection: Connection, field: str) -> Any:
    return _jsonable(getattr(connection, field))


def _diff_objects(old_items: list[Any], new_items: list[Any], key: str, fields: tuple[str, ...], getter) -> dict:
    old_map = {getattr(item, key): item for item in old_items}
    new_map = {getattr(item, key): item for item in new_items}

    added = [getattr(item, key) for item in new_items if getattr(item, key) not in old_map]
    removed = [getattr(item, key) for item in old_items if getattr(item, key) not in new_map]
    changed = []
    for name in sorted(set(old_map) & set(new_map)):
        field_changes = {}
        for field in fields:
            old_value = getter(old_map[name], field)
            new_value = getter(new_map[name], field)
            if old_value != new_value:
                field_changes[field] = {"old": old_value, "new": new_value}
        if field_changes:
            changed.append({"name": name, "fields": field_changes})
    return {"added": added, "removed": removed, "changed": changed}


def diff_specs(old: BoardSpec, new: BoardSpec) -> dict:
    return {
        "old": {
            "name": old.board.name,
            "revision": old.board.revision,
            "stage": old.board.stage.value,
        },
        "new": {
            "name": new.board.name,
            "revision": new.board.revision,
            "stage": new.board.stage.value,
        },
        "components": _diff_objects(
            old.components, new.components, "ref", _COMPONENT_FIELDS, _component_field
        ),
        "rails": _diff_objects(
            old.power.rails, new.power.rails, "name", _RAIL_FIELDS, _rail_field
        ),
        "connections": _diff_objects(
            old.connections, new.connections, "net", _CONNECTION_FIELDS, _connection_field
        ),
    }


def is_empty(diff: dict) -> bool:
    return not any(
        diff[key]["added"] or diff[key]["removed"] or diff[key]["changed"]
        for key in ("components", "rails", "connections")
    )


def _format_value(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, list):
        return "[" + ", ".join(_format_value(item) for item in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(
            f"{key}: {_format_value(item)}" for key, item in value.items()
        ) + "}"
    return str(value)


def render_diff_text(diff: dict) -> str:
    lines = [
        "spec diff",
        f"旧：{diff['old']['name']}（版本 {diff['old']['revision']}，"
        f"{diff['old']['stage']}）",
        f"新：{diff['new']['name']}（版本 {diff['new']['revision']}，"
        f"{diff['new']['stage']}）",
    ]

    if is_empty(diff):
        lines += ["", "两份 spec 无差异。"]
        return "\n".join(lines)

    sections = [
        ("器件", "components"),
        ("电源轨", "rails"),
        ("连接", "connections"),
    ]
    for label, key in sections:
        section = diff[key]
        if not (section["added"] or section["removed"] or section["changed"]):
            continue
        lines += ["", f"## {label}", ""]
        for name in section["added"]:
            lines.append(f"+ {name}")
        for name in section["removed"]:
            lines.append(f"- {name}")
        for item in section["changed"]:
            lines.append(f"~ {item['name']}")
            for field, change in item["fields"].items():
                lines.append(
                    f"    {field}: {_format_value(change['old'])} -> "
                    f"{_format_value(change['new'])}"
                )

    summary = []
    for label, key in sections:
        section = diff[key]
        summary.append(
            f"{label} +{len(section['added'])}/-{len(section['removed'])}"
            f"/~{len(section['changed'])}"
        )
    lines += ["", "## 汇总", "", "；".join(summary)]
    return "\n".join(lines)
