"""Value objects for FR-034 system configuration center (admin-owned)."""

from dataclasses import dataclass
from typing import Literal

ConfigValueType = Literal["int", "float", "str"]


@dataclass(frozen=True)
class ConfigItem:
    """A single editable configuration item (whitelisted, non-sensitive)."""

    key: str
    value: str
    value_type: ConfigValueType
    group: str
    description: str
    minimum: float | None = None
    maximum: float | None = None
    options: tuple[str, ...] = ()


@dataclass(frozen=True)
class ConfigAuditRecord:
    """An audit entry for a configuration change."""

    config_key: str
    old_value: str | None
    new_value: str
    operator: str
    changed_at: str
