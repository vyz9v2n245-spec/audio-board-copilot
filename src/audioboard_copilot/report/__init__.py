"""报告层：Markdown 摘要与检查报告。"""

from .bom import render_bom_csv, render_bom_markdown
from .eprj3 import (
    render_drc,
    render_drc_batch,
    render_project,
    render_project_check,
    render_project_diff,
)
from .html import render_project_check_html
from .markdown import file_sha256, render_check, render_inspect
from .sarif import render_project_check_sarif

__all__ = [
    "file_sha256",
    "render_bom_csv",
    "render_bom_markdown",
    "render_check",
    "render_drc",
    "render_drc_batch",
    "render_inspect",
    "render_project",
    "render_project_check",
    "render_project_check_html",
    "render_project_check_sarif",
    "render_project_diff",
]
