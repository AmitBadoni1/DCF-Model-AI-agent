from __future__ import annotations

from app.assumptions.models import DcfAssumptions
from app.audit.validator import validate_assumptions
from app.data.models import CompanyFinancials, SourceReference, TraceableValue
from app.valuation.models import DcfProjectionRow, DcfResult
from app.valuation.sensitivity import run_sensitivity
from app.valuation.terminal_value import gordon_growth_terminal_value


def run_dcf(
    financials: CompanyFinancials,
    assumptions: DcfAssumptions,
    include_sensitivity: bool = True,
) -> DcfResult:
    audit_report = validate_assumptions(financials, assumptions)
    last_revenue = financials.historical.revenue[-1]
    table: list[DcfProjectionRow] = []

    for index, growth in enumerate(assumptions.revenue_growth_rates, start=1):
        revenue = last_revenue * (1.0 + growth.value)
        ebit = revenue * assumptions.ebit_margin.value
        nopat = ebit * (1.0 - assumptions.tax_rate.value)
        reinvestment = revenue * assumptions.reinvestment_rate.value
        free_cash_flow = nopat - reinvestment
        discount_factor = 1.0 / ((1.0 + assumptions.wacc.value) ** index)
        present_value_fcf = free_cash_flow * discount_factor

        table.append(
            DcfProjectionRow(
                year=financials.historical.years[-1] + index,
                revenue=revenue,
                revenue_growth=growth.value,
                ebit_margin=assumptions.ebit_margin.value,
                ebit=ebit,
                tax_rate=assumptions.tax_rate.value,
                nopat=nopat,
                reinvestment_rate=assumptions.reinvestment_rate.value,
                reinvestment=reinvestment,
                free_cash_flow=free_cash_flow,
                discount_factor=discount_factor,
                present_value_fcf=present_value_fcf,
            )
        )
        last_revenue = revenue

    terminal_value = gordon_growth_terminal_value(
        table[-1].free_cash_flow,
        assumptions.wacc.value,
        assumptions.terminal_growth_rate.value,
    )
    present_value_terminal = terminal_value / ((1.0 + assumptions.wacc.value) ** len(table))
    enterprise_value = sum(row.present_value_fcf for row in table) + present_value_terminal
    equity_value = enterprise_value + financials.market_data.cash.value - financials.market_data.debt.value
    value_per_share = equity_value / financials.market_data.shares_outstanding.value

    calc_source = SourceReference(
        source_id="deterministic-dcf-engine",
        source_type="calculation",
        name="Pure Python DCF engine",
    )

    sensitivity = run_sensitivity(financials, assumptions) if include_sensitivity else {}

    return DcfResult(
        enterprise_value=TraceableValue("enterprise_value", enterprise_value, financials.currency, calc_source, "sum_pv_fcf_plus_pv_terminal", "Calculated by deterministic DCF engine.", "high"),
        equity_value=TraceableValue("equity_value", equity_value, financials.currency, calc_source, "enterprise_value_plus_cash_minus_debt", "Calculated by deterministic DCF engine.", "high"),
        value_per_share=TraceableValue("value_per_share", value_per_share, f"{financials.currency}/share", calc_source, "equity_value_divided_by_shares", "Calculated by deterministic DCF engine.", "high"),
        terminal_value=TraceableValue("terminal_value", terminal_value, financials.currency, calc_source, "gordon_growth", "Calculated by deterministic terminal value formula.", "high"),
        present_value_terminal_value=TraceableValue("present_value_terminal_value", present_value_terminal, financials.currency, calc_source, "discounted_terminal_value", "Terminal value discounted at WACC.", "high"),
        projection_table=table,
        assumptions=assumptions,
        audit_report=audit_report,
        sensitivity=sensitivity,
        financials=financials,
    )
