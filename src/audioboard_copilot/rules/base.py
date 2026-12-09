"""规则结果的公共结构。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class RuleStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class RuleResult:
    rule_id: str
    title: str
    status: RuleStatus
    message: str
    evidence: tuple[str, ...] = field(default_factory=tuple)
