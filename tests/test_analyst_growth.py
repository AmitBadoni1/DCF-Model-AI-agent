from __future__ import annotations

import unittest

from app.assumptions.revenue import _extract_analyst_estimates, _select_growth_profile_with_analyst_check


class AnalystGrowthExtractionTests(unittest.TestCase):
    def test_extracts_avg_revenue_growth_by_fiscal_year(self):
        text = """
        Fiscal Year FY 2021 FY 2022 FY 2023 FY 2024 FY 2025 FY 2026 FY 2027 FY 2028
        Period Ending Dec 31, 2021 Dec 31, 2022 Dec 31, 2023 Dec 31, 2024 Dec 31, 2025 Dec 31, 2026 Dec 31, 2027 Dec 31, 2028
        Revenue 9.67B 11.73B 13.25B 15.67B 17.19B 19.89B 22.55B Upgrade
        Revenue Growth 22.69% 21.30% 12.96% 18.31% 9.65% 15.74% 13.37% Upgrade
        EPS -1.03 -2.93 -2.73 5.50 10.51 13.28 16.59 Upgrade
        """

        estimates = _extract_analyst_estimates(text, "SPOT", "Spotify Technology", 5)

        by_year = {item["year"]: item["growth_rate"] for item in estimates}
        self.assertAlmostEqual(by_year[2027], 0.1337)
        self.assertNotIn(0.6647, by_year.values())

    def test_keeps_smooth_curve_when_cagr_inside_analyst_range(self):
        reports = [
            {
                "title": "Low analyst",
                "url": "https://example.com/low",
                "estimates": [
                    {"year": 2026, "growth_rate": 0.10},
                    {"year": 2027, "growth_rate": 0.09},
                    {"year": 2028, "growth_rate": 0.08},
                ],
            },
            {
                "title": "High analyst",
                "url": "https://example.com/high",
                "estimates": [
                    {"year": 2026, "growth_rate": 0.20},
                    {"year": 2027, "growth_rate": 0.16},
                    {"year": 2028, "growth_rate": 0.12},
                ],
            },
        ]
        computed = [0.16, 0.13, 0.10, 0.06, 0.03]

        selected, reasons, _report, _profiles = _select_growth_profile_with_analyst_check(
            computed,
            reports,
            [2026, 2027, 2028, 2029, 2030],
            100.0,
            0.03,
        )

        self.assertEqual(selected, computed)
        self.assertIn("lies inside the analyst CAGR range", reasons[0])

    def test_uses_normalized_analyst_curve_when_profile_outside_range(self):
        reports = [
            {
                "title": "Growth analyst",
                "url": "https://example.com/growth",
                "estimates": [
                    {"year": 2026, "growth_rate": 0.30},
                    {"year": 2027, "growth_rate": 0.24},
                    {"year": 2028, "growth_rate": 0.18},
                ],
            }
        ]
        computed = [0.05, 0.045, 0.04, 0.035, 0.03]

        selected, reasons, _report, _profiles = _select_growth_profile_with_analyst_check(
            computed,
            reports,
            [2026, 2027, 2028, 2029, 2030],
            100.0,
            0.03,
        )

        self.assertAlmostEqual(selected[0], 0.30)
        self.assertAlmostEqual(selected[1], 0.24)
        self.assertIn("analyst profile was normalized", reasons[0])


if __name__ == "__main__":
    unittest.main()
