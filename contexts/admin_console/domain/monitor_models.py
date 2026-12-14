"""Value objects for FR-035 system monitoring (admin-owned)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class HealthCheck:
    name: str
    status: str  # "ok" | "error" | "missing"
    detail: str


@dataclass(frozen=True)
class TokenUsageRow:
    model: str
    date: str
    prompt_tokens: int
    completion_tokens: int
    call_count: int
