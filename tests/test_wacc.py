from __future__ import annotations

import unittest

from app.data.fred import _latest_observation
from app.data.ken_french import _latest_annual_mkt_rf_observation
from app.valuation.wacc import calculate_after_tax_cost_of_debt, calculate_cost_of_equity


class WaccTests(unittest.TestCase):
    def test_cost_of_equity(self):
        self.assertEqual(calculate_cost_of_equity(0.04, 1.2, 0.05), 0.10)

    def test_after_tax_cost_of_debt(self):
        self.assertEqual(calculate_after_tax_cost_of_debt(0.06, 0.25), 0.045)

    def test_latest_fred_observation_skips_missing_values(self):
        payload = "observation_date,DGS10\n2026-04-29,4.29\n2026-04-30,.\n2026-05-01,4.31\n"
        self.assertEqual(_latest_observation(payload), ("2026-05-01", 4.31))

    def test_latest_ken_french_observation_reads_annual_mkt_minus_rf(self):
        text = """
        Developed 3 Factors
        ,Mkt-RF,SMB,HML,RF
        202501    3.12    0.10   -0.25    0.32
        202502   -1.45    0.20    0.30    0.31

        Annual Factors: January-December
        2025      1.67    0.30    0.05    0.63
        2026      2.25    0.40    0.15    0.71
        """
        self.assertEqual(_latest_annual_mkt_rf_observation(text), ("2026", 2.25))
