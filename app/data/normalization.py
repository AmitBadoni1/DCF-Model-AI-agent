from __future__ import annotations

from datetime import datetime

from app.data.models import (
    CompanyFinancials,
    HistoricalFinancials,
    MarketData,
    SourceReference,
    TraceableValue,
)


def _first_present(frame, names: list[str], default: float = 0.0) -> list[float]:
    for name in names:
        if name in frame.index:
            return [float(v) for v in frame.loc[name].fillna(0).tolist()]
    return [default for _ in frame.columns]


def _year_value_map(frame, names: list[str], default: float = 0.0) -> dict[int, float]:
    values = _first_present(frame, names, default)
    result: dict[int, float] = {}
    for column, value in zip(frame.columns, values):
        year = int(getattr(column, "year", 0) or 0)
        if year:
            result[year] = value
    return result


def _filter_columns(frame, valuation_date: str | None):
    if not valuation_date:
        return frame
    try:
        cutoff = datetime.fromisoformat(valuation_date)
    except ValueError:
        return frame
    filtered = frame.loc[:, [column for column in frame.columns if getattr(column, "to_pydatetime", lambda: cutoff)() <= cutoff]]
    return filtered if not filtered.empty else frame


def normalize_yfinance(ticker: str, info, financials, cashflow, balance_sheet, valuation_date: str | None = None, price_history=None) -> CompanyFinancials:
    financials = _filter_columns(financials, valuation_date)
    cashflow = _filter_columns(cashflow, valuation_date)
    balance_sheet = _filter_columns(balance_sheet, valuation_date)
    source = SourceReference(
        source_id=f"yahoo-finance-{ticker.lower()}",
        source_type="api",
        name="Yahoo Finance",
        url=f"https://finance.yahoo.com/quote/{ticker}",
        period=f"up to {valuation_date}" if valuation_date else None,
    )
    columns = list(financials.columns)
    years = sorted([int(getattr(c, "year", 0)) for c in columns if getattr(c, "year", 0)])
    if years:
        revenue_by_year = _year_value_map(financials, ["Total Revenue", "Operating Revenue"])
        ebit_by_year = _year_value_map(financials, ["EBIT", "Operating Income"])
        fcf_by_year = _year_value_map(cashflow, ["Free Cash Flow"])
        revenue = [revenue_by_year.get(year, 0.0) for year in years]
        ebit = [ebit_by_year.get(year, 0.0) for year in years]
        fcf = [fcf_by_year.get(year, 0.0) for year in years]
    else:
        revenue = list(reversed(_first_present(financials, ["Total Revenue", "Operating Revenue"])))
        ebit = list(reversed(_first_present(financials, ["EBIT", "Operating Income"])))
        fcf = list(reversed(_first_present(cashflow, ["Free Cash Flow"])))
        years = list(range(1, len(revenue) + 1))

    cash_values = _first_present(balance_sheet, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"])
    debt_values = _first_present(balance_sheet, ["Total Debt"])
    if valuation_date and price_history is not None and not price_history.empty:
        price_value = float(price_history["Close"].dropna().iloc[-1])
        price_method = "historical_close_on_or_before_valuation_date"
        price_reasoning = f"Closing share price on or before the requested valuation date {valuation_date}."
    else:
        price_value = float(info.get("currentPrice") or info.get("regularMarketPrice") or 0)
        price_method = "api_field"
        price_reasoning = "Current market price from Yahoo Finance."

    def tv(name: str, value: float, unit: str, method: str, reasoning: str):
        return TraceableValue(name, value, unit, source, method, reasoning, "medium")

    return CompanyFinancials(
        ticker=ticker.upper(),
        company_name=info.get("longName") or info.get("shortName") or ticker.upper(),
        currency=info.get("financialCurrency") or info.get("currency") or "USD",
        historical=HistoricalFinancials(years=years, revenue=revenue, ebit=ebit, free_cash_flow=fcf),
        market_data=MarketData(
            price=tv("current_share_price", price_value, "currency/share", price_method, price_reasoning),
            shares_outstanding=tv("shares_outstanding", float(info.get("sharesOutstanding") or 0), "shares", "api_field", "Shares outstanding from Yahoo Finance."),
            beta=tv("beta", float(info.get("beta") or 1.0), "x", "api_field", "Beta from Yahoo Finance."),
            cash=tv("cash", float(cash_values[0]) if cash_values else 0.0, "currency", "latest_balance_sheet", "Latest reported cash balance."),
            debt=tv("debt", float(debt_values[0]) if debt_values else 0.0, "currency", "latest_balance_sheet", "Latest reported total debt."),
        ),
        sources=[source],
        valuation_date=valuation_date,
        quality_issues=[],
    )
