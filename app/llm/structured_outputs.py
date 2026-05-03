from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedValuationRequest:
    ticker: str
    style: str = "base"
    projection_years: int = 5

