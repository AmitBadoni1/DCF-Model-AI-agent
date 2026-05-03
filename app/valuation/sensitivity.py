from __future__ import annotations

from dataclasses import replace

from app.assumptions.models import DcfAssumptions
from app.data.models import CompanyFinancials, TraceableValue
from app.valuation.terminal_value import gordon_growth_terminal_value


def value_per_share_for_rates(financials: CompanyFinancials, assumptions: DcfAssumptions, wacc: float, terminal_growth: float) -> float:
    last_revenue = financials.historical.revenue[-1]
    free_cash_flows: list[float] = []
    for growth in assumptions.revenue_growth_rates:
        revenue = last_revenue * (1.0 + growth.value)
        ebit = revenue * assumptions.ebit_margin.value
        nopat = ebit * (1.0 - assumptions.tax_rate.value)
        reinvestment = revenue * assumptions.reinvestment_rate.value
        free_cash_flows.append(nopat - reinvestment)
        last_revenue = revenue

    pv_fcf = sum(fcf / ((1.0 + wacc) ** i) for i, fcf in enumerate(free_cash_flows, start=1))
    terminal_value = gordon_growth_terminal_value(free_cash_flows[-1], wacc, terminal_growth)
    pv_terminal = terminal_value / ((1.0 + wacc) ** len(free_cash_flows))
    equity_value = pv_fcf + pv_terminal + financials.market_data.cash.value - financials.market_data.debt.value
    return equity_value / financials.market_data.shares_outstanding.value


def run_sensitivity(financials: CompanyFinancials, assumptions: DcfAssumptions) -> dict[str, dict[str, float]]:
    wacc_values = [assumptions.wacc.value + delta for delta in (-0.01, -0.005, 0.0, 0.005, 0.01)]
    tg_values = [assumptions.terminal_growth_rate.value + delta for delta in (-0.005, 0.0, 0.005)]
    matrix: dict[str, dict[str, float]] = {}

    for wacc in wacc_values:
        if wacc <= 0:
            continue
        row: dict[str, float] = {}
        for tg in tg_values:
            if tg < 0 or wacc <= tg:
                continue
            row[f"{tg:.2%}"] = round(value_per_share_for_rates(financials, assumptions, wacc, tg), 2)
        matrix[f"{wacc:.2%}"] = row

    return matrix

