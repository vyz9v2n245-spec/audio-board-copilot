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
    Eprj3Project,
    Pcb,
    PcbComponent,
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

    components: list[PcbComponent] = []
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
    all_nets = {
        net
        for pads in pad_nets.values()
        for net in pads.values()
    } | set(tracks_by_net)

    outline_mm: tuple[float, float] | None = None
    for record in records:
        if record.type != "POLY" or not record.body:
            continue
        if record.body.get("layerId") != 11:
            continue
        path_data = record.body.get("path")
        if isinstance(path_data, list) and path_data and path_data[0] == "R":
            width_mil = float(path_data[3])
            height_mil = float(path_data[4])
            outline_mm = (
                round(width_mil / MIL_PER_MM, 2),
                round(height_mil / MIL_PER_MM, 2),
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

    return Pcb(
        name=pcb_name,
        file=path,
        board=board,
        components=components,
        vias=vias,
        tracks=tracks,
        pad_nets=dict(pad_nets),
        tracks_by_net=dict(sorted(tracks_by_net.items())),
        track_count=track_count,
        via_count=via_count,
        net_count=len(all_nets),
        outline_mm=outline_mm,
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
