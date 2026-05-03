from __future__ import annotations

from app.assumptions.constraints import (
    bounded_margin,
    bounded_reinvestment_rate,
    bounded_tax_rate,
    bounded_terminal_growth,
)
from app.assumptions.canonical import canonicalize_assumption_intent
from app.assumptions.models import DcfAssumptions, WaccInputs
from app.assumptions.revenue import build_revenue_growth
from app.data.fred import fetch_10y_treasury_rate
from app.data.ken_french import fetch_market_risk_premium
from app.data.models import CompanyFinancials, SourceReference, TraceableValue
from app.valuation.wacc import calculate_wacc


def _cagr(values: list[float]) -> float:
    if len(values) < 2 or values[0] <= 0:
        return 0.03
    years = len(values) - 1
    return (values[-1] / values[0]) ** (1.0 / years) - 1.0


def generate_assumptions(
    financials: CompanyFinancials,
    projection_years: int = 5,
    style: str = "base",
    notes: str = "",
) -> DcfAssumptions:
    source = SourceReference(
        source_id="rules-historical-assumptions",
        source_type="calculation",
        name="Historical financial anchoring rules",
    )
    macro = SourceReference(
        source_id="configured-macro-assumptions",
        source_type="configuration",
        name="Configured macro assumptions",
    )
    risk_free_rate = fetch_10y_treasury_rate()
    market_risk_premium = fetch_market_risk_premium()

    canonical_policy = canonicalize_assumption_intent(notes, style)
    revenue_cagr = _cagr(financials.historical.revenue)

    terminal_growth = bounded_terminal_growth(0.025 + (canonical_policy.terminal_growth_policy_bps / 10_000), risk_free_rate.value)
    revenue_build = build_revenue_growth(
        financials=financials,
        projection_years=projection_years,
        historical_cagr=revenue_cagr,
        terminal_growth=terminal_growth,
        canonical_policy=canonical_policy.to_dict(),
    )
    growth_rates = []
    for index in range(projection_years):
        growth = revenue_build.year_growth_rates[index]
        growth_rates.append(
            TraceableValue(
                name=f"revenue_growth_year_{index + 1}",
                value=growth,
                unit="ratio",
                source=source,
                method="deterministic_revenue_build_industry_segments_events",
                reasoning=(
                    revenue_build.reasoning_by_year[index]
                ),
                confidence="medium",
            )
        )

    margins = [ebit / revenue for ebit, revenue in zip(financials.historical.ebit, financials.historical.revenue) if revenue]
    historical_margin = sum(margins[-3:]) / min(3, len(margins)) if margins else 0.15
    margin = bounded_margin(historical_margin, min(margins or [0.0]), max(margins or [0.3]))

    latest_revenue = financials.historical.revenue[-1]
    latest_fcf = financials.historical.free_cash_flow[-1]
    latest_ebit = financials.historical.ebit[-1]
    implied_reinvestment = max(0.0, latest_ebit * (1.0 - 0.21) - latest_fcf) / latest_revenue
    tax_rate = bounded_tax_rate(0.21)
    reinvestment_rate = bounded_reinvestment_rate(implied_reinvestment)

    equity_value_market = financials.market_data.price.value * financials.market_data.shares_outstanding.value
    debt = financials.market_data.debt.value
    capital = max(equity_value_market + debt, 1.0)
    equity_weight = equity_value_market / capital
    debt_weight = debt / capital
    pre_tax_cost_of_debt = (
        financials.market_data.interest_expense.value / debt
        if financials.market_data.interest_expense and debt > 0
        else 0.055
    )

    wacc_inputs = WaccInputs(
        risk_free_rate=risk_free_rate,
        equity_risk_premium=TraceableValue(
            "equity_risk_premium",
            market_risk_premium.value + (canonical_policy.wacc_policy_bps / 10_000),
            "ratio",
            market_risk_premium.source,
            "latest_annual_mkt_minus_rf_plus_canonical_prompt_bucket",
            f"{market_risk_premium.reasoning} Applied {canonical_policy.wacc_policy_bps:+} bps from canonical scenario '{canonical_policy.scenario_key}'.",
            market_risk_premium.confidence,
        ),
        beta=financials.market_data.beta,
        pre_tax_cost_of_debt=TraceableValue("pre_tax_cost_of_debt", pre_tax_cost_of_debt, "ratio", source, "interest_expense_divided_by_debt_or_default", "Estimated from interest expense and debt when available, otherwise configured default.", "medium"),
        tax_rate=TraceableValue("tax_rate", tax_rate, "ratio", source, "bounded_normalized_tax_rate", "Normalized statutory-style tax rate bounded by audit constraints.", "medium"),
        equity_weight=TraceableValue("equity_weight", equity_weight, "ratio", source, "market_equity_divided_by_capital", "Market equity capitalization divided by market equity plus debt.", "medium"),
        debt_weight=TraceableValue("debt_weight", debt_weight, "ratio", source, "debt_divided_by_capital", "Debt divided by market equity plus debt.", "medium"),
    )
    wacc_value = calculate_wacc(wacc_inputs)

    return DcfAssumptions(
        revenue_growth_rates=growth_rates,
        ebit_margin=TraceableValue("ebit_margin", margin, "ratio", source, "three_year_average_with_bounds", "Average recent EBIT margin bounded by historical range.", "medium"),
        tax_rate=wacc_inputs.tax_rate,
        reinvestment_rate=TraceableValue("reinvestment_rate", reinvestment_rate, "ratio_of_revenue", source, "implied_from_latest_fcf", "Estimated from latest NOPAT less free cash flow as a share of revenue.", "medium"),
        terminal_growth_rate=TraceableValue(
            "terminal_growth_rate",
            terminal_growth,
            "ratio",
            macro,
            "canonical_prompt_bucket_bounded_macro_default",
            f"Base terminal growth plus {canonical_policy.terminal_growth_policy_bps:+} bps from canonical scenario '{canonical_policy.scenario_key}', capped below the risk-free rate and 3.5%.",
            "high",
        ),
        wacc_inputs=wacc_inputs,
        wacc=TraceableValue(
            "wacc",
            wacc_value,
            "ratio",
            source,
            "canonical_prompt_bucket_capm_after_tax_debt_weighted_average",
            f"Calculated deterministically from WACC inputs after canonical scenario '{canonical_policy.scenario_key}' policy adjustments.",
            "high",
        ),
        canonical_policy={
            **canonical_policy.to_dict(),
            "revenue_build": revenue_build.to_dict(),
        },
    )
