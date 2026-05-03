from __future__ import annotations

from dataclasses import dataclass

from app.reports.render_markdown import render_markdown
from app.valuation.models import DcfResult


@dataclass(frozen=True)
class ValuationReport:
    result: DcfResult
    markdown: str


def build_report(result: DcfResult) -> ValuationReport:
    return ValuationReport(result=result, markdown=render_markdown(result))

