"""报告层：Markdown 摘要与检查报告。"""

from .eprj3 import render_project
from .markdown import file_sha256, render_check, render_inspect

__all__ = ["file_sha256", "render_check", "render_inspect", "render_project"]
