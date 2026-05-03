from __future__ import annotations

from app.assumptions.generator import generate_assumptions
from app.assumptions.overrides import apply_assumption_overrides
from app.data.ingestion import fetch_financials
from app.reports.builder import ValuationReport, build_report
from app.valuation.dcf import run_dcf


def run_valuation(
    ticker: str = "SAMPLE",
    provider: str = "auto",
    projection_years: int = 5,
    style: str = "base",
    valuation_date: str | None = None,
    notes: str = "",
    assumption_overrides: dict | None = None,
) -> ValuationReport:
    financials = fetch_financials(ticker=ticker, provider=provider, valuation_date=valuation_date)
    assumptions = generate_assumptions(financials, projection_years=projection_years, style=style, notes=notes)
    assumptions = apply_assumption_overrides(assumptions, assumption_overrides)
    result = run_dcf(financials, assumptions)
    return build_report(result)
