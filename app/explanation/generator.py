from __future__ import annotations

from app.explanation.citations import citation_label
from app.valuation.models import DcfResult


def generate_explanation(result: DcfResult) -> str:
    assumptions = result.assumptions
    warnings = "; ".join(f.message for f in result.audit_report.findings) or "No audit warnings."
    return (
        f"The deterministic DCF engine estimates intrinsic value at "
        f"{result.value_per_share.value:,.2f} {result.value_per_share.unit}. "
        f"Enterprise value is {result.enterprise_value.value:,.0f} {result.enterprise_value.unit}, "
        f"and equity value is {result.equity_value.value:,.0f} {result.equity_value.unit}. "
        f"The model uses a WACC of {assumptions.wacc.value:.2%}, terminal growth of "
        f"{assumptions.terminal_growth_rate.value:.2%}, EBIT margin of "
        f"{assumptions.ebit_margin.value:.2%}, and reinvestment rate of "
        f"{assumptions.reinvestment_rate.value:.2%}. "
        f"WACC source: {citation_label(assumptions.wacc.source)}. "
        f"Terminal growth source: {citation_label(assumptions.terminal_growth_rate.source)}. "
        f"Audit status: {result.audit_report.status}. {warnings}"
    )

