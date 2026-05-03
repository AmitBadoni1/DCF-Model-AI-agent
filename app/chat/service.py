from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen
from uuid import uuid4

from app.api.presenter import build_ui_payload
from app.core.config import settings
from app.data.sec import latest_10k_url
from app.llm.client import LlmClient
from app.pipeline import run_valuation
from app.reports.render_json import render_json
from app.workflow import plan_valuation_prompt


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slug(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned[:48] or "valuation-chat"


def _default_store() -> dict:
    return {
        "active_chat_id": None,
        "chats": [],
    }


def _store_path() -> Path:
    return settings.data_cache_dir / "chat_memory.json"


class ChatWorkspaceService:
    def __init__(self, path: Path | None = None):
        self.path = path or _store_path()
        self.llm = LlmClient()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write(_default_store())

    def _read(self) -> dict:
        if not self.path.exists():
            return _default_store()
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, payload: dict) -> None:
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _find_chat(self, state: dict, chat_id: str) -> dict:
        for chat in state["chats"]:
            if chat["id"] == chat_id:
                return chat
        raise KeyError(f"Unknown chat id: {chat_id}")

    def _summary_payload(self, chat: dict) -> dict:
        latest = chat.get("current_run")
        latest_value = None
        if latest:
            latest_value = latest["ui"]["summary_metrics"][0]["trace"]["display"]
        return {
            "id": chat["id"],
            "title": chat["title"],
            "created_at": chat["created_at"],
            "updated_at": chat["updated_at"],
            "latest_value": latest_value,
            "checkpoint_count": len(chat.get("checkpoints", [])),
        }

    def _workspace_payload(self, state: dict, active_chat_id: str | None = None) -> dict:
        chat_id = active_chat_id or state.get("active_chat_id")
        active_chat = None
        if chat_id:
            active_chat = deepcopy(self._find_chat(state, chat_id))
        return {
            "active_chat_id": chat_id,
            "chats": [self._summary_payload(chat) for chat in state["chats"]],
            "active_chat": active_chat,
        }

    def get_workspace(self) -> dict:
        return self._workspace_payload(self._read())

    def reset_workspace(self) -> dict:
        state = _default_store()
        self._write(state)
        return self._workspace_payload(state)

    def _create_checkpoint(self, label: str, run_payload: dict, overrides: dict) -> dict:
        return {
            "id": str(uuid4()),
            "label": label,
            "created_at": _now(),
            "overrides": deepcopy(overrides),
            "run": deepcopy(run_payload),
        }

    def _run_model(self, workflow: dict, overrides: dict | None = None) -> dict:
        report = run_valuation(
            ticker=workflow["request"]["ticker"],
            provider=workflow["request"]["provider"],
            projection_years=workflow["request"]["projection_years"],
            style=workflow["request"]["style"],
            valuation_date=workflow["request"].get("valuation_date"),
            notes=f"{workflow['request'].get('raw_prompt', '')}\n{workflow['request'].get('notes', '')}".strip(),
            assumption_overrides=overrides or {},
        )
        report_json = json.loads(render_json(report))
        return {
            "workflow": deepcopy(workflow),
            "overrides": deepcopy(overrides or {}),
            "report": report_json,
            "ui": build_ui_payload(report),
            "updated_at": _now(),
        }

    def create_chat_from_prompt(self, prompt: str, answers: dict | None = None) -> dict:
        state = self._read()
        workflow = json.loads(render_json(plan_valuation_prompt(prompt, answers or {})))
        if workflow["status"] != "ready":
            return {
                "workflow": workflow,
                "workspace": self._workspace_payload(state),
            }

        run_payload = self._run_model(workflow)
        title = workflow["request"]["company_name"] or prompt
        chat = {
            "id": str(uuid4()),
            "title": title,
            "created_at": _now(),
            "updated_at": _now(),
            "prompt": prompt,
            "answers": answers or {},
            "messages": [
                {
                    "id": str(uuid4()),
                    "role": "user",
                    "content": prompt,
                    "created_at": _now(),
                },
                {
                    "id": str(uuid4()),
                    "role": "assistant",
                    "content": f"Built the initial DCF for {title}.",
                    "created_at": _now(),
                },
            ],
            "workflow": workflow,
            "current_run": run_payload,
            "checkpoints": [
                self._create_checkpoint("Initial model", run_payload, {}),
            ],
        }
        state["chats"].insert(0, chat)
        state["active_chat_id"] = chat["id"]
        self._write(state)
        return {
            "workflow": workflow,
            "workspace": self._workspace_payload(state),
        }

    def select_chat(self, chat_id: str) -> dict:
        state = self._read()
        self._find_chat(state, chat_id)
        state["active_chat_id"] = chat_id
        self._write(state)
        return self._workspace_payload(state)

    def _parse_percent(self, text: str) -> float | None:
        match = re.search(r"(-?\d+(?:\.\d+)?)\s*%", text)
        if match:
            return float(match.group(1)) / 100.0
        return None

    def _parse_follow_up_overrides(self, text: str, existing: dict | None = None) -> tuple[dict, list[str]]:
        overrides = deepcopy(existing or {})
        notes: list[str] = []
        lowered = text.lower()

        percent_patterns = [
            ("wacc", r"wacc(?:\s+to|\s+at|=)?\s*(-?\d+(?:\.\d+)?)\s*%"),
            ("ebit_margin", r"(?:ebit margin|margin(?:s)?)\s*(?:to|at|=)?\s*(-?\d+(?:\.\d+)?)\s*%"),
            ("terminal_growth_rate", r"(?:terminal growth|tg)\s*(?:to|at|=)?\s*(-?\d+(?:\.\d+)?)\s*%"),
            ("tax_rate", r"tax rate\s*(?:to|at|=)?\s*(-?\d+(?:\.\d+)?)\s*%"),
            ("reinvestment_rate", r"reinvestment rate\s*(?:to|at|=)?\s*(-?\d+(?:\.\d+)?)\s*%"),
            ("beta", r"beta\s*(?:to|at|=)?\s*(-?\d+(?:\.\d+)?)\b"),
        ]
        for key, pattern in percent_patterns:
            match = re.search(pattern, lowered)
            if match:
                value = float(match.group(1))
                overrides[key] = value / 100.0 if key != "beta" else value
                notes.append(f"Set {key.replace('_', ' ')} to {match.group(1)}{'%' if key != 'beta' else ''}.")

        growth_values = re.findall(r"(\d+(?:\.\d+)?)\s*%\s*(?:revenue growth|growth)", lowered)
        if growth_values:
            overrides["revenue_growth_first_year"] = float(growth_values[0]) / 100.0
            notes.append(f"Set first-year revenue growth to {growth_values[0]}%.")

        if "hyper growth" in lowered:
            overrides["revenue_growth_delta"] = max(overrides.get("revenue_growth_delta", 0.0), 0.08)
            notes.append("Applied a hyper-growth uplift to revenue growth.")
        if "lower margins" in lowered or "even lower margins" in lowered:
            overrides["ebit_margin"] = max(0.01, overrides.get("ebit_margin", 0.15) - 0.03)
            notes.append("Reduced EBIT margin by 300 bps.")
        if "higher margins" in lowered:
            overrides["ebit_margin"] = overrides.get("ebit_margin", 0.15) + 0.03
            notes.append("Increased EBIT margin by 300 bps.")
        if "higher wacc" in lowered:
            overrides["wacc"] = overrides.get("wacc", 0.09) + 0.01
            notes.append("Increased WACC by 100 bps.")
        if "lower wacc" in lowered:
            overrides["wacc"] = max(0.01, overrides.get("wacc", 0.09) - 0.01)
            notes.append("Reduced WACC by 100 bps.")

        year_match = re.search(r"(\d+)\s*year", lowered)
        if year_match:
            overrides["projection_years"] = max(1, min(10, int(year_match.group(1))))
            notes.append(f"Set projection period to {overrides['projection_years']} years.")

        return overrides, notes

    def _rebuild_chat_run(self, chat: dict, overrides: dict, label: str, assistant_message: str) -> dict:
        workflow = deepcopy(chat["workflow"])
        if "projection_years" in overrides:
            workflow["request"]["projection_years"] = overrides["projection_years"]
        run_payload = self._run_model(workflow, {k: v for k, v in overrides.items() if k != "projection_years"})
        chat["workflow"] = workflow
        chat["current_run"] = run_payload
        chat["updated_at"] = _now()
        chat["messages"].append(
            {
                "id": str(uuid4()),
                "role": "assistant",
                "content": assistant_message,
                "created_at": _now(),
            }
        )
        chat["checkpoints"].append(self._create_checkpoint(label, run_payload, overrides))
        return run_payload

    def _append_assistant_message(self, chat: dict, content: str) -> None:
        chat["updated_at"] = _now()
        chat["messages"].append(
            {
                "id": str(uuid4()),
                "role": "assistant",
                "content": content,
                "created_at": _now(),
            }
        )

    def _is_affirmative(self, message: str) -> bool:
        lowered = message.lower().strip()
        return lowered in {"yes", "y", "ok", "okay", "sure", "apply", "that works", "do it", "looks good"} or lowered.startswith(
            ("yes ", "ok ", "okay ", "sure ", "apply ")
        )

    def _is_bullish_research_request(self, message: str) -> bool:
        lowered = message.lower()
        return any(word in lowered for word in ("bullish", "upside", "optimistic", "growth story")) and any(
            word in lowered for word in ("source", "justify", "internet", "news", "report", "investor", "why", "because")
        )

    def _is_aggressive_growth_request(self, message: str) -> bool:
        lowered = message.lower()
        growth_intent = any(term in lowered for term in ("growth", "revenue", "forecast"))
        aggressive_intent = any(term in lowered for term in ("aggressive", "inflate", "inflating", "increase", "higher", "raise", "boost"))
        return growth_intent and aggressive_intent

    def _assumption_trace_map(self, chat: dict) -> dict:
        return {row["trace"]["name"]: row["trace"] for row in chat["current_run"]["ui"]["assumptions"]}

    def _company_terms(self, ticker: str, company_name: str | None) -> set[str]:
        terms = {ticker.lower()}
        for token in re.findall(r"[a-zA-Z0-9]+", company_name or ""):
            lowered = token.lower()
            if len(lowered) > 2 and lowered not in {"inc", "corp", "corporation", "company", "limited", "class"}:
                terms.add(lowered)
        return terms

    def _source_text(self, url: str) -> str:
        try:
            request = Request(url, headers={"User-Agent": "TransparentDCF/0.1 contact@example.com"})
            with urlopen(request, timeout=5) as response:
                raw = response.read(500_000).decode("utf-8", errors="ignore")
        except Exception:
            return ""
        raw = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw)
        raw = re.sub(r"(?is)<br\s*/?>|</p>|</li>|</h[1-6]>", "\n", raw)
        text = re.sub(r"(?is)<.*?>", " ", raw)
        text = html.unescape(text)
        return re.sub(r"\s+", " ", text).strip()

    def _evidence_snippets(self, text: str, terms: set[str]) -> list[str]:
        if not text:
            return []
        keywords = (
            "five year",
            "5-year",
            "long-term",
            "long term",
            "investment",
            "capital expenditure",
            "capex",
            "cloud",
            "ai",
            "artificial intelligence",
            "datacenter",
            "data center",
            "margin",
            "operating income",
            "revenue",
            "guidance",
        )
        boilerplate = (
            "outdated browser",
            "start here",
            "cookie",
            "privacy policy",
            "terms of use",
            "subscribe",
            "mother's day",
            "learn more buy",
            "accessibility",
            "shopping bag",
        )
        snippets = []
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            lowered = sentence.lower()
            if len(sentence) < 40:
                continue
            if any(term in lowered for term in boilerplate):
                continue
            has_company = any(term in lowered for term in terms)
            has_driver = any(keyword in lowered for keyword in keywords)
            if not (has_company and has_driver):
                continue
            snippets.append(sentence.strip()[:260])
            if len(snippets) == 3:
                break
        return snippets

    def _sec_latest_10k_source(self, ticker: str, company_name: str | None) -> dict | None:
        url = latest_10k_url(ticker)
        if not url:
            return None
        return {
            "title": f"{company_name or ticker.upper()} latest Form 10-K",
            "url": url,
            "publisher": "SEC EDGAR",
        }

    def _official_research_sources(self, ticker: str, company_name: str | None) -> list[dict]:
        sec_source = self._sec_latest_10k_source(ticker, company_name)
        return [sec_source] if sec_source else []

    def _score_research_source(self, source: dict, terms: set[str]) -> int:
        blob = " ".join(
            [
                source.get("title", ""),
                source.get("publisher", ""),
                source.get("url", ""),
                " ".join(source.get("snippets", [])),
            ]
        ).lower()
        score = 0
        snippets = source.get("snippets", [])
        if not snippets:
            return 0
        if any(term in blob for term in terms):
            score += 4
        long_term_terms = ("five year", "5-year", "long-term", "long term", "investment", "capex", "capital expenditure", "datacenter", "data center")
        growth_terms = ("ai", "artificial intelligence", "cloud", "azure", "revenue", "guidance", "market share", "demand")
        margin_terms = ("margin", "operating leverage", "operating income", "efficiency", "productivity")
        score += sum(2 for term in long_term_terms if term in blob)
        score += sum(1 for term in growth_terms if term in blob)
        score += sum(1 for term in margin_terms if term in blob)
        if any(term in blob for term in ("bitcoin", "crypto", "lawsuit", "trial", "elon musk", "openai legal")) and not any(term in blob for term in terms):
            score -= 5
        return score

    def _fetch_public_research_sources(self, ticker: str, company_name: str | None = None) -> list[dict]:
        sources: list[dict] = []
        terms = self._company_terms(ticker, company_name)
        if ticker.upper() == "SAMPLE":
            return []
        try:
            import yfinance as yf  # type: ignore

            stock = yf.Ticker(ticker)
            info = stock.info or {}
            company = info.get("longName") or company_name or ticker.upper()
            sources.extend(self._official_research_sources(ticker, company))
            website = info.get("website")
            if website:
                sources.append(
                    {
                        "title": f"{company} company website",
                        "url": str(website),
                        "publisher": company,
                    }
                )
            for item in (stock.news or [])[:6]:
                content = item.get("content") if isinstance(item.get("content"), dict) else {}
                title = item.get("title") or content.get("title")
                url = item.get("link") or (content.get("canonicalUrl") or {}).get("url")
                publisher = item.get("publisher") or (content.get("provider") or {}).get("displayName")
                if title and url:
                    sources.append(
                        {
                            "title": title,
                            "url": url,
                            "publisher": publisher or "Yahoo Finance news",
                        }
                    )
            sources.append(
                {
                    "title": f"{ticker.upper()} Yahoo Finance analysis and estimates",
                    "url": f"https://finance.yahoo.com/quote/{ticker.upper()}/analysis",
                    "publisher": "Yahoo Finance",
                }
            )
        except Exception:
            pass

        enriched = []
        seen_urls = set()
        for source in sources:
            if source["url"] in seen_urls:
                continue
            seen_urls.add(source["url"])
            text = self._source_text(source["url"])
            source["snippets"] = self._evidence_snippets(text, terms)
            source["score"] = self._score_research_source(source, terms)
            enriched.append(source)
        enriched.sort(key=lambda item: item.get("score", 0), reverse=True)
        return [source for source in enriched if source.get("score", 0) >= 5 and source.get("snippets")][:5]

    def _research_adjustments(self, sources: list[dict], current_growth: float, current_margin: float, current_terminal_growth: float) -> tuple[dict, list[str]]:
        blob = " ".join(
            [source.get("title", "") + " " + " ".join(source.get("snippets", [])) for source in sources]
        ).lower()
        growth_delta = 0.01
        margin_delta = 0.0
        terminal_delta = 0.0
        reasons = []

        if any(term in blob for term in ("ai", "artificial intelligence", "cloud", "azure", "demand", "market share")):
            growth_delta += 0.01
            reasons.append("multi-year AI/cloud demand supports a higher near-term revenue trajectory")
        if any(term in blob for term in ("five year", "5-year", "long-term", "long term", "investment", "datacenter", "data center", "capex", "capital expenditure")):
            terminal_delta += 0.005
            reasons.append("long-duration investment language supports a modest terminal-growth uplift, not just a one-year bump")
        if any(term in blob for term in ("operating leverage", "margin", "efficiency", "productivity", "operating income")):
            margin_delta += 0.02
            reasons.append("margin/operating-leverage evidence supports some EBIT margin expansion")
        if any(term in blob for term in ("capex", "capital expenditure", "datacenter", "data center")):
            margin_delta = max(0.0, margin_delta - 0.01)
            reasons.append("large infrastructure investment can pressure near-term FCF/margins, so margin uplift is capped")

        if not reasons:
            reasons.append("no quote-bearing long-term operating evidence was available, so the proposal is deliberately conservative and should not be treated as source-supported")

        return (
            {
                "revenue_growth_first_year": min(current_growth + growth_delta, 0.35),
                "ebit_margin": min(current_margin + margin_delta, 0.75),
                "terminal_growth_rate": min(current_terminal_growth + terminal_delta, 0.035),
            },
            reasons,
        )

    def _propose_bullish_case(self, chat: dict, message: str) -> bool:
        if not self._is_bullish_research_request(message):
            return False

        workflow_request = chat["workflow"]["request"]
        ticker = workflow_request["ticker"]
        traces = self._assumption_trace_map(chat)
        current_growth = float(traces["revenue_growth_year_1"]["value"])
        current_margin = float(traces["ebit_margin"]["value"])
        current_terminal_growth = float(traces["terminal_growth_rate"]["value"])

        company_name = workflow_request.get("company_name")
        research_sources = self._fetch_public_research_sources(ticker, company_name)
        proposed, reasons = self._research_adjustments(research_sources, current_growth, current_margin, current_terminal_growth)
        proposed_growth = proposed["revenue_growth_first_year"]
        proposed_margin = proposed["ebit_margin"]
        proposed_terminal = proposed["terminal_growth_rate"]
        stored_sources = chat["current_run"]["report"]["result"]["financials"].get("sources", [])
        chat["pending_model_change"] = {
            "created_at": _now(),
            "label": "Evidence-based bullish case",
            "overrides": proposed,
            "research_sources": research_sources,
            "prompt": message,
        }

        if research_sources:
            source_blocks = []
            for source in research_sources[:4]:
                snippets = source.get("snippets", [])
                evidence = " | ".join(f'"{snippet}"' for snippet in snippets[:2])
                source_blocks.append(f"- {source['title']} ({source['publisher']}): {source['url']}\n  Evidence: {evidence}")
            source_lines = "\n".join(source_blocks)
            source_intro = "I filtered for company-relevant, long-term operating evidence and found these sources:"
        else:
            fallback_links = [source.get("url") for source in stored_sources if source.get("url")]
            source_lines = "\n".join(f"- {url}" for url in fallback_links) or "- No fresh news links were available from the installed data providers during this run."
            source_intro = "I could not fetch enough quote-bearing, company-specific long-term evidence in this local run. I am not going to pretend generic headlines are support; the only reliable source currently in the model is:"

        reason_lines = "\n".join(f"- {reason}" for reason in reasons)

        answer = (
            f"{source_intro}\n{source_lines}\n\n"
            f"Finance read-through:\n{reason_lines}\n\n"
            "A reasonable evidence-weighted bullish case would be: "
            f"move year-1 revenue growth from {current_growth:.2%} to {proposed_growth:.2%} "
            f"({(proposed_growth - current_growth) * 10_000:+.0f} bps), "
            f"move EBIT margin from {current_margin:.2%} to {proposed_margin:.2%} "
            f"({(proposed_margin - current_margin) * 10_000:+.0f} bps), "
            f"and move terminal growth from {current_terminal_growth:.2%} to {proposed_terminal:.2%} "
            f"({(proposed_terminal - current_terminal_growth) * 10_000:+.0f} bps). "
            "This treats the bullish evidence as an upside operating case, not as guaranteed guidance.\n\n"
            "Does this work for you, or do you want to change the growth, margin, or terminal-growth uplift before I apply it?"
        )
        self._append_assistant_message(chat, answer)
        return True

    def _apply_pending_model_change(self, chat: dict, current_overrides: dict, message: str) -> bool:
        pending = chat.get("pending_model_change")
        if not pending or not self._is_affirmative(message):
            return False

        overrides = deepcopy(current_overrides)
        overrides.update(pending.get("overrides", {}))
        chat.pop("pending_model_change", None)
        self._rebuild_chat_run(
            chat,
            overrides,
            pending.get("label", "Confirmed scenario"),
            "Applied the evidence-based scenario we discussed. The dashboard now reflects the confirmed growth, margin, and terminal-growth changes.",
        )
        return True

    def _growth_path(self, chat: dict) -> list[float]:
        path = []
        for row in chat["current_run"]["ui"].get("projection_rows", []):
            value = row.get("cells", {}).get("revenue_growth", {}).get("value")
            if isinstance(value, (int, float)):
                path.append(float(value))
        return path

    def _analyst_growth_context(self, chat: dict) -> dict:
        build = (chat["current_run"]["ui"].get("assumption_policy") or {}).get("revenue_build") or {}
        reports = build.get("analyst_reports") or []
        selected = build.get("selected_analyst_report") or {}
        selected_profile = selected.get("profile") or {}
        analyst_curve = [float(value) for value in selected_profile.get("analyst_curve", []) if isinstance(value, (int, float))]
        estimate_rates = [
            float(estimate["growth_rate"])
            for report in reports
            for estimate in report.get("estimates", [])
            if isinstance(estimate.get("growth_rate"), (int, float))
        ]
        attempted = []
        for report in reports[:1]:
            attempted.extend(report.get("source_attempts", [])[:4])
        source_summaries = [
            f"{attempt.get('title')} ({attempt.get('status')}, {attempt.get('estimate_count', 0)} numbers parsed)"
            for attempt in attempted
            if attempt.get("title")
        ]
        return {
            "build": build,
            "selected_title": selected.get("title"),
            "selected_url": selected.get("url"),
            "analyst_curve": analyst_curve,
            "estimate_rates": estimate_rates,
            "source_summaries": source_summaries,
        }

    def _apply_aggressive_growth_case(self, chat: dict, current_overrides: dict, message: str) -> bool:
        if not self._is_aggressive_growth_request(message):
            return False

        current_path = self._growth_path(chat)
        if not current_path:
            return False

        context = self._analyst_growth_context(chat)
        analyst_rates = context["analyst_curve"] or context["estimate_rates"]
        analyst_high = max(analyst_rates) if analyst_rates else None
        current_first = current_path[0]
        if analyst_high is not None and analyst_high > current_first:
            uplift = max(0.015, min(0.04, (analyst_high - current_first) * 0.50))
            evidence_note = (
                f"The scraped analyst data contains an upside growth marker around {analyst_high:.2%}, "
                "so I used half of that gap as the model uplift instead of jumping all the way to the highest scrape."
            )
        else:
            uplift = 0.02
            evidence_note = (
                "The scraped analyst set did not provide a clearly higher usable growth curve than the current model, "
                "so I used a measured +200 bps growth uplift rather than inventing an unsupported aggressive case."
            )

        overrides = deepcopy(current_overrides)
        overrides["revenue_growth_delta"] = overrides.get("revenue_growth_delta", 0.0) + uplift
        updated_path = [growth + uplift for growth in current_path]

        source_lines = context["source_summaries"]
        if context["selected_title"]:
            source_lines.insert(0, f"Selected analyst profile: {context['selected_title']} ({context.get('selected_url') or 'source URL unavailable'})")
        if not source_lines:
            source_lines = ["No parsed analyst report source was strong enough to quote; this is a deliberately modest growth-only upside case."]

        message_lines = [
            "I made the case more aggressive by increasing the forecast-year revenue growth path, using the analyst/scraped growth context already in the model rather than asking you for raw bps.",
            "",
            f"Applied change: +{uplift * 10_000:.0f} bps to each explicit forecast-year revenue growth rate.",
            f"Growth path before: {', '.join(f'{value:.2%}' for value in current_path)}.",
            f"Growth path after: {', '.join(f'{value:.2%}' for value in updated_path)}.",
            "",
            f"Why this is reasonable: {evidence_note}",
            "Sources considered:",
            *[f"- {line}" for line in source_lines[:5]],
            "",
            "I left WACC, margins, reinvestment, and terminal growth unchanged because your instruction targeted growth numbers specifically. That keeps the change aggressive but still isolated and auditable.",
        ]
        self._rebuild_chat_run(chat, overrides, "Aggressive growth case", "\n".join(message_lines))
        return True

    def _summarize_assumptions(self, chat: dict) -> str:
        traces = self._assumption_trace_map(chat)
        return (
            "Current core assumptions are: "
            f"year-1 revenue growth {traces['revenue_growth_year_1']['display']}, "
            f"EBIT margin {traces['ebit_margin']['display']}, "
            f"tax rate {traces['tax_rate']['display']}, "
            f"reinvestment rate {traces['reinvestment_rate']['display']}, "
            f"WACC {traces['wacc']['display']}, and "
            f"terminal growth {traces['terminal_growth_rate']['display']}."
        )

    def _answer_year_question(self, chat: dict, year: int) -> str | None:
        result = chat["current_run"]["report"]["result"]
        financials = result["financials"]
        historical = financials["historical"]
        if year in historical["years"]:
            index = historical["years"].index(year)
            revenue = historical["revenue"][index]
            sources = ", ".join(source["name"] for source in financials.get("sources", []))
            return (
                f"Revenue for {year} is treated as historical input at {revenue:,.0f}. "
                f"It comes from the fetched company financials, sourced from {sources or 'the selected provider'}."
            )

        for row in result["projection_table"]:
            if row["year"] == year:
                growth_index = row["year"] - historical["years"][-1]
                traces = {item["trace"]["name"]: item["trace"] for item in chat["current_run"]["ui"]["assumptions"]}
                growth_key = f"revenue_growth_year_{growth_index}"
                growth = traces.get(growth_key, {}).get("display", f"{row['revenue_growth']:.2%}")
                return (
                    f"Revenue for {year} is a projected value of {row['revenue']:,.0f}. "
                    f"It is built from the prior year's revenue using the {growth} growth assumption for that year."
                )
        return None

    def _answer_question(self, chat: dict, message: str) -> str | None:
        lowered = message.lower().strip()
        if not lowered.endswith("?") and not lowered.startswith(("what", "how", "why", "which", "where", "when")):
            return None

        financials = chat["current_run"]["report"]["result"]["financials"]
        primary_source = financials.get("sources", [{}])[0] if financials.get("sources") else {}

        if "assumption" in lowered:
            return self._summarize_assumptions(chat)

        if "wacc" in lowered:
            traces = {row["trace"]["name"]: row["trace"] for row in chat["current_run"]["ui"]["assumptions"]}
            wacc = traces["wacc"]
            return f"WACC is {wacc['display']}. Method: {wacc['method']}. Reasoning: {wacc['reasoning']}"

        if "margin" in lowered:
            traces = {row["trace"]["name"]: row["trace"] for row in chat["current_run"]["ui"]["assumptions"]}
            margin = traces["ebit_margin"]
            return f"EBIT margin is {margin['display']}. It comes from {margin['method']} and is explained as: {margin['reasoning']}"

        if "revenue" in lowered:
            year_match = re.search(r"\b(19|20)\d{2}\b", lowered)
            if year_match:
                answer = self._answer_year_question(chat, int(year_match.group(0)))
                if answer:
                    return answer
            return "Revenue assumptions fade from historical growth toward terminal growth. You can click the question mark next to any revenue-related number for the exact source and logic."

        if "link" in lowered or "url" in lowered:
            source_name = primary_source.get("name", "the selected data provider")
            source_url = primary_source.get("url")
            if source_url:
                return f"The main source link for this dataset is {source_name}: {source_url}"
            return f"This run used {source_name}, but there is no direct URL stored for that source."

        if "source" in lowered or "where did" in lowered or "how did you get" in lowered:
            source_name = primary_source.get("name", "the selected data provider")
            source_url = primary_source.get("url")
            if source_url:
                return f"Historical values in this run were sourced from {source_name}. Source URL: {source_url}"
            return "Use the question mark next to any number to see its source, method, reasoning, and any timing warnings. If you want, ask about a specific field like WACC, revenue 2025, or tax rate."

        return None

    def _llm_chat_result(self, chat: dict, message: str):
        if not self.llm.is_configured():
            return None
        try:
            return self.llm.grounded_chat(
                message=message,
                workflow=chat["workflow"],
                run_payload=chat["current_run"],
                recent_messages=chat["messages"],
            )
        except Exception:
            return None

    def chat_follow_up(self, chat_id: str, message: str) -> dict:
        state = self._read()
        chat = self._find_chat(state, chat_id)
        chat["messages"].append(
            {
                "id": str(uuid4()),
                "role": "user",
                "content": message,
                "created_at": _now(),
            }
        )
        current_overrides = deepcopy(chat["current_run"].get("overrides", {}))
        if self._apply_pending_model_change(chat, current_overrides, message):
            state["active_chat_id"] = chat_id
            self._write(state)
            return self._workspace_payload(state, chat_id)

        if self._propose_bullish_case(chat, message):
            state["active_chat_id"] = chat_id
            self._write(state)
            return self._workspace_payload(state, chat_id)

        if self._apply_aggressive_growth_case(chat, current_overrides, message):
            state["active_chat_id"] = chat_id
            self._write(state)
            return self._workspace_payload(state, chat_id)

        llm_result = self._llm_chat_result(chat, message)

        if llm_result is not None and llm_result.action == "model_change" and llm_result.overrides:
            overrides = deepcopy(current_overrides)
            overrides.update(llm_result.overrides)
            self._rebuild_chat_run(
                chat,
                overrides,
                "Follow-up scenario",
                llm_result.answer or "Updated the model based on your follow-up.",
            )
        elif llm_result is not None and llm_result.action in {"answer", "clarify"}:
            self._append_assistant_message(
                chat,
                llm_result.answer or "I reviewed the current model, but I need a bit more detail to help with that request.",
            )
        else:
            overrides, notes = self._parse_follow_up_overrides(message, current_overrides)
            model_changed = overrides != current_overrides
            if model_changed:
                self._rebuild_chat_run(
                    chat,
                    overrides,
                    "Follow-up scenario",
                    "Updated the model based on your follow-up: " + " ".join(notes),
                )
            else:
                answer = self._answer_question(chat, message)
                if answer is None:
                    if self.llm.is_configured():
                        answer = "I couldn't ground that request strongly enough to answer it safely. Ask about a specific assumption, source, year, or tell me what to change in the model."
                    else:
                        answer = "I didn't detect a model change in that message. Ask me about assumptions, sources, or a specific year, or tell me what to change in the model. To enable grounded LLM answers, set OPENAI_API_KEY."
                self._append_assistant_message(chat, answer)
        state["active_chat_id"] = chat_id
        self._write(state)
        return self._workspace_payload(state, chat_id)

    def restore_checkpoint(self, chat_id: str, checkpoint_id: str) -> dict:
        state = self._read()
        chat = self._find_chat(state, chat_id)
        checkpoint = next(item for item in chat["checkpoints"] if item["id"] == checkpoint_id)
        chat["current_run"] = deepcopy(checkpoint["run"])
        chat["updated_at"] = _now()
        chat["messages"].append(
            {
                "id": str(uuid4()),
                "role": "assistant",
                "content": f"Restored checkpoint: {checkpoint['label']}.",
                "created_at": _now(),
            }
        )
        state["active_chat_id"] = chat_id
        self._write(state)
        return self._workspace_payload(state, chat_id)

    def update_model_controls(self, chat_id: str, overrides: dict) -> dict:
        state = self._read()
        chat = self._find_chat(state, chat_id)
        current = deepcopy(chat["current_run"].get("overrides", {}))
        current.update({k: v for k, v in overrides.items() if v is not None and v != ""})
        cleaned = {}
        for key, value in current.items():
            if key == "projection_years":
                cleaned[key] = int(value)
            else:
                cleaned[key] = float(value)
        self._rebuild_chat_run(
            chat,
            cleaned,
            "Manual control edit",
            "Applied direct model control edits from the workspace panel.",
        )
        state["active_chat_id"] = chat_id
        self._write(state)
        return self._workspace_payload(state, chat_id)
