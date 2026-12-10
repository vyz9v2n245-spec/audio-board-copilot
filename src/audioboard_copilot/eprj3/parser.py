"""`.eprj3` 文件夹工程解析器。

解析范围（v0.1）：
- 工程索引：板子、原理图页、PCB 列表；
- 原理图：器件、引脚、网络（按导线端点与网络标签匹配）；
- PCB：器件、焊盘网络、走线数量、过孔数量、板框尺寸。

不做：库文件语法全量校验、面板、装配变量、3D 模型。
"""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .model import (
    CopperPour,
    Eprj3Project,
    Pcb,
    PcbComponent,
    PadInfo,
    PinInfo,
    SchematicComponent,
    SchematicPage,
    TrackInfo,
    ViaInfo,
)
from .records import Record, read_records

MIL_PER_MM = 39.37007874015748
COORD_DIGITS = 2


class Eprj3Error(Exception):
    """工程无法解析时抛出，携带可直接展示给用户的信息。"""


def _resolve_index(path: Path) -> Path:
    if path.is_file():
        if path.suffix.lower() != ".eprj3":
            raise Eprj3Error(f"不是 .eprj3 工程索引文件: {path}")
        return path
    if not path.is_dir():
        raise Eprj3Error(f"工程路径不存在: {path}")

    candidates = sorted(path.glob("*.eprj3"))
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise Eprj3Error(f"目录内没有 .eprj3 索引文件: {path}")
    for candidate in candidates:
        if candidate.stem == path.name:
            return candidate
    return candidates[0]


def _split_sections(records: list[Record]) -> list[list[Record]]:
    """一个源文件里嵌了多个 DOCHEAD 文档（主图页 + 库符号/封装），按 DOCHEAD 分段。"""
    sections: list[list[Record]] = []
    current: list[Record] = []
    for record in records:
        if record.type == "DOCHEAD":
            if current:
                sections.append(current)
            current = [record]
        else:
            current.append(record)
    if current:
        sections.append(current)
    return sections


def _main_section(sections: list[list[Record]], doc_type: str) -> list[Record]:
    for section in sections:
        if section and section[0].type == "DOCHEAD":
            if section[0].body.get("docType") == doc_type:
                return section
    if not sections:
        return []
    return max(
        sections,
        key=lambda section: sum(1 for record in section if record.type == "COMPONENT"),
    )


def _attrs_by_parent(records: list[Record]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = defaultdict(dict)
    for record in records:
        if record.type != "ATTR":
            continue
        parent = record.body.get("parentId")
        key = record.body.get("key")
        value = record.body.get("value")
        if parent and key and value is not None:
            result[str(parent)][str(key)] = value
    return result


def _meta_library(sections: list[list[Record]]) -> dict[str, dict[str, Any]]:
    """把 DEVICE / FOOTPRINT 文档的 DOCHEAD uuid（工程内 uuid）映射到 META。

    META 的 source 形如 `原始uuid|库uuid`；两种 uuid 都登记，便于按器件或封装查名称。
    """
    result: dict[str, dict[str, Any]] = {}
    for section in sections:
        if not section or section[0].type != "DOCHEAD":
            continue
        meta = next(
            (record.body for record in section if record.type == "META" and record.body),
            None,
        )
        if meta is None:
            continue
        doc_uuid = section[0].body.get("uuid")
        if doc_uuid:
            result[str(doc_uuid)] = meta
        source = meta.get("source")
        if source and "|" in str(source):
            result.setdefault(str(source).split("|", 1)[0], meta)
    return result


def _json_name(value: Any) -> str | None:
    if isinstance(value, dict):
        return value.get("name")
    if isinstance(value, str) and value.strip().startswith("{"):
        try:
            data = json.loads(value)
        except json.JSONDecodeError:
            return None
        if isinstance(data, dict):
            return data.get("name")
    return None


def _pin_definitions(sections: list[list[Record]]) -> dict[str, list[dict[str, Any]]]:
    pins: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen: set[tuple[str, str, float, float]] = set()
    for section in sections:
        attrs = _attrs_by_parent(section)
        for record in section:
            if record.type != "PIN":
                continue
            part_id = record.body.get("partId")
            if not part_id:
                continue
            pin_attrs = attrs.get(record.id, {})
            number = pin_attrs.get("Pin Number")
            name = pin_attrs.get("Pin Name")
            if number is None:
                continue
            x = float(record.body.get("x") or 0)
            y = float(record.body.get("y") or 0)
            key = (str(part_id), str(number), x, y)
            if key in seen:
                continue
            seen.add(key)
            pins[str(part_id)].append(
                {
                    "number": str(number),
                    "name": str(name if name is not None else number),
                    "x": x,
                    "y": y,
                }
            )
    return pins


def _transform(x: float, y: float, rotation: float, mirror: bool) -> tuple[float, float]:
    if mirror:
        x = -x
    if not rotation:
        return x, y
    radians = math.radians(rotation)
    cos_v = math.cos(radians)
    sin_v = math.sin(radians)
    return x * cos_v - y * sin_v, x * sin_v + y * cos_v


def _coord_key(x: float, y: float) -> tuple[float, float]:
    return round(x, COORD_DIGITS), round(y, COORD_DIGITS)


def _arc_segments(
    start: tuple[float, float],
    end: tuple[float, float],
    angle_deg: float,
    steps: int = 8,
) -> list[tuple[float, float, float, float]]:
    """把一段圆弧近似成折线，供丝印与焊盘的相交检查使用。"""
    chord = math.dist(start, end)
    if chord == 0 or angle_deg == 0:
        return []
    radians = math.radians(abs(angle_deg))
    if radians >= math.pi:
        radius = chord / 2
        offset = 0.0
    else:
        radius = chord / (2 * math.sin(radians / 2))
        offset = radius * math.cos(radians / 2)
    mid_x = (start[0] + end[0]) / 2
    mid_y = (start[1] + end[1]) / 2
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    sign = 1 if angle_deg > 0 else -1
    center_x = mid_x - dy / chord * offset * sign
    center_y = mid_y + dx / chord * offset * sign
    theta_start = math.atan2(start[1] - center_y, start[0] - center_x)

    points = [start]
    for step in range(1, steps):
        theta = theta_start + math.radians(angle_deg) * step / steps
        points.append(
            (
                center_x + radius * math.cos(theta),
                center_y + radius * math.sin(theta),
            )
        )
    points.append(end)
    return [
        (points[index][0], points[index][1], points[index + 1][0], points[index + 1][1])
        for index in range(len(points) - 1)
    ]


def _silk_segments_from_path(path: Any) -> list[tuple[float, float, float, float]]:
    """把封装 POLY.path 转成线段。

    支持三种写法：
    - `[x, y, "L", x2, y2, ...]` 折线；
    - `[x, y, "ARC", angle, x2, y2]` 圆弧；
    - `["CIRCLE", cx, cy, r]` 圆形标记。
    """
    if not isinstance(path, list) or not path:
        return []
    if path[0] == "CIRCLE" and len(path) >= 4:
        center_x, center_y, radius = (
            float(path[1]),
            float(path[2]),
            float(path[3]),
        )
        points = [
            (
                center_x + radius * math.cos(2 * math.pi * index / 16),
                center_y + radius * math.sin(2 * math.pi * index / 16),
            )
            for index in range(16)
        ]
        return [
            (
                points[index][0],
                points[index][1],
                points[(index + 1) % 16][0],
                points[(index + 1) % 16][1],
            )
            for index in range(16)
        ]
    if len(path) < 4 or not isinstance(path[0], (int, float)):
        return []

    segments: list[tuple[float, float, float, float]] = []
    current = (float(path[0]), float(path[1]))
    index = 2
    while index < len(path):
        token = path[index]
        if token == "L":
            index += 1
            while (
                index + 1 < len(path)
                and isinstance(path[index], (int, float))
                and isinstance(path[index + 1], (int, float))
            ):
                nxt = (float(path[index]), float(path[index + 1]))
                segments.append((current[0], current[1], nxt[0], nxt[1]))
                current = nxt
                index += 2
        elif token == "ARC":
            if index + 3 >= len(path):
                break
            angle = float(path[index + 1])
            nxt = (float(path[index + 2]), float(path[index + 3]))
            segments.extend(_arc_segments(current, nxt, angle))
            current = nxt
            index += 4
        else:
            index += 1
    return segments


def _polygon_points(path: Any) -> list[tuple[float, float]]:
    """把一条 POUR/POLY 的单多边形路径转成点列（用于包围盒/相交检查）。"""
    if not isinstance(path, list) or not path:
        return []
    if path[0] == "R" and len(path) >= 5:
        x, y, width, height = (float(value) for value in path[1:5])
        return [(x, y), (x + width, y), (x + width, y + height), (x, y + height)]
    if path[0] == "CIRCLE" and len(path) >= 4:
        center_x, center_y, radius = (float(value) for value in path[1:4])
        return [
            (center_x - radius, center_y - radius),
            (center_x + radius, center_y - radius),
            (center_x + radius, center_y + radius),
            (center_x - radius, center_y + radius),
        ]
    if not isinstance(path[0], (int, float)):
        return []

    points = [(float(path[0]), float(path[1]))]
    index = 2
    while index < len(path):
        token = path[index]
        if token == "L":
            index += 1
            while (
                index + 1 < len(path)
                and isinstance(path[index], (int, float))
                and isinstance(path[index + 1], (int, float))
            ):
                points.append((float(path[index]), float(path[index + 1])))
                index += 2
        elif token in ("ARC", "CARC"):
            if index + 3 >= len(path):
                break
            points.append((float(path[index + 2]), float(path[index + 3])))
            index += 4
        elif token == "C":
            index += 1
            while (
                index + 1 < len(path)
                and isinstance(path[index], (int, float))
                and isinstance(path[index + 1], (int, float))
            ):
                points.append((float(path[index]), float(path[index + 1])))
                index += 2
        else:
            index += 1
    return points


def _first_polygon_points(path: Any) -> list[tuple[float, float]]:
    """POUR 的 path 是复杂多边形，首个子路径是外轮廓。"""
    if not isinstance(path, list) or not path:
        return []
    if isinstance(path[0], list):
        return _polygon_points(path[0])
    return _polygon_points(path)


def _parse_schematic_page(
    path: Path, page_name: str, board: str | None = None
) -> SchematicPage:
    all_records = read_records(path)
    sections = _split_sections(all_records)
    records = _main_section(sections, "SCH_PAGE")
    attrs = _attrs_by_parent(records)
    library = _meta_library(sections)
    pin_defs = _pin_definitions(sections)

    components: list[SchematicComponent] = []
    for record in records:
        if record.type != "COMPONENT" or not record.body:
            continue
        own_attrs = attrs.get(record.id, {})
        ref = own_attrs.get("Designator")
        if not ref or str(ref).endswith("?"):
            continue

        part_id = record.body.get("partId")
        device_uuid = own_attrs.get("Device")
        device_meta = library.get(str(device_uuid), {}) if device_uuid else {}
        device_attrs = device_meta.get("attributes") or {}
        symbol_name = str(part_id).rsplit(".", 1)[0] if part_id else None
        name = (
            device_meta.get("title")
            or _json_name(record.body.get("attrs", {}).get("DeviceName"))
            or own_attrs.get("Name")
            or symbol_name
            or str(ref)
        )
        footprint_uuid = device_attrs.get("Footprint") or own_attrs.get("Footprint")
        footprint = (
            _json_name(device_attrs.get("FootprintName"))
            or library.get(str(footprint_uuid), {}).get("title")
            or (str(footprint_uuid) if footprint_uuid else None)
        )

        x = float(record.body.get("x") or 0)
        y = float(record.body.get("y") or 0)
        rotation = float(record.body.get("rotation") or 0)
        mirror = bool(record.body.get("isMirror"))

        pins: list[PinInfo] = []
        for pin_def in pin_defs.get(str(part_id), []):
            local_x, local_y = _transform(
                float(pin_def["x"]), float(pin_def["y"]), rotation, mirror
            )
            pins.append(
                PinInfo(
                    number=str(pin_def["number"]),
                    name=str(pin_def["name"]),
                    x=round(x + local_x, 3),
                    y=round(y + local_y, 3),
                )
            )

        components.append(
            SchematicComponent(
                ref=str(ref),
                name=str(name),
                symbol=symbol_name,
                footprint=str(footprint) if footprint else None,
                supplier_part=(
                    str(device_attrs.get("Supplier Part"))
                    if device_attrs.get("Supplier Part")
                    else None
                ),
                manufacturer=(
                    str(device_attrs.get("Manufacturer"))
                    if device_attrs.get("Manufacturer")
                    else None
                ),
                manufacturer_part=(
                    str(device_attrs.get("Manufacturer Part"))
                    if device_attrs.get("Manufacturer Part")
                    else None
                ),
                x=x,
                y=y,
                rotation=rotation,
                pins=pins,
            )
        )

    # 引脚坐标 -> 引脚，用于导线端点匹配
    pin_by_coord: dict[tuple[float, float], list[PinInfo]] = defaultdict(list)
    pin_ref: dict[int, str] = {}
    for component in components:
        for pin in component.pins:
            pin_ref[id(pin)] = component.ref
            if pin.x is not None and pin.y is not None:
                pin_by_coord[_coord_key(pin.x, pin.y)].append(pin)

    lines_by_group: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for record in records:
        if record.type != "LINE" or not record.body:
            continue
        group = record.body.get("lineGroup")
        if not group:
            continue
        lines_by_group[str(group)].append(
            (
                float(record.body.get("startX") or 0),
                float(record.body.get("startY") or 0),
            )
        )
        lines_by_group[str(group)].append(
            (
                float(record.body.get("endX") or 0),
                float(record.body.get("endY") or 0),
            )
        )

    net_members: dict[str, set[str]] = defaultdict(set)
    net_label_count = 0
    for record in records:
        if record.type != "ATTR" or not record.body:
            continue
        if record.body.get("key") != "NET":
            continue
        net = record.body.get("value")
        if not net:
            continue
        net_label_count += 1
        parent = record.body.get("parentId")
        points: list[tuple[float, float]] = []
        if parent:
            points.extend(lines_by_group.get(str(parent), []))
        x = record.body.get("x")
        y = record.body.get("y")
        if x is not None and y is not None:
            points.append((float(x), float(y)))

        for point in points:
            for pin in pin_by_coord.get(_coord_key(point[0], point[1]), []):
                if pin.net is None:
                    pin.net = str(net)
                net_members[str(net)].add(
                    f"{pin_ref[id(pin)]}.{pin.number} {pin.name}"
                )

    nets = {
        net: sorted(members)
        for net, members in sorted(net_members.items())
        if members
    }
    # 把网络名写回引脚，便于 UI/JSON 展示
    for component in components:
        for pin in component.pins:
            if pin.net:
                pin.net = str(pin.net)

    return SchematicPage(
        name=page_name,
        file=path,
        board=board,
        components=components,
        nets=nets,
        wire_count=len(lines_by_group),
        net_label_count=net_label_count,
    )


def _parse_pcb(path: Path, pcb_name: str, board: str | None = None) -> Pcb:
    all_records = read_records(path)
    sections = _split_sections(all_records)
    records = _main_section(sections, "PCB")
    attrs = _attrs_by_parent(records)
    library = _meta_library(sections)
    sections_by_uuid = {
        str(section[0].body.get("uuid")): section
        for section in sections
        if section and section[0].type == "DOCHEAD"
    }

    components: list[PcbComponent] = []
    component_by_ref: dict[str, PcbComponent] = {}
    component_footprints: dict[str, str] = {}
    component_id_to_ref: dict[str, str] = {}
    for record in records:
        if record.type != "COMPONENT" or not record.body:
            continue
        own_attrs = attrs.get(record.id, {})
        ref = own_attrs.get("Designator")
        if not ref:
            continue
        body_attrs = record.body.get("attrs") or {}
        device_uuid = own_attrs.get("Device")
        footprint_uuid = own_attrs.get("Footprint")
        name = (
            _json_name(body_attrs.get("DeviceName"))
            or library.get(str(device_uuid), {}).get("title")
            or str(device_uuid or "")
        )
        footprint = (
            library.get(str(footprint_uuid), {}).get("title")
            or _json_name(body_attrs.get("FootprintName"))
            or (str(footprint_uuid) if footprint_uuid else None)
        )
        rotation = record.body.get("angle")
        if rotation is None:
            rotation = record.body.get("rotation") or 0
        layer_id = record.body.get("layerId")
        layer = {1: "TOP", 2: "BOTTOM", 11: "OUTLINE"}.get(layer_id, f"L{layer_id}")

        components.append(
            PcbComponent(
                ref=str(ref),
                name=str(name) if name else None,
                footprint=str(footprint) if footprint else None,
                x=float(record.body.get("x") or 0),
                y=float(record.body.get("y") or 0),
                rotation=float(rotation or 0),
                layer=layer,
                pad_count=len(record.body.get("pinSwapInfo") or {}),
            )
        )
        component_by_ref[str(ref)] = components[-1]
        component_footprints[str(ref)] = str(footprint_uuid or "")
        component_id_to_ref[record.id] = str(ref)

    pad_nets: dict[str, dict[str, str]] = defaultdict(dict)
    for record in records:
        if record.type != "PAD_NET" or not record.body:
            continue
        try:
            parts = json.loads(record.id)
        except json.JSONDecodeError:
            continue
        if not isinstance(parts, list) or len(parts) < 3 or parts[0] != "PAD_NET":
            continue
        ref = component_id_to_ref.get(str(parts[1]))
        net = record.body.get("padNet")
        if ref and net:
            pad_nets[ref][str(parts[2])] = str(net)

    # 把封装文档里的 PAD / 丝印按器件位置/角度变换到板坐标
    for ref, component in component_by_ref.items():
        footprint_uuid = component_footprints.get(ref, "")
        pads: list[PadInfo] = []
        silk_segments: list[tuple[float, float, float, float]] = []
        for record in sections_by_uuid.get(footprint_uuid, []):
            if record.type == "POLY" and record.body.get("layerId") in (3, 4):
                for x1, y1, x2, y2 in _silk_segments_from_path(record.body.get("path")):
                    dx1, dy1 = _transform(x1, y1, component.rotation, False)
                    dx2, dy2 = _transform(x2, y2, component.rotation, False)
                    silk_segments.append(
                        (
                            component.x + dx1,
                            component.y + dy1,
                            component.x + dx2,
                            component.y + dy2,
                        )
                    )
            if record.type == "RECT" and record.body.get("layerId") in (3, 4):
                corners = [
                    (record.body.get("dotX1"), record.body.get("dotY1")),
                    (record.body.get("dotX2"), record.body.get("dotY1")),
                    (record.body.get("dotX2"), record.body.get("dotY2")),
                    (record.body.get("dotX1"), record.body.get("dotY2")),
                ]
                transformed = []
                for corner_x, corner_y in corners:
                    dx, dy = _transform(
                        float(corner_x or 0),
                        float(corner_y or 0),
                        component.rotation,
                        False,
                    )
                    transformed.append((component.x + dx, component.y + dy))
                for index in range(4):
                    silk_segments.append(
                        (
                            transformed[index][0],
                            transformed[index][1],
                            transformed[(index + 1) % 4][0],
                            transformed[(index + 1) % 4][1],
                        )
                    )
            if record.type != "PAD" or not record.body:
                continue
            body = record.body
            pad_shape = body.get("defaultPad") or {}
            width_mil = float(pad_shape.get("width") or 0)
            height_mil = float(pad_shape.get("height") or 0)
            path_data = pad_shape.get("path")
            if (width_mil <= 0 or height_mil <= 0) and isinstance(path_data, list):
                numbers = [
                    value for value in path_data if isinstance(value, (int, float))
                ]
                if len(numbers) >= 4:
                    xs = numbers[0::2]
                    ys = numbers[1::2]
                    width_mil = max(xs) - min(xs)
                    height_mil = max(ys) - min(ys)
            radius = pad_shape.get("radius")
            if (width_mil <= 0 or height_mil <= 0) and radius:
                width_mil = float(radius) * 2
                height_mil = float(radius) * 2
            local_x = float(body.get("centerX") or 0)
            local_y = float(body.get("centerY") or 0)
            dx, dy = _transform(local_x, local_y, component.rotation, False)
            hole = body.get("hole") or {}
            through_hole = bool(
                float(hole.get("width") or 0) > 0 or float(hole.get("height") or 0) > 0
            )
            number = str(body.get("num") or "")
            pads.append(
                PadInfo(
                    number=number,
                    x=round(component.x + dx, 3),
                    y=round(component.y + dy, 3),
                    width_mil=width_mil,
                    height_mil=height_mil,
                    net=pad_nets.get(ref, {}).get(number),
                    layer_id=int(body.get("layerId") or 1),
                    shape=pad_shape.get("padType"),
                    through_hole=through_hole,
                )
            )
        component.pads = pads
        component.silk_segments = silk_segments
        if pads:
            component.pad_count = len(pads)

    tracks_by_net: Counter[str] = Counter()
    track_count = 0
    tracks: list[TrackInfo] = []
    for record in records:
        if record.type != "LINE" or not record.body:
            continue
        net = record.body.get("netName")
        if record.body.get("layerId") in (1, 2) and net:
            track_count += 1
            tracks_by_net[str(net)] += 1
            tracks.append(
                TrackInfo(
                    net=str(net),
                    layer_id=int(record.body.get("layerId")),
                    width_mil=float(record.body.get("width") or 0),
                    start_x=float(record.body.get("startX") or 0),
                    start_y=float(record.body.get("startY") or 0),
                    end_x=float(record.body.get("endX") or 0),
                    end_y=float(record.body.get("endY") or 0),
                )
            )

    via_count = sum(1 for record in records if record.type == "VIA")
    vias: list[ViaInfo] = []
    for record in records:
        if record.type != "VIA" or not record.body:
            continue
        vias.append(
            ViaInfo(
                x=float(record.body.get("centerX") or 0),
                y=float(record.body.get("centerY") or 0),
                hole_mil=float(record.body.get("holeDiameter") or 0),
                diameter_mil=float(record.body.get("viaDiameter") or 0),
                net=str(record.body.get("netName") or "") or None,
            )
        )
    pours: list[CopperPour] = []
    for record in records:
        if record.type != "POUR" or not record.body:
            continue
        body = record.body
        polygon = _first_polygon_points(body.get("path"))
        if len(polygon) < 3:
            continue
        pours.append(
            CopperPour(
                net=str(body.get("netName") or ""),
                layer_id=int(body.get("layerId") or 1),
                polygon=polygon,
                name=str(body.get("name") or ""),
                keep_island=bool(body.get("keepIsland")),
            )
        )

    all_nets = {
        net
        for pads in pad_nets.values()
        for net in pads.values()
    } | set(tracks_by_net) | {pour.net for pour in pours if pour.net}

    outline_mm: tuple[float, float] | None = None
    outline_bbox_mil: tuple[float, float, float, float] | None = None
    for record in records:
        if record.type != "POLY" or not record.body:
            continue
        if record.body.get("layerId") != 11:
            continue
        path_data = record.body.get("path")
        if isinstance(path_data, list) and path_data and path_data[0] == "R":
            x = float(path_data[1])
            y = float(path_data[2])
            width_mil = float(path_data[3])
            height_mil = float(path_data[4])
            outline_mm = (
                round(width_mil / MIL_PER_MM, 2),
                round(height_mil / MIL_PER_MM, 2),
            )
            outline_bbox_mil = (
                min(x, x + width_mil),
                min(y - height_mil, y),
                max(x, x + width_mil),
                max(y - height_mil, y),
            )
            break

    if outline_mm is None:
        xs: list[float] = []
        ys: list[float] = []
        for record in records:
            if record.type != "POLY" or not record.body:
                continue
            if record.body.get("layerId") != 11:
                continue
            path_data = record.body.get("path")
            if isinstance(path_data, list) and len(path_data) >= 2:
                numbers = [value for value in path_data if isinstance(value, (int, float))]
                xs.extend(numbers[0::2])
                ys.extend(numbers[1::2])
        if xs and ys:
            outline_mm = (
                round((max(xs) - min(xs)) / MIL_PER_MM, 2),
                round((max(ys) - min(ys)) / MIL_PER_MM, 2),
            )
            outline_bbox_mil = (min(xs), min(ys), max(xs), max(ys))

    return Pcb(
        name=pcb_name,
        file=path,
        board=board,
        components=components,
        vias=vias,
        tracks=tracks,
        pours=pours,
        pad_nets=dict(pad_nets),
        tracks_by_net=dict(sorted(tracks_by_net.items())),
        track_count=track_count,
        via_count=via_count,
        net_count=len(all_nets),
        outline_mm=outline_mm,
        outline_bbox_mil=outline_bbox_mil,
    )


def load_eprj3(path: Path) -> Eprj3Project:
    index_file = _resolve_index(path)
    try:
        data = json.loads(index_file.read_text(encoding="utf-8"))
    except OSError as exc:
        raise Eprj3Error(f"无法读取工程索引: {index_file} ({exc})") from exc
    except json.JSONDecodeError as exc:
        raise Eprj3Error(f"工程索引不是合法 JSON: {index_file}\n  {exc}") from exc

    profile = data.get("profile") or {}
    warnings: list[str] = []

    board_titles = {
        str(uuid): str(board.get("title") or board.get("name") or uuid)
        for uuid, board in (profile.get("boards") or {}).items()
    }
    boards = list(board_titles.values())

    pages: list[SchematicPage] = []
    schematics = profile.get("schematics") or {}
    sheets = list((profile.get("sheets") or {}).values())
    for schematic_uuid, schematic in schematics.items():
        schematic_name = schematic.get("name")
        schematic_sheets = [
            sheet
            for sheet in sheets
            if str(sheet.get("schematic_uuid")) == str(schematic_uuid)
        ]
        schematic_sheets.sort(key=lambda sheet: sheet.get("zIndex") or 0)
        for sheet in schematic_sheets:
            sheet_title = str(sheet.get("title") or sheet.get("name") or "P1")
            page_file = (
                index_file.parent / "sch" / str(schematic_name) / f"{sheet_title}.esch2"
            )
            if not page_file.is_file():
                warnings.append(f"原理图页文件不存在: {page_file}")
                continue
            board_title = board_titles.get(str(schematic.get("board")))
            pages.append(
                _parse_schematic_page(page_file, sheet_title, board_title)
            )

    pcbs: list[Pcb] = []
    for pcb_uuid, pcb in (profile.get("pcbs") or {}).items():
        pcb_title = str(pcb.get("title") or pcb.get("name") or pcb_uuid)
        pcb_file = index_file.parent / "pcb" / f"{pcb_title}.epcb2"
        if not pcb_file.is_file():
            warnings.append(f"PCB 文件不存在: {pcb_file}")
            continue
        board_title = board_titles.get(str(pcb.get("board")))
        pcbs.append(_parse_pcb(pcb_file, pcb_title, board_title))

    return Eprj3Project(
        index_file=index_file,
        name=str(data.get("name") or index_file.stem),
        format=str(data.get("format") or ""),
        boards=boards,
        pages=pages,
        pcbs=pcbs,
        warnings=warnings,
    )
