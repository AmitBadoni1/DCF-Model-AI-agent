from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

from app.assumptions.constraints import clamp
from app.core.config import settings
from app.data.models import CompanyFinancials
from app.data.sec import latest_10k_url


_ANALYST_SOURCE_VERSION = 2


@dataclass(frozen=True)
class RevenueSegment:
    name: str
    weight: float
    growth_rate: float
    rationale: str
    source: str


@dataclass(frozen=True)
class RevenueEvent:
    year: int
    uplift_bps: int
    title: str
    evidence: str
    url: str | None


@dataclass(frozen=True)
class RevenueGrowthBuild:
    industry_growth_rate: float
    industry_label: str
    segment_growth_rate: float
    historical_cagr: float
    blended_anchor_growth: float
    self_computed_growth_rates: list[float]
    year_growth_rates: list[float]
    segments: list[RevenueSegment]
    events: list[RevenueEvent]
    sources: list[dict]
    selected_analyst_report: dict | None
    analyst_reports: list[dict]
    reasoning_by_year: list[str]
    stability_note: str

    def to_dict(self) -> dict:
        return asdict(self)


def _cache_path(ticker: str) -> Path:
    root = settings.data_cache_dir / "revenue_research"
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{ticker.upper()}.json"


def _read_url(url: str) -> str:
    try:
        request = Request(url, headers={"User-Agent": "TransparentDCF/0.1 contact@example.com"})
        with urlopen(request, timeout=5) as response:
            raw = response.read(650_000).decode("utf-8", errors="ignore")
    except Exception:
        return ""
    raw = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw)
    raw = re.sub(r"(?is)<br\s*/?>|</p>|</li>|</h[1-6]>", "\n", raw)
    text = re.sub(r"(?is)<.*?>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _read_url_text_and_html(url: str) -> tuple[str, str]:
    try:
        request = Request(url, headers={"User-Agent": "TransparentDCF/0.1 contact@example.com"})
        with urlopen(request, timeout=8) as response:
            raw = response.read(900_000).decode("utf-8", errors="ignore")
    except Exception:
        return "", ""
    stripped = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw)
    stripped = re.sub(r"(?is)<br\s*/?>|</p>|</li>|</h[1-6]>|</t[dh]>|</tr>", "\n", stripped)
    text = re.sub(r"(?is)<.*?>", " ", stripped)
    return re.sub(r"\s+", " ", html.unescape(text)).strip(), raw


def _industry_growth(sector: str | None, industry: str | None) -> tuple[float, str]:
    text = f"{sector or ''} {industry or ''}".lower()
    if "semiconductor" in text:
        return 0.08, "Semiconductor industry benchmark"
    if "software" in text or "cloud" in text or "information technology" in text:
        return 0.07, "Software/cloud industry benchmark"
    if "consumer electronic" in text or "hardware" in text:
        return 0.04, "Consumer electronics hardware benchmark"
    if "internet" in text or "advertising" in text:
        return 0.06, "Digital advertising / internet platform benchmark"
    if "retail" in text or "commerce" in text:
        return 0.045, "Retail/e-commerce industry benchmark"
    if "automobile" in text or "auto" in text:
        return 0.055, "Automotive / EV industry benchmark"
    return 0.045, "Broad market revenue growth benchmark"


def _fallback_segments(sector: str | None, industry: str | None, industry_growth_rate: float) -> list[RevenueSegment]:
    label = " / ".join(part for part in [sector, industry] if part) or "Company revenue"
    return [
        RevenueSegment(
            label,
            1.0,
            industry_growth_rate,
            "Revenue is modeled as a company-level segment tied to the available sector and industry context.",
            "sector_industry_framework",
        )
    ]


def _sentence_evidence(text: str, ticker: str, company_name: str, projection_years: int) -> list[RevenueEvent]:
    current_year = datetime.now(timezone.utc).year
    company_terms = {ticker.lower(), *[term.lower() for term in re.findall(r"[A-Za-z0-9]+", company_name) if len(term) > 2]}
    events: list[RevenueEvent] = []
    event_terms = ("launch", "new product", "roadmap", "plan", "investment", "expand", "expansion", "ai", "artificial intelligence", "data center", "datacenter")
    revenue_terms = ("revenue", "sales", "growth", "demand", "customers", "installed base", "market")
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        lowered = sentence.lower()
        if len(sentence) < 50 or not any(term in lowered for term in company_terms):
            continue
        if not any(term in lowered for term in event_terms) or not any(term in lowered for term in revenue_terms):
            continue
        year_match = re.search(r"\b(20[2-3]\d)\b", sentence)
        year = int(year_match.group(1)) if year_match else current_year + 1
        if year < current_year or year > current_year + projection_years:
            continue
        uplift = 100 if any(term in lowered for term in ("launch", "new product", "roadmap")) else 75
        if any(term in lowered for term in ("data center", "datacenter", "investment")):
            uplift = min(uplift, 75)
        events.append(
            RevenueEvent(
                year=year,
                uplift_bps=uplift,
                title="Source-backed revenue event",
                evidence=sentence.strip()[:260],
                url=None,
            )
        )
        if len(events) == 4:
            break
    return events


def _candidate_analyst_sources(ticker: str) -> list[dict]:
    symbol = ticker.upper()
    lower_symbol = symbol.lower()
    sources = [
        {
            "title": f"{symbol} Yahoo Finance analyst estimates",
            "url": f"https://finance.yahoo.com/quote/{symbol}/analysis",
            "type": "analyst_report",
        },
        {
            "title": f"{symbol} StockAnalysis forecast",
            "url": f"https://stockanalysis.com/stocks/{lower_symbol}/forecast/",
            "type": "analyst_report",
        },
        {
            "title": f"{symbol} MarketWatch analyst estimates",
            "url": f"https://www.marketwatch.com/investing/stock/{lower_symbol}/analystestimates",
            "type": "analyst_report",
        },
        {
            "title": f"{symbol} Nasdaq analyst research",
            "url": f"https://www.nasdaq.com/market-activity/stocks/{lower_symbol}/analyst-research",
            "type": "analyst_report",
        },
    ]
    return sources


def _company_terms(ticker: str, company_name: str) -> set[str]:
    terms = {ticker.lower()}
    for token in re.findall(r"[A-Za-z0-9]+", company_name):
        lowered = token.lower()
        if len(lowered) > 2 and lowered not in {"inc", "corp", "corporation", "company", "class", "limited", "plc"}:
            terms.add(lowered)
    return terms


def _extract_growth_table_estimates(text: str, projection_years: int) -> list[dict]:
    current_year = datetime.now(timezone.utc).year
    normalized = re.sub(r"\s+", " ", text)
    section_match = re.search(
        r"(?is)Revenue Growth\s+(.*?)(?:EPS Growth|EPS\s|EBITDA|Free Cash Flow|Analyst Forecast|Consensus Rating|Recommendation Trends|$)",
        normalized,
    )
    if not section_match:
        return []
    section = section_match.group(1)
    all_years = [int(year) for year in re.findall(r"\b(20[2-3]\d)\b", section)]
    all_years = list(dict.fromkeys(all_years))
    if not all_years:
        fiscal_match = re.search(r"(?is)Fiscal Year\s+(.*?)(?:Period Ending|Revenue\s)", normalized)
        if fiscal_match:
            all_years = [int(year) for year in re.findall(r"\b(?:FY\s*)?(20[2-3]\d)\b", fiscal_match.group(1))]
            all_years = list(dict.fromkeys(all_years))
    if not all_years:
        return []

    rows = []
    for label in ("Avg", "Average", "Consensus", "Estimate", "Mean", "Base"):
        match = re.search(
            rf"(?is)\b{label}\b\s+((?:-?\d+(?:\.\d+)?%\s*|N/A\s*|Pro\s*|Upgrade\s*|-+\s*){{1,{max(2, len(all_years) + 2)}}})",
            section,
        )
        if match:
            rows.append((label, match.group(1)))
            break
    if not rows:
        bare_values = re.findall(r"(-?\d+(?:\.\d+)?)\s*%", section)
        if bare_values:
            rows.append(("Forecast", " ".join(f"{value}%" for value in bare_values)))
    if not rows:
        for label in ("High", "Low"):
            match = re.search(
                rf"(?is)\b{label}\b\s+((?:-?\d+(?:\.\d+)?%\s*|N/A\s*|Pro\s*|Upgrade\s*|-+\s*){{1,{max(2, len(all_years) + 2)}}})",
                section,
            )
            if match:
                rows.append((label, match.group(1)))

    estimates = []
    for label, row_text in rows[:1]:
        values = [float(value) / 100.0 for value in re.findall(r"(-?\d+(?:\.\d+)?)\s*%", row_text)]
        for year, value in zip(all_years, values):
            if year < current_year or year > current_year + projection_years + 3:
                continue
            if value < -0.50 or value > 0.80:
                continue
            estimates.append(
                {
                    "year": year,
                    "growth_rate": value,
                    "basis": label.lower(),
                    "evidence": f"Revenue Growth table {label} row for FY {year}: {value:.2%}.",
                }
            )
            if len(estimates) >= projection_years:
                return estimates
    return estimates


def _extract_revenue_level_estimates(text: str, projection_years: int) -> list[dict]:
    current_year = datetime.now(timezone.utc).year
    normalized = re.sub(r"\s+", " ", text)
    section_match = re.search(
        r"(?is)Revenue Forecast\s+Revenue\s+(.*?)(?:Revenue Growth|EPS Forecast|EPS\s|EBITDA|$)",
        normalized,
    )
    if not section_match:
        return []
    section = section_match.group(1)
    years = [int(year) for year in re.findall(r"\b(20[2-3]\d)\b", section)]
    years = list(dict.fromkeys(year for year in years if current_year <= year <= current_year + projection_years + 3))
    avg_match = re.search(
        rf"(?is)\b(?:Avg|Average|Consensus|Estimate)\b\s+((?:\d+(?:\.\d+)?[BMK]\s*|N/A\s*|Pro\s*|-+\s*){{1,{max(2, len(years) + 2)}}})",
        section,
    )
    if not years or not avg_match:
        return []
    levels = []
    for amount, suffix in re.findall(r"(\d+(?:\.\d+)?)([BMK])", avg_match.group(1), flags=re.I):
        multiplier = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[suffix.upper()]
        levels.append(float(amount) * multiplier)
    estimates = []
    for index in range(1, min(len(years), len(levels))):
        prior = levels[index - 1]
        if prior <= 0:
            continue
        value = (levels[index] / prior) - 1.0
        if value < -0.50 or value > 0.80:
            continue
        estimates.append(
            {
                "year": years[index],
                "growth_rate": value,
                "basis": "revenue-level-derived",
                "evidence": f"Revenue forecast Avg row implies FY {years[index]} growth of {value:.2%} from {levels[index - 1]:,.0f} to {levels[index]:,.0f}.",
            }
        )
        if len(estimates) >= projection_years:
            break
    return estimates


def _extract_analyst_estimates(text: str, ticker: str, company_name: str, projection_years: int) -> list[dict]:
    current_year = datetime.now(timezone.utc).year
    estimates: list[dict] = []
    structured = _extract_growth_table_estimates(text, projection_years)
    if structured:
        return structured
    derived = _extract_revenue_level_estimates(text, projection_years)
    if derived:
        return derived

    analyst_terms = ("analyst", "estimate", "forecast", "consensus", "expected", "projected", "projection")
    revenue_terms = ("revenue", "sales", "top line", "turnover")
    growth_terms = ("growth", "increase", "decrease", "rise", "fall", "grow", "decline")

    for sentence in re.split(r"(?<=[.!?])\s+", text):
        cleaned = sentence.strip()
        lowered = cleaned.lower()
        if len(cleaned) < 35:
            continue
        if not any(term in lowered for term in analyst_terms):
            continue
        if not any(term in lowered for term in revenue_terms):
            continue
        if not any(term in lowered for term in growth_terms):
            continue
        percents = re.findall(r"(?<![\w.-])(-?\d+(?:\.\d+)?)\s*%", cleaned)
        if not percents:
            continue
        year_match = re.search(r"\b(20[2-3]\d)\b", cleaned)
        year = int(year_match.group(1)) if year_match else None
        for percent in percents[:1]:
            value = float(percent) / 100.0
            if value < -0.50 or value > 0.80:
                continue
            estimates.append(
                {
                    "year": year,
                    "growth_rate": value,
                    "evidence": cleaned[:260],
                }
            )
            if len(estimates) >= projection_years:
                return estimates

    if not estimates:
        for match in re.finditer(r"(?i)(revenue|sales|top line).{0,180}?(-?\d+(?:\.\d+)?)\s*%", text):
            start = max(0, match.start() - 80)
            end = min(len(text), match.end() + 120)
            evidence = re.sub(r"\s+", " ", text[start:end]).strip()
            lowered = evidence.lower()
            if not any(term in lowered for term in analyst_terms + growth_terms):
                continue
            value = float(match.group(2)) / 100.0
            if value < -0.50 or value > 0.80:
                continue
            estimates.append(
                {
                    "year": None,
                    "growth_rate": value,
                    "evidence": evidence[:260],
                }
            )
            if len(estimates) >= projection_years:
                break

    sequenced = []
    next_year = current_year + 1
    for index, estimate in enumerate(estimates[:projection_years]):
        sequenced.append({**estimate, "year": estimate.get("year") or next_year + index})
    return sequenced


def _score_analyst_report(report: dict, ticker: str, company_name: str) -> int:
    blob = f"{report.get('title', '')} {' '.join(item.get('evidence', '') for item in report.get('estimates', []))}".lower()
    terms = _company_terms(ticker, company_name)
    score = len(report.get("estimates", [])) * 4
    if any(item.get("basis") in {"avg", "average", "consensus", "estimate", "mean"} for item in report.get("estimates", [])):
        score += 8
    if any(item.get("basis") == "revenue-level-derived" for item in report.get("estimates", [])):
        score += 4
    if any(term in blob for term in terms):
        score += 4
    if any(term in blob for term in ("consensus", "analyst", "estimate", "forecast")):
        score += 3
    if any(term in blob for term in ("revenue", "sales")):
        score += 2
    if "yahoo finance" in blob:
        score += 1
    return score


def _fetch_analyst_reports(ticker: str, company_name: str, projection_years: int) -> list[dict]:
    reports = []
    attempts = []
    for source in _candidate_analyst_sources(ticker):
        text, _raw = _read_url_text_and_html(source["url"])
        estimates = _extract_analyst_estimates(text, ticker, company_name, projection_years)
        attempts.append(
            {
                "title": source["title"],
                "url": source["url"],
                "status": "parsed" if estimates else ("fetched_no_revenue_growth_table" if text else "fetch_failed_or_blocked"),
                "estimate_count": len(estimates),
            }
        )
        if not estimates:
            continue
        report = {
            **source,
            "estimates": estimates,
            "score": 0,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        }
        report["score"] = _score_analyst_report(report, ticker, company_name)
        reports.append(report)
    reports.sort(key=lambda item: item.get("score", 0), reverse=True)
    for report in reports:
        report["source_attempts"] = attempts
    return reports[:4]


def _compound_growth(growth_rates: list[float]) -> float:
    value = 1.0
    for growth in growth_rates:
        value *= 1.0 + growth
    return value


def _cagr_from_growth_rates(growth_rates: list[float]) -> float | None:
    if not growth_rates:
        return None
    return _compound_growth(growth_rates) ** (1.0 / len(growth_rates)) - 1.0


def _project_revenue(base_revenue: float, growth_rates: list[float]) -> list[float]:
    revenue = base_revenue
    projected = []
    for growth in growth_rates:
        revenue *= 1.0 + growth
        projected.append(revenue)
    return projected


def _report_growth_map(report: dict) -> dict[int, dict]:
    return {item["year"]: item for item in report.get("estimates", []) if item.get("year") is not None}


def _normalize_report_curve(report: dict, years: list[int], terminal_growth: float) -> list[float | None]:
    by_year = _report_growth_map(report)
    known_positions = [(index, by_year[year]["growth_rate"]) for index, year in enumerate(years) if year in by_year]
    if not known_positions:
        return [None for _year in years]

    curve: list[float | None] = [None for _year in years]
    for position, growth in known_positions:
        curve[position] = growth

    first_position, first_growth = known_positions[0]
    for index in range(0, first_position):
        curve[index] = first_growth

    for (left_index, left_growth), (right_index, right_growth) in zip(known_positions, known_positions[1:]):
        gap = right_index - left_index
        for step in range(1, gap):
            weight = step / gap
            curve[left_index + step] = left_growth * (1.0 - weight) + right_growth * weight

    last_position, last_growth = known_positions[-1]
    remaining = len(years) - last_position - 1
    for step in range(1, remaining + 1):
        weight = step / max(1, remaining + 1)
        curve[last_position + step] = last_growth * (1.0 - weight) + terminal_growth * weight

    return curve


def _analyst_profile_score(
    report: dict,
    curve: list[float | None],
    computed_growth_rates: list[float],
    base_revenue: float,
    terminal_growth: float,
) -> tuple[float, dict]:
    known_growths = [growth for growth in curve if growth is not None]
    coverage = len(known_growths)
    if coverage == 0:
        return -1.0, {}

    analyst_curve = [growth if growth is not None else terminal_growth for growth in curve]
    periods = min(5, len(computed_growth_rates), len(analyst_curve))
    computed_cagr = _cagr_from_growth_rates(computed_growth_rates[:periods])
    analyst_cagr = _cagr_from_growth_rates(analyst_curve[:periods])
    computed_revenue = _project_revenue(base_revenue, computed_growth_rates[:periods])[-1]
    analyst_revenue = _project_revenue(base_revenue, analyst_curve[:periods])[-1]
    cagr_gap = abs((computed_cagr or 0.0) - (analyst_cagr or 0.0))
    revenue_gap = abs(computed_revenue - analyst_revenue) / max(abs(analyst_revenue), 1.0)
    terminal_gap = abs(analyst_curve[-1] - terminal_growth)
    basis_bonus = 0.02 if any(item.get("basis") in {"avg", "average", "consensus", "forecast", "estimate"} for item in report.get("estimates", [])) else 0.0
    score = (coverage / max(1, len(computed_growth_rates))) + basis_bonus - (cagr_gap * 2.0) - revenue_gap - (terminal_gap * 0.25)
    return score, {
        "periods": periods,
        "coverage": coverage,
        "analyst_curve": analyst_curve,
        "computed_cagr": computed_cagr or 0.0,
        "analyst_cagr": analyst_cagr or 0.0,
        "computed_revenue": computed_revenue,
        "analyst_revenue": analyst_revenue,
        "cagr_gap": cagr_gap,
        "revenue_gap": revenue_gap,
        "terminal_gap": terminal_gap,
    }


def _choose_analyst_profile(
    reports: list[dict],
    years: list[int],
    computed_growth_rates: list[float],
    base_revenue: float,
    terminal_growth: float,
) -> tuple[dict | None, dict | None, list[dict]]:
    profiles = []
    for report in reports:
        curve = _normalize_report_curve(report, years, terminal_growth)
        score, metrics = _analyst_profile_score(report, curve, computed_growth_rates, base_revenue, terminal_growth)
        if not metrics:
            continue
        profiles.append(
            {
                "title": report.get("title"),
                "url": report.get("url"),
                "score": score,
                "metrics": metrics,
                "source_attempts": report.get("source_attempts", []),
            }
        )
    profiles.sort(key=lambda item: item["score"], reverse=True)
    if not profiles:
        return None, None, []
    best_profile = profiles[0]
    best_report = next((report for report in reports if report.get("title") == best_profile["title"] and report.get("url") == best_profile["url"]), None)
    return best_report, best_profile, profiles


def _analyst_range_for_period(profiles: list[dict], periods: int) -> tuple[float, float] | None:
    cagrs = [profile["metrics"]["analyst_cagr"] for profile in profiles if profile["metrics"]["periods"] >= periods]
    if not cagrs:
        return None
    return min(cagrs), max(cagrs)


def _select_growth_profile_with_analyst_check(
    computed_growth_rates: list[float],
    reports: list[dict],
    years: list[int],
    base_revenue: float,
    terminal_growth: float,
) -> tuple[list[float], list[str], dict | None, list[dict]]:
    if not reports:
        return (
            computed_growth_rates,
            ["No usable analyst forecast profile was available, so the self-computed smooth DCF growth curve was kept." for _growth in computed_growth_rates],
            None,
            [],
        )

    best_report, best_profile, profiles = _choose_analyst_profile(reports, years, computed_growth_rates, base_revenue, terminal_growth)
    if best_report is None or best_profile is None:
        return (
            computed_growth_rates,
            ["Analyst sources were scraped but no valid growth profile survived parsing, so the self-computed smooth DCF growth curve was kept." for _growth in computed_growth_rates],
            None,
            profiles,
        )

    periods = best_profile["metrics"]["periods"]
    computed_cagr = best_profile["metrics"]["computed_cagr"]
    analyst_cagr = best_profile["metrics"]["analyst_cagr"]
    cagr_range = _analyst_range_for_period(profiles, periods)
    computed_inside_range = bool(cagr_range and cagr_range[0] <= computed_cagr <= cagr_range[1])
    profile_close = best_profile["metrics"]["cagr_gap"] <= 0.025 and best_profile["metrics"]["revenue_gap"] <= 0.12
    selected_curve = computed_growth_rates if computed_inside_range or profile_close else best_profile["metrics"]["analyst_curve"]

    profile_summary = "; ".join(
        f"{profile['title']}: {profile['metrics']['analyst_cagr']:.2%} CAGR / year-{profile['metrics']['periods']} revenue {profile['metrics']['analyst_revenue']:,.0f}"
        for profile in profiles[:4]
    )
    if computed_inside_range:
        decision = (
            f"The self-computed {periods}-year CAGR of {computed_cagr:.2%} lies inside the analyst CAGR range "
            f"{cagr_range[0]:.2%} to {cagr_range[1]:.2%}, so the smooth DCF curve was kept even if individual years differ."
        )
    elif profile_close:
        decision = (
            f"The best analyst profile is close to the smooth DCF profile: {analyst_cagr:.2%} analyst CAGR versus "
            f"{computed_cagr:.2%} self-computed CAGR, with year-{periods} revenue only {best_profile['metrics']['revenue_gap']:.1%} apart. "
            "The smooth DCF curve was kept."
        )
    else:
        decision = (
            f"The self-computed profile is outside analyst expectations: {computed_cagr:.2%} self-computed CAGR versus "
            f"{analyst_cagr:.2%} for the best analyst profile, and year-{periods} revenue differs by "
            f"{best_profile['metrics']['revenue_gap']:.1%}. The analyst profile was normalized into the DCF curve."
        )

    reasons = []
    for index, (computed_growth, selected_growth) in enumerate(zip(computed_growth_rates, selected_curve)):
        reasons.append(
            f"Profile-level analyst check for FY {years[index]}: compared growth profiles instead of matching one year mechanically. "
            f"Analyst profiles considered: {profile_summary}. {decision} "
            f"This year's self-computed smooth growth was {computed_growth:.2%}; selected growth is {selected_growth:.2%}."
        )
    return [clamp(growth, -0.50, 0.80) for growth in selected_curve], reasons, best_report, profiles


def _fetch_research_context(financials: CompanyFinancials, projection_years: int) -> dict:
    ticker = financials.ticker.upper()
    if ticker == "SAMPLE":
        return {
            "sector": "Information Technology",
            "industry": "Software",
            "sources": [],
            "events": [],
            "analyst_reports": [],
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        }
    cache = _cache_path(ticker)
    if cache.exists():
        try:
            cached = json.loads(cache.read_text(encoding="utf-8"))
            analyst_reports = cached.get("analyst_reports", [])
            has_structured_analyst_parse = any(
                estimate.get("basis") for report in analyst_reports for estimate in report.get("estimates", [])
            )
            if (
                analyst_reports
                and has_structured_analyst_parse
                and cached.get("analyst_source_version") == _ANALYST_SOURCE_VERSION
            ):
                return cached
            cached["analyst_reports"] = _fetch_analyst_reports(ticker, financials.company_name, projection_years)
            cached["analyst_source_version"] = _ANALYST_SOURCE_VERSION
            cache.write_text(json.dumps(cached, indent=2), encoding="utf-8")
            return cached
        except json.JSONDecodeError:
            pass

    context = {
        "sector": None,
        "industry": None,
        "sources": [],
        "events": [],
        "analyst_reports": [],
        "analyst_source_version": _ANALYST_SOURCE_VERSION,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        import yfinance as yf  # type: ignore

        stock = yf.Ticker(ticker)
        info = stock.info or {}
        context["sector"] = info.get("sector")
        context["industry"] = info.get("industry")
        for item in (stock.news or [])[:8]:
            content = item.get("content") if isinstance(item.get("content"), dict) else {}
            title = item.get("title") or content.get("title")
            url = item.get("link") or (content.get("canonicalUrl") or {}).get("url")
            if title and url:
                context["sources"].append({"title": title, "url": url, "type": "news"})
    except Exception:
        pass

    sec_url = latest_10k_url(ticker)
    if sec_url:
        context["sources"].insert(0, {"title": f"{financials.company_name} latest Form 10-K", "url": sec_url, "type": "filing"})

    events = []
    for source in context["sources"][:5]:
        text = _read_url(source["url"])
        for event in _sentence_evidence(text, ticker, financials.company_name, projection_years):
            event_dict = asdict(event)
            event_dict["title"] = source["title"]
            event_dict["url"] = source["url"]
            events.append(event_dict)
        if len(events) >= 4:
            break
    context["events"] = events[:4]
    context["analyst_reports"] = _fetch_analyst_reports(ticker, financials.company_name, projection_years)
    context["analyst_source_version"] = _ANALYST_SOURCE_VERSION
    cache.write_text(json.dumps(context, indent=2), encoding="utf-8")
    return context


def build_revenue_growth(
    financials: CompanyFinancials,
    projection_years: int,
    historical_cagr: float,
    terminal_growth: float,
    canonical_policy: dict,
) -> RevenueGrowthBuild:
    context = _fetch_research_context(financials, projection_years)
    industry_rate, industry_label = _industry_growth(context.get("sector"), context.get("industry"))
    segments = _fallback_segments(context.get("sector"), context.get("industry"), industry_rate)
    segment_growth = sum(segment.weight * segment.growth_rate for segment in segments)
    prompt_adjustment = canonical_policy.get("growth_policy_bps", 0) / 10_000
    blended_anchor = clamp((historical_cagr * 0.35) + (segment_growth * 0.45) + (industry_rate * 0.20) + prompt_adjustment, -0.05, 0.25)

    events = [RevenueEvent(**item) for item in context.get("events", [])]
    analyst_reports = context.get("analyst_reports", [])
    latest_historical_year = financials.historical.years[-1] if financials.historical.years else datetime.now(timezone.utc).year
    years = [latest_historical_year + index + 1 for index in range(projection_years)]
    computed_growth_rates = []
    base_reasoning_by_year = []
    reasoning_by_year = []
    for index in range(projection_years):
        weight = index / max(1, projection_years - 1)
        base_growth = blended_anchor * (1.0 - weight) + terminal_growth * weight
        year = years[index]
        event_uplift = sum(event.uplift_bps for event in events if event.year == year) / 10_000
        computed_growth = clamp(base_growth + event_uplift, -0.05, 0.30)
        computed_growth_rates.append(computed_growth)
        if event_uplift:
            event_labels = "; ".join(event.evidence for event in events if event.year == year)
            base_reasoning = (
                f"Year {index + 1} ({year}) starts from the blended revenue anchor and adds {event_uplift:.2%} for source-backed event evidence: {event_labels}"
            )
        else:
            base_reasoning = (
                f"Year {index + 1} ({year}) uses the blended revenue anchor fading toward terminal growth; no source-backed year-specific event uplift was found."
            )
        base_reasoning_by_year.append(base_reasoning)

    growth_rates, profile_reasoning, selected_analyst_report, analyst_profiles = _select_growth_profile_with_analyst_check(
        computed_growth_rates,
        analyst_reports,
        years,
        financials.historical.revenue[-1],
        terminal_growth,
    )
    for base_reasoning, analyst_reasoning in zip(base_reasoning_by_year, profile_reasoning):
        if analyst_reports:
            report_labels = "; ".join(f"{report.get('title')} ({report.get('url')})" for report in analyst_reports[:4])
            reasoning_by_year.append(f"{base_reasoning} Analyst check: scraped analyst forecasts from {report_labels}. {analyst_reasoning}")
        else:
            reasoning_by_year.append(f"{base_reasoning} Analyst check: {analyst_reasoning}")

    return RevenueGrowthBuild(
        industry_growth_rate=industry_rate,
        industry_label=industry_label,
        segment_growth_rate=segment_growth,
        historical_cagr=historical_cagr,
        blended_anchor_growth=blended_anchor,
        self_computed_growth_rates=computed_growth_rates,
        year_growth_rates=growth_rates,
        segments=segments,
        events=events,
        sources=context.get("sources", []),
        selected_analyst_report=selected_analyst_report,
        analyst_reports=[
            {
                **report,
                "profile": next(
                    (profile["metrics"] for profile in analyst_profiles if profile.get("title") == report.get("title") and profile.get("url") == report.get("url")),
                    None,
                ),
            }
            for report in analyst_reports
        ],
        reasoning_by_year=reasoning_by_year,
        stability_note="Revenue growth starts with the deterministic smooth DCF curve, then compares analyst forecast profiles using CAGR, projected revenue levels, and terminal-transition fit before deciding whether to keep the smooth curve or normalize the best analyst profile into the DCF.",
    )
