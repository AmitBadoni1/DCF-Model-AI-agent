from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


Severity = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class AuditFinding:
    field: str
    message: str
    severity: Severity


@dataclass(frozen=True)
class AuditReport:
    status: Literal["passed", "passed_with_warnings", "failed"]
    findings: list[AuditFinding]
    traceability_score: float

