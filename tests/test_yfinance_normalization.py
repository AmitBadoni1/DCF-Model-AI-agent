from __future__ import annotations

import unittest

import pandas as pd

from app.data.normalization import normalize_yfinance


class YahooFinanceNormalizationTests(unittest.TestCase):
    def test_free_cash_flow_aligns_to_statement_years_when_cashflow_has_fewer_columns(self):
        financial_columns = pd.to_datetime(["2025-11-30", "2024-11-30", "2023-11-30", "2022-11-30"])
        cashflow_columns = pd.to_datetime(["2025-11-30", "2024-11-30", "2023-11-30"])
        financials = pd.DataFrame(
            [
                [23_769_000_000, 21_505_000_000, 19_409_000_000, 17_606_000_000],
                [8_997_000_000, 7_100_000_000, 6_912_000_000, 6_120_000_000],
            ],
            index=["Total Revenue", "EBIT"],
            columns=financial_columns,
        )
        cashflow = pd.DataFrame(
            [[9_852_000, 7_873_000, 6_942_000]],
            index=["Free Cash Flow"],
            columns=cashflow_columns,
        )
        balance_sheet = pd.DataFrame(
            [[5_431_000], [1_217_000]],
            index=["Cash And Cash Equivalents", "Total Debt"],
            columns=pd.to_datetime(["2025-11-30"]),
        )

        result = normalize_yfinance(
            "XYZ",
            {"longName": "XYZ Corp", "currentPrice": 10, "sharesOutstanding": 100, "beta": 1.2},
            financials,
            cashflow,
            balance_sheet,
        )

        self.assertEqual(result.historical.years, [2022, 2023, 2024, 2025])
        self.assertEqual(result.historical.free_cash_flow, [0.0, 6_942_000, 7_873_000, 9_852_000])
        self.assertEqual(result.historical.revenue[2], 21_505_000_000)


if __name__ == "__main__":
    unittest.main()
