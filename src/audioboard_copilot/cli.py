"""命令行入口：inspect / check / diff / project。"""

from __future__ import annotations

import json
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import Any

import click

from . import __version__
from .bom import build_bom
from .diff import diff_specs, render_diff_text
from .eda import EdaCliError, doctor, run_drc
from .eprj3 import Eprj3Error, diff_projects, load_eprj3
from .report import (
    render_bom_csv,
    render_bom_markdown,
    render_check,
    render_drc,
    render_inspect,
    render_project,
    render_project_check,
    render_project_diff,
)
from .rules import RuleStatus, run_all_rules, run_project_rules
from .spec import BoardSpec, SpecError, load_spec

SPEC_ARG = click.Path(exists=True, dir_okay=False, path_type=Path)
PROJECT_ARG = click.Path(exists=True, path_type=Path)
OUT_OPTION = click.option(
    "--out",
    type=click.Path(dir_okay=False, path_type=Path),
    help="写入文件而不是只打印到终端",
)


def _load(path: Path) -> BoardSpec:
    try:
        return load_spec(path)
    except SpecError as exc:
        raise click.ClickException(str(exc)) from exc


def _load_project(path: Path):
    try:
        return load_eprj3(path)
    except Eprj3Error as exc:
        raise click.ClickException(str(exc)) from exc


def _jsonable(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: _jsonable(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _emit(text: str, out: Path | None) -> None:
    if out is None:
        click.echo(text)
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n", encoding="utf-8")
    click.echo(f"已写入: {out}")


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="audio-board-copilot")
def main() -> None:
    """AudioBoard Copilot：音频测量/声卡板 spec 检查工具。"""


@main.command(name="inspect")
@click.argument("spec_path", type=SPEC_ARG)
@click.option("--json", "as_json", is_flag=True, help="以 JSON 输出")
@OUT_OPTION
def inspect_cmd(spec_path: Path, as_json: bool, out: Path | None) -> None:
    """解析 spec，输出板级摘要（器件、电源、接口）。"""
    spec = _load(spec_path)
    if as_json:
        text = json.dumps(
            spec.model_dump(mode="json", exclude_none=True),
            ensure_ascii=False,
            indent=2,
        )
    else:
        text = render_inspect(spec, spec_path)
    _emit(text, out)


@main.command(name="check")
@click.argument("spec_path", type=SPEC_ARG)
@click.option("--json", "as_json", is_flag=True, help="以 JSON 输出")
@OUT_OPTION
def check_cmd(spec_path: Path, as_json: bool, out: Path | None) -> None:
    """运行 spec 级规则；存在 FAIL 时退出码为 1。"""
    spec = _load(spec_path)
    results = run_all_rules(spec)

    if as_json:
        counts = {status.value: 0 for status in RuleStatus}
        for result in results:
            counts[result.status.value] += 1
        payload = {
            "board": spec.board.name,
            "stage": spec.board.stage.value,
            "spec": str(spec_path),
            "summary": counts,
            "results": [
                {
                    "rule_id": result.rule_id,
                    "title": result.title,
                    "status": result.status.value,
                    "message": result.message,
                    "evidence": list(result.evidence),
                }
                for result in results
            ],
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        text = render_check(spec, results, spec_path)

    _emit(text, out)

    if any(result.status is RuleStatus.FAIL for result in results):
        raise click.exceptions.Exit(1)


@main.command(name="diff")
@click.argument("old_spec", type=SPEC_ARG)
@click.argument("new_spec", type=SPEC_ARG)
@click.option("--json", "as_json", is_flag=True, help="以 JSON 输出")
@OUT_OPTION
def diff_cmd(old_spec: Path, new_spec: Path, as_json: bool, out: Path | None) -> None:
    """比较两份 spec：器件、电源轨、接口的增删改。"""
    old = _load(old_spec)
    new = _load(new_spec)
    diff = diff_specs(old, new)

    if as_json:
        text = json.dumps(diff, ensure_ascii=False, indent=2)
    else:
        text = render_diff_text(diff)
    _emit(text, out)


@main.command(name="project")
@click.argument("project_path", type=PROJECT_ARG)
@click.option("--json", "as_json", is_flag=True, help="以 JSON 输出")
@OUT_OPTION
def project_cmd(project_path: Path, as_json: bool, out: Path | None) -> None:
    """解析嘉立创 EDA `.eprj3` 工程，输出器件、网络与 PCB 摘要。"""
    project = _load_project(project_path)
    if as_json:
        text = json.dumps(_jsonable(project), ensure_ascii=False, indent=2)
    else:
        text = render_project(project)
    _emit(text, out)


@main.command(name="check-project")
@click.argument("project_path", type=PROJECT_ARG)
@click.option("--json", "as_json", is_flag=True, help="以 JSON 输出")
@OUT_OPTION
def check_project_cmd(project_path: Path, as_json: bool, out: Path | None) -> None:
    """对 `.eprj3` 工程跑工程级规则；存在 FAIL 时退出码为 1。"""
    project = _load_project(project_path)
    results = run_project_rules(project)

    if as_json:
        counts = {status.value: 0 for status in RuleStatus}
        for result in results:
            counts[result.status.value] += 1
        payload = {
            "project": project.name,
            "index": str(project.index_file),
            "summary": counts,
            "results": [
                {
                    "rule_id": result.rule_id,
                    "title": result.title,
                    "status": result.status.value,
                    "message": result.message,
                    "evidence": list(result.evidence),
                }
                for result in results
            ],
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        text = render_project_check(project, results)

    _emit(text, out)

    if any(result.status is RuleStatus.FAIL for result in results):
        raise click.exceptions.Exit(1)


@main.command(name="bom")
@click.argument("project_path", type=PROJECT_ARG)
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["csv", "md"]),
    default="csv",
    show_default=True,
    help="输出格式",
)
@OUT_OPTION
def bom_cmd(project_path: Path, fmt: str, out: Path | None) -> None:
    """从 `.eprj3` 工程汇总 BOM，输出 CSV 或 Markdown。"""
    project = _load_project(project_path)
    lines = build_bom(project)
    text = render_bom_csv(lines) if fmt == "csv" else render_bom_markdown(lines)
    _emit(text, out)


@main.command(name="project-diff")
@click.argument("old_project", type=PROJECT_ARG)
@click.argument("new_project", type=PROJECT_ARG)
@click.option("--json", "as_json", is_flag=True, help="以 JSON 输出")
@OUT_OPTION
def project_diff_cmd(
    old_project: Path, new_project: Path, as_json: bool, out: Path | None
) -> None:
    """比较两份 `.eprj3` 工程：器件、网络与 PCB 统计。"""
    old = _load_project(old_project)
    new = _load_project(new_project)
    diff = diff_projects(old, new)
    if as_json:
        text = json.dumps(_jsonable(diff), ensure_ascii=False, indent=2)
    else:
        text = render_project_diff(diff)
    _emit(text, out)


@main.command(name="drc")
@click.argument("project_path", type=PROJECT_ARG)
@click.option("--json", "as_json", is_flag=True, help="以 JSON 输出")
@OUT_OPTION
def drc_cmd(project_path: Path, as_json: bool, out: Path | None) -> None:
    """调用嘉立创 EDA CLI 打开工程并运行 DRC；存在违规时退出码为 1。"""
    project = _load_project(project_path)
    try:
        result = run_drc(project.index_file)
    except EdaCliError as exc:
        raise click.ClickException(str(exc)) from exc

    if as_json:
        payload = {
            "project": project.name,
            "board": result.board,
            "pcb": result.pcb,
            "passed": result.passed,
            "details": result.details,
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        text = render_drc(project.name, result)

    _emit(text, out)

    if not result.passed:
        raise click.exceptions.Exit(1)


@main.command(name="eda-doctor")
def eda_doctor_cmd() -> None:
    """检查本机嘉立创 EDA CLI 是否可用以及编辑器连接状态。"""
    try:
        info = doctor()
    except EdaCliError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps(info, ensure_ascii=False, indent=2))
