from __future__ import annotations

from app.assumptions.models import DcfAssumptions
from app.audit.models import AuditFinding
from app.data.models import CompanyFinancials


def assumption_rules(financials: CompanyFinancials, assumptions: DcfAssumptions) -> list[AuditFinding]:
    findings: list[AuditFinding] = []

    if assumptions.wacc.value <= assumptions.terminal_growth_rate.value:
        findings.append(AuditFinding("wacc", "WACC must exceed terminal growth.", "high"))

    if assumptions.terminal_growth_rate.value > 0.035:
        findings.append(AuditFinding("terminal_growth_rate", "Terminal growth exceeds 3.5%.", "high"))

    if not 0.10 <= assumptions.tax_rate.value <= 0.35:
        findings.append(AuditFinding("tax_rate", "Tax rate is outside 10%-35% range.", "medium"))

    if financials.market_data.shares_outstanding.value <= 0:
        findings.append(AuditFinding("shares_outstanding", "Shares outstanding must be greater than zero.", "high"))

    historical_growth = []
    revenues = financials.historical.revenue
    for previous, current in zip(revenues, revenues[1:]):
        if previous > 0:
            historical_growth.append(current / previous - 1.0)
    average_historical_growth = sum(historical_growth) / len(historical_growth) if historical_growth else 0.0
    first_growth = assumptions.revenue_growth_rates[0].value
    if first_growth > average_historical_growth + 0.05:
        findings.append(
            AuditFinding(
                "revenue_growth_rates",
                "First projected growth rate exceeds historical average by more than 500 bps.",
                "medium",
            )
        )

    margins = [ebit / revenue for ebit, revenue in zip(financials.historical.ebit, financials.historical.revenue) if revenue]
    if margins:
        if assumptions.ebit_margin.value > max(margins) + 0.05:
            findings.append(AuditFinding("ebit_margin", "EBIT margin exceeds historical maximum by more than 500 bps.", "medium"))

    return findings

