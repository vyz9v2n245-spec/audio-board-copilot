"""从 `.eprj3` 工程汇总 BOM。"""

from __future__ import annotations

from dataclasses import dataclass, field

from .eprj3 import Eprj3Project


@dataclass
class BomLine:
    comment: str
    designators: list[str] = field(default_factory=list)
    footprint: str = ""
    supplier_part: str = ""
    manufacturer: str = ""
    manufacturer_part: str = ""

    @property
    def quantity(self) -> int:
        return len(self.designators)


def _natural_ref_key(ref: str) -> tuple[str, int, str]:
    prefix = ref.rstrip("0123456789")
    number = ref[len(prefix) :]
    return prefix, int(number) if number.isdigit() else 0, ref


def build_bom(project: Eprj3Project) -> list[BomLine]:
    groups: dict[tuple[str, str, str, str, str], BomLine] = {}
    for page in project.pages:
        for component in page.components:
            key = (
                component.name,
                component.supplier_part or "",
                component.footprint or "",
                component.manufacturer or "",
                component.manufacturer_part or "",
            )
            line = groups.get(key)
            if line is None:
                line = BomLine(
                    comment=component.name,
                    footprint=component.footprint or "",
                    supplier_part=component.supplier_part or "",
                    manufacturer=component.manufacturer or "",
                    manufacturer_part=component.manufacturer_part or "",
                )
                groups[key] = line
            line.designators.append(component.ref)

    lines = list(groups.values())
    for line in lines:
        line.designators.sort(key=_natural_ref_key)
    lines.sort(key=lambda line: _natural_ref_key(line.designators[0]))
    return lines
