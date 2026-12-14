"""两份 `.eprj3` 工程的差异：器件、网络、PCB 概况。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .model import Eprj3Project, PcbComponent, SchematicComponent


@dataclass
class FieldChange:
    field: str
    old: Any
    new: Any


@dataclass
class ComponentChange:
    ref: str
    fields: list[FieldChange] = field(default_factory=list)


@dataclass
class NetChange:
    net: str
    added_pins: list[str] = field(default_factory=list)
    removed_pins: list[str] = field(default_factory=list)


@dataclass
class TrackWidthChange:
    net: str
    old_widths: list[float] = field(default_factory=list)
    new_widths: list[float] = field(default_factory=list)


@dataclass
class ProjectDiff:
    old_name: str
    new_name: str
    components_added: list[str] = field(default_factory=list)
    components_removed: list[str] = field(default_factory=list)
    components_changed: list[ComponentChange] = field(default_factory=list)
    nets_added: list[str] = field(default_factory=list)
    nets_removed: list[str] = field(default_factory=list)
    nets_changed: list[NetChange] = field(default_factory=list)
    pcb_components_added: list[str] = field(default_factory=list)
    pcb_components_removed: list[str] = field(default_factory=list)
    pcb_components_changed: list[ComponentChange] = field(default_factory=list)
    track_count: tuple[int, int] = (0, 0)
    via_count: tuple[int, int] = (0, 0)
    track_width_changes: list[TrackWidthChange] = field(default_factory=list)
    outline_mm: tuple[tuple[float, float] | None, tuple[float, float] | None] = (
        None,
        None,
    )

    @property
    def has_changes(self) -> bool:
        return bool(
            self.components_added
            or self.components_removed
            or self.components_changed
            or self.nets_added
            or self.nets_removed
            or self.nets_changed
            or self.pcb_components_added
            or self.pcb_components_removed
            or self.pcb_components_changed
            or self.track_count[0] != self.track_count[1]
            or self.via_count[0] != self.via_count[1]
            or self.track_width_changes
            or self.outline_mm[0] != self.outline_mm[1]
        )


def _collect_components(project: Eprj3Project) -> dict[str, SchematicComponent]:
    result: dict[str, SchematicComponent] = {}
    for page in project.pages:
        for component in page.components:
            result[component.ref] = component
    return result


def _collect_nets(project: Eprj3Project) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {}
    for page in project.pages:
        for net, pins in page.nets.items():
            result.setdefault(net, set()).update(pins)
    return result


def _collect_pcb_components(project: Eprj3Project) -> dict[str, PcbComponent]:
    result: dict[str, PcbComponent] = {}
    for pcb in project.pcbs:
        for component in pcb.components:
            result[component.ref] = component
    return result


def _normalize(value: Any) -> str:
    return "" if value is None else str(value)


def _diff_component_fields(
    old: SchematicComponent | PcbComponent,
    new: SchematicComponent | PcbComponent,
    fields: tuple[str, ...],
) -> ComponentChange | None:
    changes = []
    for field_name in fields:
        old_value = _normalize(getattr(old, field_name))
        new_value = _normalize(getattr(new, field_name))
        if old_value != new_value:
            changes.append(FieldChange(field_name, old_value, new_value))
    if not changes:
        return None
    return ComponentChange(getattr(new, "ref", ""), changes)


def _compare_components(
    old_components: dict[str, SchematicComponent],
    new_components: dict[str, SchematicComponent],
    fields: tuple[str, ...],
) -> tuple[list[str], list[str], list[ComponentChange]]:
    added = sorted(set(new_components) - set(old_components))
    removed = sorted(set(old_components) - set(new_components))
    changed: list[ComponentChange] = []
    for ref in sorted(set(old_components) & set(new_components)):
        change = _diff_component_fields(old_components[ref], new_components[ref], fields)
        if change:
            changed.append(change)
    return added, removed, changed


def _compare_pcb_components(
    old_components: dict[str, PcbComponent],
    new_components: dict[str, PcbComponent],
) -> tuple[list[str], list[str], list[ComponentChange]]:
    added = sorted(set(new_components) - set(old_components))
    removed = sorted(set(old_components) - set(new_components))
    changed: list[ComponentChange] = []
    for ref in sorted(set(old_components) & set(new_components)):
        change = _diff_component_fields(
            old_components[ref], new_components[ref], ("footprint", "layer")
        )
        if change:
            changed.append(change)
    return added, removed, changed


def _compare_nets(
    old_nets: dict[str, set[str]], new_nets: dict[str, set[str]]
) -> tuple[list[str], list[str], list[NetChange]]:
    added = sorted(set(new_nets) - set(old_nets))
    removed = sorted(set(old_nets) - set(new_nets))
    changed: list[NetChange] = []
    for net in sorted(set(old_nets) & set(new_nets)):
        added_pins = sorted(new_nets[net] - old_nets[net])
        removed_pins = sorted(old_nets[net] - new_nets[net])
        if added_pins or removed_pins:
            changed.append(NetChange(net, added_pins, removed_pins))
    return added, removed, changed


def _collect_track_widths(project: Eprj3Project) -> dict[str, list[float]]:
    widths: dict[str, set[float]] = {}
    for pcb in project.pcbs:
        for track in pcb.tracks:
            net = track.net or ""
            widths.setdefault(net, set()).add(round(track.width_mil, 3))
    return {net: sorted(values) for net, values in widths.items()}


def _compare_track_widths(
    old: dict[str, list[float]], new: dict[str, list[float]]
) -> list[TrackWidthChange]:
    changes: list[TrackWidthChange] = []
    for net in sorted(set(old) & set(new)):
        if old[net] != new[net]:
            changes.append(
                TrackWidthChange(net=net, old_widths=old[net], new_widths=new[net])
            )
    return changes


def diff_projects(old: Eprj3Project, new: Eprj3Project) -> ProjectDiff:
    old_components = _collect_components(old)
    new_components = _collect_components(new)
    components_added, components_removed, components_changed = _compare_components(
        old_components,
        new_components,
        ("name", "supplier_part", "footprint", "manufacturer_part"),
    )

    old_nets = _collect_nets(old)
    new_nets = _collect_nets(new)
    nets_added, nets_removed, nets_changed = _compare_nets(old_nets, new_nets)

    old_pcb = _collect_pcb_components(old)
    new_pcb = _collect_pcb_components(new)
    pcb_added, pcb_removed, pcb_changed = _compare_pcb_components(old_pcb, new_pcb)

    old_tracks = sum(pcb.track_count for pcb in old.pcbs)
    new_tracks = sum(pcb.track_count for pcb in new.pcbs)
    old_vias = sum(pcb.via_count for pcb in old.pcbs)
    new_vias = sum(pcb.via_count for pcb in new.pcbs)
    old_outline = old.pcbs[0].outline_mm if old.pcbs else None
    new_outline = new.pcbs[0].outline_mm if new.pcbs else None

    return ProjectDiff(
        old_name=old.name,
        new_name=new.name,
        components_added=components_added,
        components_removed=components_removed,
        components_changed=components_changed,
        nets_added=nets_added,
        nets_removed=nets_removed,
        nets_changed=nets_changed,
        pcb_components_added=pcb_added,
        pcb_components_removed=pcb_removed,
        pcb_components_changed=pcb_changed,
        track_count=(old_tracks, new_tracks),
        via_count=(old_vias, new_vias),
        track_width_changes=_compare_track_widths(
            _collect_track_widths(old), _collect_track_widths(new)
        ),
        outline_mm=(old_outline, new_outline),
    )
