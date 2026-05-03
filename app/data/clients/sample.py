from __future__ import annotations

from app.data.models import (
    CompanyFinancials,
    HistoricalFinancials,
    MarketData,
    SourceReference,
    TraceableValue,
)


class SampleDataClient:
    def fetch_company_financials(self, ticker: str = "SAMPLE") -> CompanyFinancials:
        source = SourceReference(
            source_id="sample-fixtures",
            source_type="fixture",
            name="Synthetic sample financials",
            url=None,
            period="FY2021-FY2025",
        )

        market_source = SourceReference(
            source_id="sample-market-data",
            source_type="fixture",
            name="Synthetic sample market data",
        )

        return CompanyFinancials(
            ticker=ticker.upper(),
            company_name="Sample Corporation",
            currency="USD",
            historical=HistoricalFinancials(
                years=[2021, 2022, 2023, 2024, 2025],
                revenue=[100_000_000, 112_000_000, 126_000_000, 137_000_000, 150_000_000],
                ebit=[18_000_000, 21_000_000, 25_000_000, 29_000_000, 33_000_000],
                free_cash_flow=[12_000_000, 14_500_000, 17_000_000, 20_000_000, 23_500_000],
            ),
            market_data=MarketData(
                price=TraceableValue("current_share_price", 42.0, "USD/share", market_source, "fixture", "Synthetic current market price.", "low"),
                shares_outstanding=TraceableValue("shares_outstanding", 10_000_000, "shares", market_source, "fixture", "Synthetic diluted shares outstanding.", "low"),
                beta=TraceableValue("beta", 1.1, "x", market_source, "fixture", "Synthetic beta used for sample WACC.", "low"),
                cash=TraceableValue("cash", 30_000_000, "USD", market_source, "fixture", "Synthetic cash and equivalents.", "low"),
                debt=TraceableValue("debt", 55_000_000, "USD", market_source, "fixture", "Synthetic total debt.", "low"),
                interest_expense=TraceableValue("interest_expense", 3_000_000, "USD/year", market_source, "fixture", "Synthetic annual interest expense.", "low"),
            ),
            sources=[source, market_source],
            quality_issues=[],
        )
