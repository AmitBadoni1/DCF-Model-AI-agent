from __future__ import annotations

from dataclasses import dataclass, asdict
import re


@dataclass(frozen=True)
class CanonicalAssumptionIntent:
    scenario_key: str
    revenue_growth_bucket: str
    risk_bucket: str
    terminal_growth_bucket: str
    growth_policy_bps: int
    wacc_policy_bps: int
    terminal_growth_policy_bps: int
    matched_signals: list[str]
    stability_note: str

    def to_dict(self) -> dict:
        return asdict(self)


def canonicalize_assumption_intent(text: str = "", style: str = "base") -> CanonicalAssumptionIntent:
    lowered = text.lower()
    signals: list[str] = []

    high_growth_terms = (
        "very high growth",
        "high growth",
        "hyper growth",
        "ai gives",
        "ai will give",
        "ai return",
        "ai returns",
        "artificial intelligence",
        "massive growth",
        "huge growth",
    )
    optimistic_terms = ("bullish", "optimistic", "upside", "strong growth", "growth case")
    conservative_terms = ("conservative", "bear", "downside", "low growth", "slower growth")
    risk_up_terms = ("risky", "uncertain", "volatile", "higher risk")

    if any(term in lowered for term in high_growth_terms):
        signals.append("high_growth_language")
        if "ai" in lowered or "artificial intelligence" in lowered:
            signals.append("ai_growth_driver")
        return CanonicalAssumptionIntent(
            scenario_key="high_growth",
            revenue_growth_bucket="high",
            risk_bucket="base",
            terminal_growth_bucket="upper_stable",
            growth_policy_bps=300,
            wacc_policy_bps=0,
            terminal_growth_policy_bps=25,
            matched_signals=signals,
            stability_note=(
                "High-growth wording and AI-high-return wording intentionally map to the same policy bucket. "
                "The model changes only if the prompt changes the scenario bucket, not because of phrasing."
            ),
        )

    if any(term in lowered for term in conservative_terms) or style == "conservative":
        signals.append("conservative_language")
        return CanonicalAssumptionIntent(
            scenario_key="conservative",
            revenue_growth_bucket="low",
            risk_bucket="higher",
            terminal_growth_bucket="lower_stable",
            growth_policy_bps=-150,
            wacc_policy_bps=50,
            terminal_growth_policy_bps=-25,
            matched_signals=signals,
            stability_note="Conservative/downside phrasing maps to a lower-growth, higher-discount-rate policy bucket.",
        )

    if any(term in lowered for term in optimistic_terms) or style == "optimistic":
        signals.append("optimistic_language")
        return CanonicalAssumptionIntent(
            scenario_key="optimistic_growth",
            revenue_growth_bucket="above_base",
            risk_bucket="base",
            terminal_growth_bucket="base",
            growth_policy_bps=150,
            wacc_policy_bps=0,
            terminal_growth_policy_bps=0,
            matched_signals=signals,
            stability_note="Generic bullish/optimistic phrasing maps to a moderate upside bucket unless the prompt clearly asks for very high growth.",
        )

    if any(term in lowered for term in risk_up_terms):
        signals.append("risk_language")
        return CanonicalAssumptionIntent(
            scenario_key="risk_adjusted_base",
            revenue_growth_bucket="base",
            risk_bucket="higher",
            terminal_growth_bucket="base",
            growth_policy_bps=0,
            wacc_policy_bps=50,
            terminal_growth_policy_bps=0,
            matched_signals=signals,
            stability_note="Risk language changes WACC through a bounded policy adjustment without changing the growth curve.",
        )

    signals.extend(re.findall(r"\b(?:base|baseline)\b", lowered) or ["base_case"])
    return CanonicalAssumptionIntent(
        scenario_key="base",
        revenue_growth_bucket="base",
        risk_bucket="base",
        terminal_growth_bucket="base",
        growth_policy_bps=0,
        wacc_policy_bps=0,
        terminal_growth_policy_bps=0,
        matched_signals=signals,
        stability_note="No strong scenario language was detected, so the model uses the base policy bucket.",
    )
