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
from .eda import EdaCliError, doctor, run_drc, run_drc_all
from .eprj3 import Eprj3Error, diff_projects, load_eprj3
from .fixplan import build_fix_plan
from .report import (
    render_bom_csv,
    render_bom_markdown,
    render_check,
    render_drc,
    render_drc_batch,
    render_inspect,
    render_project,
    render_project_check,
    render_project_check_html,
    render_project_check_sarif,
    render_project_diff,
)
from .rule_impact import build_rule_impact, render_rule_impact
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


def _parse_rule_filter(value: str | None) -> set[str]:
    if not value:
        return set()
    return {
        item.strip().upper() for item in value.split(",") if item.strip()
    }


def _filter_results(
    results: list, only: set[str], skip: set[str]
) -> list:
    if only:
        results = [
            result for result in results if result.rule_id.upper() in only
        ]
    if skip:
        results = [
            result for result in results if result.rule_id.upper() not in skip
        ]
    return results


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
    fix_plan = build_fix_plan(results)

    if as_json:
        counts = {status.value: 0 for status in RuleStatus}
        for result in results:
            counts[result.status.value] += 1
        payload = {
            "board": spec.board.name,
            "stage": spec.board.stage.value,
            "spec": str(spec_path),
            "summary": counts,
            "fix_plan": fix_plan,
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
        text = render_check(spec, results, spec_path, fix_plan)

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
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["md", "html", "sarif"]),
    default="md",
    show_default=True,
    help="报告格式：Markdown、自包含 HTML 或 SARIF",
)
@click.option("--rules", "only_rules", help="只跑指定规则，逗号分隔，如 P01,A01")
@click.option("--skip", "skip_rules", help="跳过指定规则，逗号分隔")
@OUT_OPTION
def check_project_cmd(
    project_path: Path,
    as_json: bool,
    fmt: str,
    only_rules: str | None,
    skip_rules: str | None,
    out: Path | None,
) -> None:
    """对 `.eprj3` 工程跑工程级规则；存在 FAIL 时退出码为 1。"""
    if as_json and fmt != "md":
        raise click.UsageError("--json 不能与 --format html/sarif 同时使用")
    project = _load_project(project_path)
    results = run_project_rules(project)
    results = _filter_results(
        results,
        _parse_rule_filter(only_rules),
        _parse_rule_filter(skip_rules),
    )
    if not results:
        raise click.UsageError("规则筛选后没有可执行规则")
    fix_plan = build_fix_plan(results)

    if as_json:
        counts = {status.value: 0 for status in RuleStatus}
        for result in results:
            counts[result.status.value] += 1
        payload = {
            "project": project.name,
            "index": str(project.index_file),
            "summary": counts,
            "fix_plan": fix_plan,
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
    elif fmt == "html":
        text = render_project_check_html(project, results, fix_plan)
    elif fmt == "sarif":
        text = render_project_check_sarif(project, results)
    else:
        text = render_project_check(project, results, fix_plan)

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
@click.option(
    "--rules",
    "with_rules",
    is_flag=True,
    help="同时运行规则，输出新增 FAIL / 已修复 / 仍失败",
)
@OUT_OPTION
def project_diff_cmd(
    old_project: Path,
    new_project: Path,
    as_json: bool,
    with_rules: bool,
    out: Path | None,
) -> None:
    """比较两份 `.eprj3` 工程：器件、网络、PCB 统计与规则影响。"""
    old = _load_project(old_project)
    new = _load_project(new_project)
    diff = diff_projects(old, new)
    impact = (
        build_rule_impact(run_project_rules(old), run_project_rules(new))
        if with_rules
        else None
    )
    if as_json:
        payload = _jsonable(diff)
        if impact is not None:
            payload["rule_impact"] = impact
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        text = render_project_diff(diff)
        if impact is not None:
            text += "\n" + render_rule_impact(impact)
    _emit(text, out)


@main.command(name="drc")
@click.argument("project_path", type=PROJECT_ARG)
@click.option("--all-boards", is_flag=True, help="检查工程内全部板子")
@click.option("--json", "as_json", is_flag=True, help="以 JSON 输出")
@OUT_OPTION
def drc_cmd(
    project_path: Path, all_boards: bool, as_json: bool, out: Path | None
) -> None:
    """调用嘉立创 EDA CLI 打开工程并运行 DRC；存在违规时退出码为 1。"""
    project = _load_project(project_path)
    if all_boards:
        try:
            results = run_drc_all(project.index_file)
        except EdaCliError as exc:
            raise click.ClickException(str(exc)) from exc
        if as_json:
            payload = {
                "project": project.name,
                "results": [
                    {
                        "board": result.board,
                        "pcb": result.pcb,
                        "passed": result.passed,
                        "details": result.details,
                    }
                    for result in results
                ],
            }
            text = json.dumps(payload, ensure_ascii=False, indent=2)
        else:
            text = render_drc_batch(project.name, results)
        _emit(text, out)
        if any(not result.passed for result in results):
            raise click.exceptions.Exit(1)
        return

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


@main.command(name="selfcheck")
@click.option(
    "--fixtures",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=Path("fixtures"),
    show_default=True,
    help="fixtures 目录",
)
@click.option("--with-eda", is_flag=True, help="额外跑真实 DRC（需要本机 EDA）")
@OUT_OPTION
def selfcheck_cmd(fixtures: Path, with_eda: bool, out: Path | None) -> None:
    """对内置案例跑一遍完整自检，适合评委和 CI。"""
    checks: list[tuple[str, str, str]] = []

    def run_check(name: str, func) -> None:
        try:
            checks.append((name, "PASS", str(func())))
        except Exception as exc:  # 自检要收集失败而不是中断
            checks.append((name, "FAIL", f"{type(exc).__name__}: {exc}"))

    spec_dir = fixtures / "specs"
    project_dir = fixtures / "eprj3" / "555呼吸灯板"

    def check_case(name: str) -> str:
        spec = load_spec(spec_dir / f"{name}.yaml")
        results = run_all_rules(spec)
        failures = [result.rule_id for result in results if result.status is RuleStatus.FAIL]
        if failures:
            raise AssertionError(f"FAIL 规则: {', '.join(failures)}")
        return f"{len(results)} 条规则通过"

    def check_invalid() -> str:
        spec = load_spec(spec_dir / "case1_invalid_level.yaml")
        results = run_all_rules(spec)
        failures = [result.rule_id for result in results if result.status is RuleStatus.FAIL]
        if not failures:
            raise AssertionError("预期 FAIL 没有出现")
        return f"预期 FAIL: {', '.join(failures)}"

    def check_project() -> str:
        project = load_eprj3(project_dir)
        if len(project.pages) != 1 or len(project.pcbs) != 1:
            raise AssertionError("工程结构不符合预期")
        return (
            f"{len(project.pages[0].components)} 器件 / "
            f"{len(project.pages[0].nets)} 网络 / {len(project.pcbs)} PCB"
        )

    def check_project_rules() -> str:
        project = load_eprj3(project_dir)
        results = run_project_rules(project)
        failures = [result.rule_id for result in results if result.status is RuleStatus.FAIL]
        if failures:
            raise AssertionError(f"FAIL 规则: {', '.join(failures)}")
        return f"{len(results)} 条工程规则通过"

    def check_bom() -> str:
        project = load_eprj3(project_dir)
        lines = build_bom(project)
        if not lines:
            raise AssertionError("BOM 为空")
        return f"{len(lines)} 行 BOM"

    def check_project_diff() -> str:
        project = load_eprj3(project_dir)
        diff = diff_projects(project, project)
        if diff.has_changes:
            raise AssertionError("同一工程不应有差异")
        return "同一工程无差异"

    def check_html() -> str:
        project = load_eprj3(project_dir)
        results = run_project_rules(project)
        text = render_project_check_html(
            project, results, build_fix_plan(results)
        )
        if "<!DOCTYPE html>" not in text:
            raise AssertionError("HTML 报告不完整")
        return "HTML 报告可生成"

    def check_sarif() -> str:
        project = load_eprj3(project_dir)
        payload = json.loads(
            render_project_check_sarif(project, run_project_rules(project))
        )
        if payload.get("version") != "2.1.0":
            raise AssertionError("SARIF 版本不正确")
        return "SARIF 2.1.0 可生成"

    def check_spec_diff() -> str:
        diff = diff_specs(
            load_spec(spec_dir / "case2_measurement.yaml"),
            load_spec(spec_dir / "case3_measurement_swap.yaml"),
        )
        if not diff:
            raise AssertionError("case2 -> case3 应有差异")
        return "有差异"

    run_check("spec:check:case1", lambda: check_case("case1_validation"))
    run_check("spec:check:case2", lambda: check_case("case2_measurement"))
    run_check("spec:check:case3", lambda: check_case("case3_measurement_swap"))
    run_check("spec:check:invalid", check_invalid)
    run_check("spec:diff", check_spec_diff)
    run_check("project:parse", check_project)
    run_check("project:rules", check_project_rules)
    run_check("project:bom", check_bom)
    run_check("project:diff", check_project_diff)
    run_check("report:html", check_html)
    run_check("report:sarif", check_sarif)

    if with_eda:
        def check_eda() -> str:
            result = run_drc(load_eprj3(project_dir).index_file)
            if not result.passed:
                raise AssertionError(f"DRC 违规 {len(result.details)} 项")
            return f"DRC PASS（{result.board} / {result.pcb}）"

        run_check("eda:drc", check_eda)

    failed = sum(1 for _, status, _ in checks if status == "FAIL")
    lines = [
        "# 自检报告",
        "",
        "| 检查 | 结果 | 说明 |",
        "|---|---|---|",
    ]
    for name, status, detail in checks:
        lines.append(f"| {name} | {status} | {detail} |")
    lines += [
        "",
        f"结论：{'全部通过' if not failed else f'{failed} 项失败'}",
    ]
    _emit("\n".join(lines), out)
    if failed:
        raise click.exceptions.Exit(1)


@main.command(name="mcp")
def mcp_cmd() -> None:
    """启动最小 MCP stdio 服务，供 AI Agent 调用工程检查工具。"""
    from .mcp_server import serve

    serve()
