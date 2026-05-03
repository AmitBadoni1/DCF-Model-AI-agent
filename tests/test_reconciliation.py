from __future__ import annotations

import unittest

from app.data.clients.sample import SampleDataClient
from app.data.models import CompanyFinancials, DataQualityIssue, HistoricalFinancials, MarketData, SourceReference, TraceableValue
from app.data.reconciliation import reconcile_financials


def _tv(source: SourceReference, name: str, value: float, unit: str) -> TraceableValue:
    return TraceableValue(name, value, unit, source, "fixture", "fixture", "medium")


class ReconciliationTests(unittest.TestCase):
    def test_reconcile_flags_historical_gap(self):
        source = SourceReference("fixture", "fixture", "Fixture")
        yahoo = CompanyFinancials(
            ticker="ABC",
            company_name="ABC Corp",
            currency="USD",
            historical=HistoricalFinancials([2020, 2021], [100, 110], [10, 11], [8, 9]),
            market_data=MarketData(
                price=_tv(source, "current_share_price", 20, "USD/share"),
                shares_outstanding=_tv(source, "shares_outstanding", 10, "shares"),
                beta=_tv(source, "beta", 1.1, "x"),
                cash=_tv(source, "cash", 15, "USD"),
                debt=_tv(source, "debt", 40, "USD"),
            ),
            sources=[source],
        )
        alpha = CompanyFinancials(
            ticker="ABC",
            company_name="ABC Corp",
            currency="USD",
            historical=HistoricalFinancials([2021, 2022], [100, 115], [10, 12], [8, 10]),
            market_data=MarketData(
                price=_tv(source, "current_share_price", 21, "USD/share"),
                shares_outstanding=_tv(source, "shares_outstanding", 10, "shares"),
                beta=_tv(source, "beta", 1.0, "x"),
                cash=_tv(source, "cash", 15, "USD"),
                debt=_tv(source, "debt", 40, "USD"),
            ),
            sources=[source],
        )

        blended = reconcile_financials(yahoo, alpha, valuation_date="2025-01-01")

        self.assertTrue(any(issue.issue_id == "historical-period-gap" for issue in blended.quality_issues))

    def test_sample_fixture_has_no_quality_issues(self):
        financials = SampleDataClient().fetch_company_financials()
        self.assertEqual(financials.quality_issues, [])


if __name__ == "__main__":
    unittest.main()
