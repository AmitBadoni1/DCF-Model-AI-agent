from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal


Confidence = Literal["low", "medium", "high"]
IssueSeverity = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class SourceReference:
    source_id: str
    source_type: str
    name: str
    url: str | None = None
    retrieved_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    period: str | None = None


@dataclass(frozen=True)
class TraceableValue:
    name: str
    value: float
    unit: str
    source: SourceReference | None
    method: str
    reasoning: str
    confidence: Confidence | None = None


@dataclass(frozen=True)
class DataQualityIssue:
    issue_id: str
    title: str
    field: str
    message: str
    severity: IssueSeverity
    color: str = "red"
    related_fields: list[str] = field(default_factory=list)
    source_names: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class HistoricalFinancials:
    years: list[int]
    revenue: list[float]
    ebit: list[float]
    free_cash_flow: list[float]


@dataclass(frozen=True)
class MarketData:
    price: TraceableValue
    shares_outstanding: TraceableValue
    beta: TraceableValue
    cash: TraceableValue
    debt: TraceableValue
    interest_expense: TraceableValue | None = None


@dataclass(frozen=True)
class CompanyFinancials:
    ticker: str
    company_name: str
    currency: str
    historical: HistoricalFinancials
    market_data: MarketData
    sources: list[SourceReference]
    valuation_date: str | None = None
    quality_issues: list[DataQualityIssue] = field(default_factory=list)
