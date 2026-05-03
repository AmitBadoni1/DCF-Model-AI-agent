from __future__ import annotations

import shutil
import unittest
from pathlib import Path
import json
from uuid import uuid4

from app.chat.service import ChatWorkspaceService


def _workspace_test_path() -> Path:
    root = Path("data_cache") / "test_chat_service"
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{uuid4()}.json"


class ChatServiceTests(unittest.TestCase):
    def test_chat_creation_persists_workspace(self):
        path = _workspace_test_path()
        try:
            service = ChatWorkspaceService(path)
            payload = service.create_chat_from_prompt("Value the sample company")
            self.assertEqual(len(payload["workspace"]["chats"]), 1)
            self.assertIsNotNone(payload["workspace"]["active_chat"])
            self.assertEqual(payload["workspace"]["active_chat"]["checkpoints"][0]["label"], "Initial model")
        finally:
            if path.exists():
                path.unlink()

    def test_follow_up_creates_new_checkpoint_and_message(self):
        path = _workspace_test_path()
        try:
            service = ChatWorkspaceService(path)
            created = service.create_chat_from_prompt("Value the sample company")
            chat_id = created["workspace"]["active_chat"]["id"]
            workspace = service.chat_follow_up(chat_id, "Assume hyper growth but even lower margins")
            active = workspace["active_chat"]
            self.assertGreaterEqual(len(active["checkpoints"]), 2)
            self.assertEqual(active["messages"][-1]["role"], "assistant")
            self.assertIn("Updated the model", active["messages"][-1]["content"])
        finally:
            if path.exists():
                path.unlink()

    def test_manual_control_update_changes_overrides(self):
        path = _workspace_test_path()
        try:
            service = ChatWorkspaceService(path)
            created = service.create_chat_from_prompt("Value the sample company")
            chat_id = created["workspace"]["active_chat"]["id"]
            workspace = service.update_model_controls(chat_id, {"wacc": 0.11, "projection_years": 7})
            active = workspace["active_chat"]
            self.assertEqual(active["current_run"]["overrides"]["wacc"], 0.11)
            self.assertEqual(active["workflow"]["request"]["projection_years"], 7)
        finally:
            if path.exists():
                path.unlink()

    def test_question_about_assumptions_gets_text_answer_without_checkpoint(self):
        path = _workspace_test_path()
        try:
            service = ChatWorkspaceService(path)
            created = service.create_chat_from_prompt("Value the sample company")
            chat_id = created["workspace"]["active_chat"]["id"]
            before = len(created["workspace"]["active_chat"]["checkpoints"])

            workspace = service.chat_follow_up(chat_id, "what are the assumptions?")
            active = workspace["active_chat"]

            self.assertEqual(len(active["checkpoints"]), before)
            self.assertIn("Current core assumptions", active["messages"][-1]["content"])
        finally:
            if path.exists():
                path.unlink()

    def test_question_about_revenue_year_gets_specific_answer(self):
        path = _workspace_test_path()
        try:
            service = ChatWorkspaceService(path)
            created = service.create_chat_from_prompt("Value the sample company")
            chat_id = created["workspace"]["active_chat"]["id"]

            workspace = service.chat_follow_up(chat_id, "how did you get the revenue for 2025?")
            active = workspace["active_chat"]

            self.assertIn("Revenue for 2025", active["messages"][-1]["content"])
        finally:
            if path.exists():
                path.unlink()

    def test_bullish_research_request_proposes_then_applies_after_confirmation(self):
        path = _workspace_test_path()
        try:
            service = ChatWorkspaceService(path)
            created = service.create_chat_from_prompt("Value the sample company")
            chat_id = created["workspace"]["active_chat"]["id"]
            before = len(created["workspace"]["active_chat"]["checkpoints"])

            proposed = service.chat_follow_up(chat_id, "Assume a more bullish growth case and give me internet sources to justify it")
            active = proposed["active_chat"]

            self.assertEqual(len(active["checkpoints"]), before)
            self.assertIn("pending_model_change", active)
            self.assertIn("Does this work", active["messages"][-1]["content"])
            self.assertIn("Finance read-through", active["messages"][-1]["content"])
            self.assertIn("evidence-weighted bullish case", active["messages"][-1]["content"])

            applied = service.chat_follow_up(chat_id, "yes")
            active = applied["active_chat"]

            self.assertEqual(len(active["checkpoints"]), before + 1)
            self.assertIn("revenue_growth_first_year", active["current_run"]["overrides"])
            self.assertNotIn("pending_model_change", active)
        finally:
            if path.exists():
                path.unlink()

    def test_aggressive_growth_request_applies_evidence_based_uplift(self):
        path = _workspace_test_path()
        try:
            service = ChatWorkspaceService(path)
            created = service.create_chat_from_prompt("Value the sample company")
            chat_id = created["workspace"]["active_chat"]["id"]
            state = json.loads(path.read_text(encoding="utf-8"))
            chat = state["chats"][0]
            revenue_build = chat["current_run"]["ui"]["assumption_policy"]["revenue_build"]
            revenue_build["selected_analyst_report"] = {
                "title": "Sample analyst growth profile",
                "url": "https://example.com/sample-growth",
                "profile": {"analyst_curve": [0.18, 0.16, 0.14, 0.12, 0.10]},
            }
            revenue_build["analyst_reports"] = [
                {
                    "title": "Sample analyst growth profile",
                    "estimates": [{"year": 2026, "growth_rate": 0.18}],
                    "source_attempts": [
                        {"title": "Sample analyst growth profile", "status": "parsed", "estimate_count": 1}
                    ],
                }
            ]
            path.write_text(json.dumps(state, indent=2), encoding="utf-8")
            before = len(chat["checkpoints"])

            workspace = service.chat_follow_up(chat_id, "Make it more aggressive by inflating the growth numbers")
            active = workspace["active_chat"]
            answer = active["messages"][-1]["content"]

            self.assertEqual(len(active["checkpoints"]), before + 1)
            self.assertIn("revenue_growth_delta", active["current_run"]["overrides"])
            self.assertIn("Sources considered", answer)
            self.assertIn("Growth path before", answer)
            self.assertIn("Growth path after", answer)
            self.assertNotIn("example JSON", answer)
            self.assertNotIn("one clarification", answer.lower())
        finally:
            if path.exists():
                path.unlink()

    def test_research_scoring_prefers_long_term_company_evidence(self):
        path = _workspace_test_path()
        try:
            service = ChatWorkspaceService(path)
            terms = service._company_terms("MSFT", "Microsoft Corporation")
            good = {
                "title": "Microsoft long-term AI and cloud investment plan",
                "publisher": "Microsoft Investor Relations",
                "url": "https://www.microsoft.com/en-us/Investor",
                "snippets": ["Microsoft expects long-term cloud and AI investment to support revenue growth and operating leverage."],
            }
            bad = {
                "title": "Elon Musk legal battle heads to trial",
                "publisher": "Yahoo Finance",
                "url": "https://finance.yahoo.com/news/example",
                "snippets": ["The trial is unrelated to Microsoft operating results."],
            }

            self.assertGreater(service._score_research_source(good, terms), service._score_research_source(bad, terms))
        finally:
            if path.exists():
                path.unlink()

    def test_research_scoring_rejects_sources_without_quotable_snippets(self):
        path = _workspace_test_path()
        try:
            service = ChatWorkspaceService(path)
            terms = service._company_terms("AAPL", "Apple Inc.")
            weak = {
                "title": "Apple earnings wave",
                "publisher": "Market News",
                "url": "https://example.com",
                "snippets": [],
            }

            self.assertEqual(service._score_research_source(weak, terms), 0)
        finally:
            if path.exists():
                path.unlink()

    def test_evidence_snippets_ignore_page_chrome(self):
        path = _workspace_test_path()
        try:
            service = ChatWorkspaceService(path)
            terms = service._company_terms("AAPL", "Apple Inc.")
            text = (
                "Apple Store Mac iPad iPhone Watch Vision AirPods Support Mother's Day Find the perfect gift. "
                "Apple expects long term services revenue growth from investment in its installed base and operating margin discipline."
            )

            snippets = service._evidence_snippets(text, terms)

            self.assertEqual(len(snippets), 1)
            self.assertIn("long term services revenue growth", snippets[0])
        finally:
            if path.exists():
                path.unlink()


if __name__ == "__main__":
    unittest.main()
