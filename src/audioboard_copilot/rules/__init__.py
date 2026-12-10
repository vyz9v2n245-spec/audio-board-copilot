"""规则引擎：spec 级与 `.eprj3` 工程级检查规则。"""

from .base import RuleResult, RuleStatus
from .basic import RULES, run_all_rules
from .project import PROJECT_RULES, run_project_rules

__all__ = [
    "PROJECT_RULES",
    "RULES",
    "RuleResult",
    "RuleStatus",
    "run_all_rules",
    "run_project_rules",
]
