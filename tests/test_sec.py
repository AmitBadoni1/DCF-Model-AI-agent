from __future__ import annotations

import unittest
from unittest.mock import patch

from app.data.sec import cik_for_ticker, latest_10k_url


class SecLookupTests(unittest.TestCase):
    def test_cik_lookup_uses_sec_ticker_index_shape(self):
        with patch("app.data.sec._load_ticker_index", return_value={"0": {"ticker": "XYZ", "cik_str": 12345}}):
            self.assertEqual(cik_for_ticker("xyz"), "0000012345")

    def test_latest_10k_url_uses_dynamic_cik(self):
        submissions = {
            "filings": {
                "recent": {
                    "form": ["8-K", "10-K"],
                    "accessionNumber": ["0000000000-26-000001", "0000012345-26-000010"],
                    "primaryDocument": ["current.htm", "annual.htm"],
                }
            }
        }
        with patch("app.data.sec.cik_for_ticker", return_value="0000012345"):
            with patch("app.data.sec._read_json_url", return_value=submissions):
                self.assertEqual(
                    latest_10k_url("XYZ"),
                    "https://www.sec.gov/Archives/edgar/data/12345/000001234526000010/annual.htm",
                )


if __name__ == "__main__":
    unittest.main()
