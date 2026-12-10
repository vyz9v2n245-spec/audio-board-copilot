"""SARIF 2.1.0 输出，便于 GitHub Code Scanning / CI 消费。"""

from __future__ import annotations

import json

from .. import __version__
from ..eprj3 import Eprj3Project
from ..rules import RuleResult, RuleStatus

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"


def render_project_check_sarif(
    project: Eprj3Project, results: list[RuleResult]
) -> str:
    rules: list[dict[str, object]] = []
    seen: set[str] = set()
    for result in results:
        if result.rule_id in seen:
            continue
        seen.add(result.rule_id)
        rules.append(
            {
                "id": result.rule_id,
                "name": result.title,
                "shortDescription": {"text": result.title},
                "help": {"text": result.message},
                "defaultConfiguration": {"level": "error"},
            }
        )

    sarif_results: list[dict[str, object]] = []
    for result in results:
        if result.status is RuleStatus.PASS:
            continue
        text = result.message
        if result.evidence:
            text += "\n" + "\n".join(f"- {item}" for item in result.evidence[:10])
        sarif_results.append(
            {
                "ruleId": result.rule_id,
                "level": (
                    "error" if result.status is RuleStatus.FAIL else "warning"
                ),
                "message": {"text": text},
                "properties": {
                    "status": result.status.value,
                    "evidence": list(result.evidence),
                },
            }
        )

    payload = {
        "$schema": SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "AudioBoard Copilot",
                        "version": __version__,
                        "rules": rules,
                    }
                },
                "results": sarif_results,
                "invocations": [
                    {
                        "executionSuccessful": not any(
                            result.status is RuleStatus.FAIL
                            for result in results
                        )
                    }
                ],
                "properties": {
                    "project": project.name,
                    "index": str(project.index_file),
                },
            }
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
