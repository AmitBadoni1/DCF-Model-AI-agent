from __future__ import annotations

from datetime import datetime

from app.data.models import CompanyFinancials, DataQualityIssue, HistoricalFinancials, MarketData, TraceableValue


def _closest_year_gap(financials: CompanyFinancials, valuation_date: str | None) -> int | None:
    if not valuation_date or not financials.historical.years:
        return None
    cutoff_year = datetime.fromisoformat(valuation_date).year
    return cutoff_year - financials.historical.years[-1]


def _pick_traceable(primary: TraceableValue, secondary: TraceableValue | None) -> TraceableValue:
    if primary.value:
        return primary
    if secondary is not None:
        return secondary
    return primary


def _pick_optional_traceable(primary: TraceableValue | None, secondary: TraceableValue | None) -> TraceableValue | None:
    if primary is not None and primary.value:
        return primary
    if secondary is not None:
        return secondary
    return primary


def _relative_gap(a: float, b: float) -> float:
    base = max(abs(a), abs(b), 1.0)
    return abs(a - b) / base


def reconcile_financials(
    yahoo: CompanyFinancials | None,
    alpha: CompanyFinancials | None,
    valuation_date: str | None = None,
) -> CompanyFinancials:
    if yahoo is None and alpha is None:
        raise ValueError("At least one data source is required for reconciliation.")
    if yahoo is None:
        return alpha  # type: ignore[return-value]
    if alpha is None:
        return yahoo

    historical = alpha.historical if len(alpha.historical.years) >= len(yahoo.historical.years) else yahoo.historical
    price = _pick_traceable(yahoo.market_data.price, alpha.market_data.price)
    shares = _pick_traceable(alpha.market_data.shares_outstanding, yahoo.market_data.shares_outstanding)
    beta = _pick_traceable(alpha.market_data.beta, yahoo.market_data.beta)
    cash = _pick_traceable(alpha.market_data.cash, yahoo.market_data.cash)
    debt = _pick_traceable(alpha.market_data.debt, yahoo.market_data.debt)
    interest_expense = _pick_optional_traceable(alpha.market_data.interest_expense, yahoo.market_data.interest_expense)

    issues: list[DataQualityIssue] = []
    year_gap = _closest_year_gap(
        CompanyFinancials(
            ticker=yahoo.ticker,
            company_name=yahoo.company_name,
            currency=yahoo.currency,
            historical=historical,
            market_data=yahoo.market_data,
            sources=yahoo.sources,
        ),
        valuation_date,
    )
    if year_gap is not None and year_gap > 1:
        issues.append(
            DataQualityIssue(
                issue_id="historical-period-gap",
                title="Historical statements lag the valuation date",
                field="historical_financials",
                message=f"The latest annual statements end {year_gap} years before the requested valuation date, so projected cash flows may mix event-date pricing with older filings.",
                severity="high" if year_gap >= 2 else "medium",
                related_fields=["historical_financials", "revenue_growth_rates", "ebit_margin", "tax_rate", "reinvestment_rate", "wacc", "enterprise_value", "equity_value", "value_per_share"],
                source_names=list(dict.fromkeys([*(source.name for source in yahoo.sources), *(source.name for source in alpha.sources)])),
            )
        )

    comparisons = [
        ("current_share_price", "Share price discrepancy between providers", yahoo.market_data.price.value, alpha.market_data.price.value, ["current_share_price", "equity_value", "value_per_share"]),
        ("shares_outstanding", "Shares outstanding discrepancy between providers", yahoo.market_data.shares_outstanding.value, alpha.market_data.shares_outstanding.value, ["shares_outstanding", "equity_value", "value_per_share"]),
        ("cash", "Cash balance discrepancy between providers", yahoo.market_data.cash.value, alpha.market_data.cash.value, ["cash", "equity_value", "value_per_share"]),
        ("debt", "Debt balance discrepancy between providers", yahoo.market_data.debt.value, alpha.market_data.debt.value, ["debt", "equity_value", "value_per_share"]),
    ]
    for field, title, a_value, b_value, related_fields in comparisons:
        if a_value and b_value and _relative_gap(a_value, b_value) > 0.1:
            issues.append(
                DataQualityIssue(
                    issue_id=f"{field}-discrepancy",
                    title=title,
                    field=field,
                    message=f"Yahoo and Alpha Vantage differ materially for {field.replace('_', ' ')}. The blended model chose the source judged more complete, but this should be reviewed.",
                    severity="medium",
                    related_fields=related_fields,
                    source_names=["Yahoo Finance", "Alpha Vantage"],
                )
            )

    return CompanyFinancials(
        ticker=alpha.ticker or yahoo.ticker,
        company_name=alpha.company_name or yahoo.company_name,
        currency=alpha.currency or yahoo.currency,
        historical=HistoricalFinancials(
            years=historical.years,
            revenue=historical.revenue,
            ebit=historical.ebit,
            free_cash_flow=historical.free_cash_flow,
        ),
        market_data=MarketData(
            price=price,
            shares_outstanding=shares,
            beta=beta,
            cash=cash,
            debt=debt,
            interest_expense=interest_expense,
        ),
        sources=[*yahoo.sources, *alpha.sources],
        valuation_date=valuation_date,
        quality_issues=issues,
    )
