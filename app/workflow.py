from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import re

from app.pipeline import run_valuation


STYLE_ALIASES = {
    "base": "base",
    "baseline": "base",
    "conservative": "conservative",
    "bear": "conservative",
    "downside": "conservative",
    "optimistic": "optimistic",
    "bull": "optimistic",
    "upside": "optimistic",
}

COMPANY_ALIASES = {
    "sample": ("SAMPLE", "Sample Corporation"),
}


@dataclass(frozen=True)
class ClarificationQuestion:
    question_id: str
    label: str
    prompt: str
    placeholder: str = ""
    default_value: str = ""
    required: bool = True


@dataclass(frozen=True)
class ResolvedValuationRequest:
    raw_prompt: str
    ticker: str = "SAMPLE"
    company_name: str = "Sample Corporation"
    provider: str = "sample"
    projection_years: int = 5
    style: str = "base"
    valuation_date: str | None = None
    event_context: str | None = None
    notes: str = ""
    pending_fields: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ClarificationPlan:
    status: str
    summary: str
    request: ResolvedValuationRequest
    questions: list[ClarificationQuestion]


def _extract_years(prompt: str) -> int | None:
    match = re.search(r"\b(\d{1,2})\s*[- ]?year", prompt.lower())
    if not match:
        return None
    return max(1, min(10, int(match.group(1))))


def _extract_style(prompt: str) -> str | None:
    lowered = prompt.lower()
    for key, value in STYLE_ALIASES.items():
        if re.search(rf"\b{re.escape(key)}\b", lowered):
            return value
    return None


def _extract_date(text: str) -> str | None:
    match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if match:
        return match.group(1)
    return None


def _resolve_company(prompt: str) -> tuple[str | None, str | None]:
    lowered = prompt.lower()
    for alias, (ticker, company_name) in COMPANY_ALIASES.items():
        if alias in lowered:
            return ticker, company_name

    ticker_match = re.search(r"\b([A-Z][A-Z0-9.-]{0,11})\b", prompt)
    if ticker_match:
        ticker = ticker_match.group(1).upper()
        return ticker, ticker

    target_match = re.search(
        r"\b(?:value|valuate|analyze)\s+(.+?)(?:\s+before|\s+as of|\s+using|\s+with|$)",
        lowered,
    )
    if target_match:
        company = target_match.group(1).strip(" .,")
        if company:
            return None, company.title()
    return None, None


def _resolve_ticker_from_company_name(company_name: str | None) -> tuple[str | None, str | None]:
    if not company_name:
        return None, None
    try:
        import yfinance as yf  # type: ignore

        search = yf.Search(company_name, max_results=5)
        quotes = getattr(search, "quotes", []) or []
    except Exception:
        return None, None

    for quote in quotes:
        symbol = str(quote.get("symbol") or "").upper()
        quote_type = str(quote.get("quoteType") or quote.get("typeDisp") or "").upper()
        if not symbol or quote_type not in {"EQUITY", "STOCK"}:
            continue
        resolved_name = quote.get("longname") or quote.get("shortname") or company_name
        return symbol, str(resolved_name)
    return None, None


def _infer_provider(prompt: str, ticker: str | None) -> str:
    lowered = prompt.lower()
    if "sample" in lowered or "demo" in lowered:
        return "sample"
    if "blended" in lowered or "reconcile" in lowered or "cross-check" in lowered or "cross check" in lowered:
        return "blended"
    if "alpha" in lowered or "alpha vantage" in lowered:
        return "alphavantage"
    if "yahoo" in lowered:
        return "yahoo"
    if ticker and ticker != "SAMPLE":
        return "yahoo"
    return "sample"


def _with_answers(base: ResolvedValuationRequest, answers: dict[str, str] | None) -> ResolvedValuationRequest:
    if not answers:
        return base

    freeform = (answers.get("freeform") or "").strip()
    merged_answers = dict(answers)
    if freeform:
        ticker, company_name = _resolve_company(freeform)
        if ticker and "ticker" not in merged_answers:
            merged_answers["ticker"] = ticker
        if company_name and "company_name" not in merged_answers:
            merged_answers["company_name"] = company_name
        date_value = _extract_date(freeform)
        if date_value and "valuation_date" not in merged_answers:
            merged_answers["valuation_date"] = date_value
        style_value = _extract_style(freeform)
        if style_value and "style" not in merged_answers:
            merged_answers["style"] = style_value
        years_value = _extract_years(freeform)
        if years_value and "projection_years" not in merged_answers:
            merged_answers["projection_years"] = str(years_value)
        if "notes" not in merged_answers:
            merged_answers["notes"] = freeform

    ticker = (merged_answers.get("ticker") or base.ticker or "SAMPLE").strip().upper()
    company_name = (merged_answers.get("company_name") or base.company_name or ticker).strip()
    provider = (merged_answers.get("provider") or base.provider or "sample").strip().lower()
    style = (merged_answers.get("style") or base.style or "base").strip().lower()
    years_raw = (merged_answers.get("projection_years") or str(base.projection_years)).strip()
    valuation_date = (merged_answers.get("valuation_date") or base.valuation_date or "").strip() or None
    notes = (merged_answers.get("notes") or base.notes or "").strip()

    try:
        projection_years = max(1, min(10, int(years_raw)))
    except ValueError:
        projection_years = base.projection_years

    return ResolvedValuationRequest(
        raw_prompt=base.raw_prompt,
        ticker=ticker,
        company_name=company_name,
        provider=provider,
        projection_years=projection_years,
        style=style if style in {"base", "conservative", "optimistic"} else base.style,
        valuation_date=valuation_date,
        event_context=base.event_context,
        notes=notes,
        pending_fields=[],
    )


def plan_valuation_prompt(prompt: str, answers: dict[str, str] | None = None) -> ClarificationPlan:
    lowered = prompt.lower()
    inferred: dict[str, str | int | None] = {
        "projection_years": _extract_years(prompt) or 5,
        "style": _extract_style(prompt) or "base",
        "valuation_date": _extract_date(prompt),
        "event_context": None,
    }

    ticker, company_name = _resolve_company(prompt)
    if not ticker and company_name:
        ticker, resolved_name = _resolve_ticker_from_company_name(company_name)
        company_name = resolved_name or company_name
    inferred["ticker"] = inferred.get("ticker") or ticker or "SAMPLE"
    inferred["company_name"] = inferred.get("company_name") or company_name or "Sample Corporation"
    inferred["provider"] = _infer_provider(prompt, inferred["ticker"])

    resolved = ResolvedValuationRequest(
        raw_prompt=prompt,
        ticker=str(inferred["ticker"]),
        company_name=str(inferred["company_name"]),
        provider=str(inferred["provider"]),
        projection_years=int(inferred["projection_years"]),
        style=str(inferred["style"]),
        valuation_date=inferred["valuation_date"] if isinstance(inferred["valuation_date"], str) else None,
        event_context=inferred["event_context"] if isinstance(inferred["event_context"], str) else None,
    )
    resolved = _with_answers(resolved, answers)

    questions: list[ClarificationQuestion] = []
    pending_fields: list[str] = []

    if resolved.ticker == "SAMPLE" and "sample" not in lowered and not answers:
        pending_fields.append("ticker")
        questions.append(
            ClarificationQuestion(
                question_id="ticker",
                label="Ticker",
                prompt="Which public ticker should we value?",
                placeholder="Example: AAPL, BRK-B, SHOP.TO",
                default_value="",
            )
        )

    if "before" in lowered or "as of" in lowered or resolved.valuation_date:
        if not resolved.valuation_date:
            pending_fields.append("valuation_date")
        questions.append(
            ClarificationQuestion(
                question_id="valuation_date",
                label="Valuation date",
                prompt="What date should the model anchor to? Use YYYY-MM-DD.",
                placeholder="2022-04-13",
                default_value=resolved.valuation_date or "",
            )
        )

    if "style" not in (answers or {}) and _extract_style(prompt) is None:
        questions.append(
            ClarificationQuestion(
                question_id="style",
                label="Scenario",
                prompt="Which scenario should we use for the assumptions?",
                placeholder="base | conservative | optimistic",
                default_value=resolved.style,
                required=False,
            )
        )

    if "projection_years" not in (answers or {}) and _extract_years(prompt) is None:
        questions.append(
            ClarificationQuestion(
                question_id="projection_years",
                label="Projection years",
                prompt="How many forecast years should the DCF use?",
                placeholder="5",
                default_value=str(resolved.projection_years),
                required=False,
            )
        )

    if "notes" not in (answers or {}):
        questions.append(
            ClarificationQuestion(
                question_id="notes",
                label="Overrides",
                prompt="Any special instructions for the model assumptions?",
                placeholder="Optional: use conservative margin fade, ignore post-event price spike, etc.",
                default_value=resolved.notes,
                required=False,
            )
        )

    resolved = ResolvedValuationRequest(
        raw_prompt=resolved.raw_prompt,
        ticker=resolved.ticker,
        company_name=resolved.company_name,
        provider=resolved.provider,
        projection_years=resolved.projection_years,
        style=resolved.style,
        valuation_date=resolved.valuation_date,
        event_context=resolved.event_context,
        notes=resolved.notes,
        pending_fields=pending_fields,
    )

    status = "ready" if not pending_fields else "needs_clarification"
    if status == "ready":
        summary = (
            f"Ready to build a {resolved.style} {resolved.projection_years}-year DCF for "
            f"{resolved.company_name} ({resolved.ticker})"
        )
        if resolved.valuation_date:
            summary += f" as of {resolved.valuation_date}"
        if resolved.event_context:
            summary += f", interpreted as {resolved.event_context}"
    else:
        summary = "I parsed the request, but I still need a couple of details before building the model."

    return ClarificationPlan(status=status, summary=summary, request=resolved, questions=questions)


def run_prompt_valuation(prompt: str, answers: dict[str, str] | None = None):
    plan = plan_valuation_prompt(prompt, answers)
    if plan.status != "ready":
        return plan
    return run_valuation(
        ticker=plan.request.ticker,
        provider=plan.request.provider,
        projection_years=plan.request.projection_years,
        style=plan.request.style,
        valuation_date=plan.request.valuation_date,
        notes=f"{plan.request.raw_prompt}\n{plan.request.notes}".strip(),
    )


def today_iso() -> str:
    return date.today().isoformat()
