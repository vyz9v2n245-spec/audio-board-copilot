"""板级需求（spec v0.1）的 pydantic 模型。

设计原则：
- 不写死任何具体器件型号，part / params 由用户填写；
- 结构字段严格校验（extra="forbid"），避免 spec 里出现拼写错误却被静默忽略；
- 规则级问题（如电源轨不存在、IO 电平不匹配）不在 schema 层拦截，交给 rules 输出 FAIL。
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SpecModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BoardStage(str, Enum):
    VALIDATION = "validation"
    MEASUREMENT = "measurement"
    FINAL = "final"


class Role(str, Enum):
    MCU = "mcu"
    DAC = "dac"
    ADC = "adc"
    CODEC = "codec"
    AMP = "amp"
    MIC = "mic"
    PREAMP = "preamp"
    LDO = "ldo"
    CLOCK = "clock"
    CONNECTOR = "connector"
    OTHER = "other"


class ConnectionType(str, Enum):
    I2S = "i2s"
    I2C = "i2c"
    SPI = "spi"
    USB = "usb"
    ANALOG = "analog"
    POWER = "power"
    OTHER = "other"


#: 有源器件：要求声明去耦电容
ACTIVE_ROLES = {
    Role.MCU,
    Role.DAC,
    Role.ADC,
    Role.CODEC,
    Role.AMP,
    Role.MIC,
    Role.PREAMP,
    Role.CLOCK,
}

STAGE_LABELS = {
    BoardStage.VALIDATION: "验证阶段",
    BoardStage.MEASUREMENT: "测量阶段",
    BoardStage.FINAL: "定型阶段",
}


class BoardInfo(SpecModel):
    name: str
    revision: str = "A"
    stage: BoardStage
    description: str = ""


class PowerInput(SpecModel):
    name: str
    voltage_v: float = Field(gt=0)
    max_current_a: float | None = Field(default=None, gt=0)
    notes: str = ""


class PowerRail(SpecModel):
    name: str
    voltage_v: float = Field(gt=0)
    max_current_a: float | None = Field(default=None, gt=0)
    source: str | None = None
    notes: str = ""


class Endpoint(SpecModel):
    ref: str
    pin: str | None = None


class Connection(SpecModel):
    net: str
    type: ConnectionType
    voltage_v: float | None = Field(default=None, gt=0)
    endpoints: list[Endpoint] = Field(min_length=1)
    notes: str = ""


class Component(SpecModel):
    ref: str
    role: Role
    part: str
    package: str | None = None
    supply_rails: list[str] = Field(default_factory=list)
    supply_range_v: tuple[float, float] | None = None
    io_voltage_v: float | None = Field(default=None, gt=0)
    current_a: float | None = Field(default=None, ge=0)
    decoupling: list[str] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)

    @field_validator("ref")
    @classmethod
    def _ref_not_empty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("ref 不能为空")
        return value

    @field_validator("supply_range_v")
    @classmethod
    def _range_valid(cls, value: tuple[float, float] | None) -> tuple[float, float] | None:
        if value is None:
            return value
        low, high = value
        if low <= 0 or high <= 0 or low > high:
            raise ValueError("supply_range_v 必须是 [最小电压, 最大电压]，且为正数")
        return value


class Power(SpecModel):
    inputs: list[PowerInput] = Field(default_factory=list)
    rails: list[PowerRail] = Field(default_factory=list)


class BoardSpec(SpecModel):
    schema_version: Literal["0.1"] = "0.1"
    board: BoardInfo
    power: Power = Field(default_factory=Power)
    components: list[Component] = Field(min_length=1)
    connections: list[Connection] = Field(default_factory=list)

    @model_validator(mode="after")
    def _refs_unique(self) -> "BoardSpec":
        refs = [component.ref for component in self.components]
        duplicates = sorted({ref for ref in refs if refs.count(ref) > 1})
        if duplicates:
            raise ValueError(f"器件 ref 重复: {', '.join(duplicates)}")
        return self

    def component(self, ref: str) -> Component | None:
        for component in self.components:
            if component.ref == ref:
                return component
        return None

    @property
    def power_net_names(self) -> set[str]:
        return {item.name for item in self.power.inputs} | {
            rail.name for rail in self.power.rails
        }

    @property
    def rail_voltages(self) -> dict[str, float]:
        return {item.name: item.voltage_v for item in self.power.inputs} | {
            rail.name: rail.voltage_v for rail in self.power.rails
        }
