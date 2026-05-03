from __future__ import annotations

import unittest
from unittest.mock import patch

from app.data.clients.alpha_vantage import AlphaVantageClient
from app.core.errors import DataIngestionError
from app.data.models import SourceReference


class AlphaVantageClientTests(unittest.TestCase):
    def test_rate_limit_error_is_sanitized(self):
        error = AlphaVantageClient()._provider_error(
            "We have detected your API key as SAMPLEKEY and our standard API rate limit is 25 requests per day. "
            "Please subscribe to any of the premium plans at https://www.alphavantage.co/premium/"
        )

        self.assertIn("Alpha Vantage rate limit reached", str(error))
        self.assertNotIn("SAMPLEKEY", str(error))
        self.assertNotIn("premium", str(error).lower())

    def test_premium_access_notice_is_not_reported_as_quota(self):
        error = AlphaVantageClient()._provider_error(
            "This API function is available for premium API keys. Please subscribe to a premium plan."
        )

        self.assertIn("access notice", str(error))
        self.assertNotIn("rate limit", str(error).lower())

    def test_current_close_price_uses_global_quote(self):
        client = AlphaVantageClient()
        source = SourceReference("alpha-test", "api", "Alpha Vantage")

        with patch.object(client, "_request", return_value={"Global Quote": {"05. price": "412.25"}}) as request:
            price = client._close_price("MSFT", None, source)

        request.assert_called_once_with("GLOBAL_QUOTE", symbol="MSFT")
        self.assertEqual(price.value, 412.25)
        self.assertEqual(price.method, "global_quote_price")

    def test_current_close_price_falls_back_to_yahoo_when_global_quote_fails(self):
        client = AlphaVantageClient()
        source = SourceReference("alpha-test", "api", "Alpha Vantage")

        with patch.object(client, "_request", side_effect=DataIngestionError("access notice")):
            with patch.object(client, "_yahoo_close_price", return_value=client._tv(source, "current_share_price", 399.0, "currency/share", "fallback", "fallback")) as fallback:
                price = client._close_price("MSFT", None, source)

        fallback.assert_called_once()
        self.assertEqual(price.value, 399.0)
        self.assertEqual(price.method, "fallback")


if __name__ == "__main__":
    unittest.main()
