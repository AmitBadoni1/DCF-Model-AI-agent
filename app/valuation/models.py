from __future__ import annotations

from dataclasses import dataclass

from app.assumptions.models import DcfAssumptions
from app.audit.models import AuditReport
from app.data.models import CompanyFinancials, TraceableValue


@dataclass(frozen=True)
class DcfProjectionRow:
    year: int
    revenue: float
    revenue_growth: float
    ebit_margin: float
    ebit: float
    tax_rate: float
    nopat: float
    reinvestment_rate: float
    reinvestment: float
    free_cash_flow: float
    discount_factor: float
    present_value_fcf: float


@dataclass(frozen=True)
class DcfResult:
    enterprise_value: TraceableValue
    equity_value: TraceableValue
    value_per_share: TraceableValue
    terminal_value: TraceableValue
    present_value_terminal_value: TraceableValue
    projection_table: list[DcfProjectionRow]
    assumptions: DcfAssumptions
    audit_report: AuditReport
    sensitivity: dict[str, dict[str, float]]
    financials: CompanyFinancials
