"""`.eprj3` 工程解析结果的数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class PinInfo:
    number: str
    name: str
    net: str | None = None
    x: float | None = None
    y: float | None = None


@dataclass
class SchematicComponent:
    ref: str
    name: str
    symbol: str | None
    footprint: str | None
    supplier_part: str | None
    manufacturer: str | None
    manufacturer_part: str | None
    x: float
    y: float
    rotation: float
    pins: list[PinInfo] = field(default_factory=list)


@dataclass
class SchematicPage:
    name: str
    file: Path
    board: str | None = None
    components: list[SchematicComponent] = field(default_factory=list)
    nets: dict[str, list[str]] = field(default_factory=dict)
    wire_count: int = 0
    net_label_count: int = 0


@dataclass
class PadInfo:
    number: str
    x: float
    y: float
    width_mil: float
    height_mil: float
    net: str | None = None
    layer_id: int = 1
    shape: str | None = None
    through_hole: bool = False


@dataclass
class PcbComponent:
    ref: str
    name: str | None
    footprint: str | None
    x: float
    y: float
    rotation: float
    layer: str
    pad_count: int = 0
    pads: list[PadInfo] = field(default_factory=list)
    silk_segments: list[tuple[float, float, float, float]] = field(
        default_factory=list
    )


@dataclass
class ViaInfo:
    x: float
    y: float
    hole_mil: float
    diameter_mil: float
    net: str | None = None


@dataclass
class CopperPour:
    net: str
    layer_id: int
    polygon: list[tuple[float, float]]
    name: str = ""
    keep_island: bool = False


@dataclass
class TrackInfo:
    net: str | None
    layer_id: int
    width_mil: float
    start_x: float
    start_y: float
    end_x: float
    end_y: float


@dataclass
class Pcb:
    name: str
    file: Path
    board: str | None = None
    components: list[PcbComponent] = field(default_factory=list)
    vias: list[ViaInfo] = field(default_factory=list)
    tracks: list[TrackInfo] = field(default_factory=list)
    pours: list[CopperPour] = field(default_factory=list)
    pad_nets: dict[str, dict[str, str]] = field(default_factory=dict)
    tracks_by_net: dict[str, int] = field(default_factory=dict)
    track_count: int = 0
    via_count: int = 0
    net_count: int = 0
    outline_mm: tuple[float, float] | None = None
    outline_bbox_mil: tuple[float, float, float, float] | None = None


@dataclass
class Eprj3Project:
    index_file: Path
    name: str
    format: str
    boards: list[str] = field(default_factory=list)
    pages: list[SchematicPage] = field(default_factory=list)
    pcbs: list[Pcb] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
