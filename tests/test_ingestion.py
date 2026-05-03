from __future__ import annotations

import unittest
from unittest.mock import patch

from app.data.ingestion import fetch_financials


class IngestionProviderTests(unittest.TestCase):
    def test_auto_provider_uses_sample_only_for_sample_ticker(self):
        with patch("app.data.ingestion.SampleDataClient") as sample_client:
            fetch_financials("SAMPLE", provider="auto")

        sample_client.return_value.fetch_company_financials.assert_called_once_with("SAMPLE")

    def test_auto_provider_uses_yahoo_for_real_ticker(self):
        with patch("app.data.ingestion.YahooFinanceClient") as yahoo_client:
            fetch_financials("XYZ", provider="auto")

        yahoo_client.return_value.fetch_company_financials.assert_called_once_with("XYZ", valuation_date=None)

    def test_explicit_alpha_provider_is_allowed(self):
        with patch("app.data.ingestion.AlphaVantageClient") as alpha_client:
            fetch_financials("XYZ", provider="alphavantage")

        alpha_client.return_value.fetch_company_financials.assert_called_once_with("XYZ", valuation_date=None)

    def test_blended_falls_back_to_yahoo_when_alpha_disabled(self):
        with patch("app.data.ingestion.settings") as settings:
            settings.alpha_vantage_enabled = False
            with patch("app.data.ingestion.YahooFinanceClient") as yahoo_client:
                fetch_financials("XYZ", provider="blended")

        yahoo_client.return_value.fetch_company_financials.assert_called_once_with("XYZ", valuation_date=None)


if __name__ == "__main__":
    unittest.main()
