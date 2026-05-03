from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ValuationRequest:
    ticker: str = "SAMPLE"
    provider: str = "auto"
    projection_years: int = 5
    style: str = "base"
