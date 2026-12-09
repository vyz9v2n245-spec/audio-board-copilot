"""spec 层：YAML/JSON 板级需求的模型与加载。"""

from .loader import SpecError, load_spec
from .model import (
    ACTIVE_ROLES,
    STAGE_LABELS,
    BoardInfo,
    BoardSpec,
    BoardStage,
    Component,
    Connection,
    ConnectionType,
    Endpoint,
    Power,
    PowerInput,
    PowerRail,
    Role,
)

__all__ = [
    "ACTIVE_ROLES",
    "STAGE_LABELS",
    "BoardInfo",
    "BoardSpec",
    "BoardStage",
    "Component",
    "Connection",
    "ConnectionType",
    "Endpoint",
    "Power",
    "PowerInput",
    "PowerRail",
    "Role",
    "SpecError",
    "load_spec",
]
