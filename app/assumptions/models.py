from __future__ import annotations

from dataclasses import dataclass

from app.data.models import TraceableValue


@dataclass(frozen=True)
class WaccInputs:
    risk_free_rate: TraceableValue
    equity_risk_premium: TraceableValue
    beta: TraceableValue
    pre_tax_cost_of_debt: TraceableValue
    tax_rate: TraceableValue
    equity_weight: TraceableValue
    debt_weight: TraceableValue


@dataclass(frozen=True)
class DcfAssumptions:
    revenue_growth_rates: list[TraceableValue]
    ebit_margin: TraceableValue
    tax_rate: TraceableValue
    reinvestment_rate: TraceableValue
    terminal_growth_rate: TraceableValue
    wacc_inputs: WaccInputs
    wacc: TraceableValue
    canonical_policy: dict
