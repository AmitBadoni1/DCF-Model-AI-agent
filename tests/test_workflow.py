from __future__ import annotations

import unittest
from unittest.mock import patch

from app.api.presenter import build_ui_payload
from app.workflow import plan_valuation_prompt, run_prompt_valuation


class WorkflowTests(unittest.TestCase):
    def test_unknown_before_prompt_requests_date_clarification(self):
        with patch("app.workflow._resolve_ticker_from_company_name", return_value=("NFLX", "Netflix")):
            plan = plan_valuation_prompt("Value Netflix before the ad tier launch")

        self.assertEqual(plan.status, "needs_clarification")
        self.assertIn("valuation_date", plan.request.pending_fields)
        self.assertTrue(any(question.question_id == "valuation_date" for question in plan.questions))

    def test_event_prompt_uses_general_date_clarification(self):
        with patch("app.workflow._resolve_ticker_from_company_name", return_value=("TWTR", "Twitter")):
            plan = plan_valuation_prompt("Value Twitter before Elon Musk bidding")

        self.assertEqual(plan.status, "needs_clarification")
        self.assertEqual(plan.request.ticker, "TWTR")
        self.assertIn("valuation_date", plan.request.pending_fields)

    def test_common_company_name_infers_ticker_without_clarification(self):
        with patch("app.workflow._resolve_ticker_from_company_name", return_value=("MSFT", "Microsoft Corporation")):
            plan = plan_valuation_prompt("Value Microsoft")

        self.assertEqual(plan.status, "ready")
        self.assertEqual(plan.request.ticker, "MSFT")
        self.assertEqual(plan.request.provider, "yahoo")

    def test_blended_provider_requires_explicit_prompt(self):
        with patch("app.workflow._resolve_ticker_from_company_name", return_value=("MSFT", "Microsoft Corporation")):
            plan = plan_valuation_prompt("Value Microsoft using a blended provider cross-check")

        self.assertEqual(plan.status, "ready")
        self.assertEqual(plan.request.ticker, "MSFT")
        self.assertEqual(plan.request.provider, "blended")

    def test_arbitrary_ticker_prompt_uses_public_data_provider(self):
        plan = plan_valuation_prompt("Value XYZ")

        self.assertEqual(plan.status, "ready")
        self.assertEqual(plan.request.ticker, "XYZ")
        self.assertEqual(plan.request.provider, "yahoo")

    def test_ticker_prompt_accepts_exchange_suffixes_and_share_classes(self):
        plan = plan_valuation_prompt("Value BRK-B")

        self.assertEqual(plan.status, "ready")
        self.assertEqual(plan.request.ticker, "BRK-B")
        self.assertEqual(plan.request.provider, "yahoo")

    def test_company_name_can_resolve_through_market_search(self):
        with patch("app.workflow._resolve_ticker_from_company_name", return_value=("GLOB", "Globex Industrial")):
            plan = plan_valuation_prompt("Value Globex Industrial")

        self.assertEqual(plan.status, "ready")
        self.assertEqual(plan.request.ticker, "GLOB")
        self.assertEqual(plan.request.company_name, "Globex Industrial")
        self.assertEqual(plan.request.provider, "yahoo")

    def test_unresolved_company_name_asks_for_ticker(self):
        with patch("app.workflow._resolve_ticker_from_company_name", return_value=(None, None)):
            plan = plan_valuation_prompt("Value Globex Industrial")

        self.assertEqual(plan.status, "needs_clarification")
        self.assertIn("ticker", plan.request.pending_fields)

    def test_freeform_clarification_can_supply_missing_date(self):
        with patch("app.workflow._resolve_ticker_from_company_name", return_value=("NFLX", "Netflix")):
            plan = plan_valuation_prompt(
                "Value Netflix before the ad tier launch",
                {"freeform": "Use 2022-10-12 as the date."},
            )

        self.assertEqual(plan.status, "ready")
        self.assertEqual(plan.request.ticker, "NFLX")
        self.assertEqual(plan.request.valuation_date, "2022-10-12")

    def test_sample_prompt_runs_after_optional_clarification(self):
        report = run_prompt_valuation(
            "Value the sample company with an optimistic 4-year case",
            {"notes": "Use management commentary only as a soft prior."},
        )

        self.assertEqual(len(report.result.projection_table), 4)
        self.assertGreater(report.result.value_per_share.value, 0)

    def test_ui_payload_exposes_traceable_projection_values(self):
        report = run_prompt_valuation("Value the sample company")
        payload = build_ui_payload(report)

        first_row = payload["projection_rows"][0]["cells"]
        self.assertIn("reasoning", first_row["revenue"])
        self.assertIn("inputs", first_row["present_value_fcf"])
        self.assertTrue(payload["summary_metrics"][0]["trace"]["display"])

    def test_ui_payload_exposes_raw_fetched_data(self):
        report = run_prompt_valuation("Value the sample company")
        payload = build_ui_payload(report)

        self.assertEqual(payload["raw_data"]["company"]["ticker"], "SAMPLE")
        self.assertGreater(len(payload["raw_data"]["historical_financials"]), 0)
        self.assertTrue(any(item["name"] == "shares_outstanding" for item in payload["raw_data"]["market_data"]))

    def test_equivalent_high_growth_prompts_map_to_same_assumption_policy(self):
        first = build_ui_payload(run_prompt_valuation("Value the sample company assuming very high growth"))
        second = build_ui_payload(run_prompt_valuation("Value the sample company assuming AI gives a very high return"))

        self.assertEqual(first["assumption_policy"]["scenario_key"], "high_growth")
        self.assertEqual(second["assumption_policy"]["scenario_key"], "high_growth")
        self.assertEqual(
            first["assumption_policy"]["policy_adjustments"][0]["value"],
            second["assumption_policy"]["policy_adjustments"][0]["value"],
        )
        self.assertEqual(
            first["assumption_policy"]["policy_adjustments"][1]["value"],
            second["assumption_policy"]["policy_adjustments"][1]["value"],
        )
        self.assertEqual(
            first["assumption_policy"]["policy_adjustments"][2]["value"],
            second["assumption_policy"]["policy_adjustments"][2]["value"],
        )

    def test_revenue_build_exposes_segment_and_year_reasoning(self):
        payload = build_ui_payload(run_prompt_valuation("Value the sample company assuming very high growth"))
        build = payload["assumption_policy"]["revenue_build"]

        self.assertIn("segments", build)
        self.assertIn("reasoning_by_year", build)
        self.assertEqual(len(build["year_growth_rates"]), 5)
        self.assertEqual(len(build["reasoning_by_year"]), 5)
        self.assertIn("segment growth", payload["assumption_policy"]["policy_adjustments"][0]["rule"])


if __name__ == "__main__":
    unittest.main()
