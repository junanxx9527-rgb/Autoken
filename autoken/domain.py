from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Resource:
    id: str
    name: str
    provider: str
    model: str
    capability: int
    remaining_units: int
    reserve_units: int
    trust_level: str
    source_type: str
    enabled: bool = True

    @property
    def spendable_units(self) -> int:
        return max(0, self.remaining_units - self.reserve_units)


@dataclass(frozen=True)
class Task:
    id: str
    direction: str
    title: str
    summary: str
    estimated_units: int
    min_capability: int
    value_score: int
    feedback_score: int
    reuse_score: int
    risk_score: int
    external_action_required: bool = False
    priority: int = 3
    stage: str = "preparation"
    success_evidence: str = ""
    depends_on: str = ""
    blocked_reason: str = ""
    status: str = "candidate"
    attempts: int = 0
    max_attempts: int = 3
    last_error: str = ""

    @property
    def priority_score(self) -> float:
        return round(
            self.value_score * 0.40
            + self.feedback_score * 0.30
            + self.reuse_score * 0.20
            - self.risk_score * 0.10,
            3,
        )


@dataclass(frozen=True)
class ExecutionResult:
    artifact_path: str
    units_used: int
    summary: str


@dataclass(frozen=True)
class EvaluationResult:
    passed: bool
    score: float
    notes: str
