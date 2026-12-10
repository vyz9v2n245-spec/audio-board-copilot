"""BOM 的 CSV / Markdown 渲染。"""

from __future__ import annotations

import csv
import io

from ..bom import BomLine

CSV_HEADER = [
    "Comment",
    "Designator",
    "Footprint",
    "LCSC Part #",
    "Manufacturer",
    "Manufacturer Part",
    "Quantity",
]


def _cell(value: str) -> str:
    return value.replace("|", "\\|")


def render_bom_csv(lines: list[BomLine]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for line in lines:
        writer.writerow(
            [
                line.comment,
                ",".join(line.designators),
                line.footprint,
                line.supplier_part,
                line.manufacturer,
                line.manufacturer_part,
                line.quantity,
            ]
        )
    return buffer.getvalue().rstrip("\n")


def render_bom_markdown(lines: list[BomLine]) -> str:
    output = [
        "| Comment | Designator | Footprint | LCSC Part # | Manufacturer | Quantity |",
        "|---|---|---|---|---|---|",
    ]
    for line in lines:
        output.append(
            f"| {_cell(line.comment)} | {_cell(','.join(line.designators))} | "
            f"{_cell(line.footprint)} | {_cell(line.supplier_part)} | "
            f"{_cell(line.manufacturer)} | {line.quantity} |"
        )
    return "\n".join(output)
