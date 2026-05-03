from __future__ import annotations

from app.explanation.generator import generate_explanation
from app.valuation.models import DcfResult


def render_markdown(result: DcfResult) -> str:
    lines = [
        f"# DCF Valuation Report",
        "",
        f"Intrinsic value per share: **{result.value_per_share.value:,.2f} {result.value_per_share.unit}**",
        f"Enterprise value: **{result.enterprise_value.value:,.0f} {result.enterprise_value.unit}**",
        f"Equity value: **{result.equity_value.value:,.0f} {result.equity_value.unit}**",
        "",
        "## Assumptions",
        "",
        "| Assumption | Value | Confidence | Method |",
        "|---|---:|---|---|",
    ]

    assumptions = result.assumptions
    assumption_values = [
        *assumptions.revenue_growth_rates,
        assumptions.ebit_margin,
        assumptions.tax_rate,
        assumptions.reinvestment_rate,
        assumptions.wacc,
        assumptions.terminal_growth_rate,
    ]
    for item in assumption_values:
        lines.append(f"| {item.name} | {item.value:.4f} | {item.confidence or ''} | {item.method} |")

    lines.extend([
        "",
        "## DCF Table",
        "",
        "| Year | Revenue | EBIT | NOPAT | FCF | PV FCF |",
        "|---:|---:|---:|---:|---:|---:|",
    ])
    for row in result.projection_table:
        lines.append(
            f"| {row.year} | {row.revenue:,.0f} | {row.ebit:,.0f} | "
            f"{row.nopat:,.0f} | {row.free_cash_flow:,.0f} | {row.present_value_fcf:,.0f} |"
        )

    lines.extend([
        "",
        "## Sensitivity",
        "",
    ])
    for wacc, row in result.sensitivity.items():
        values = ", ".join(f"TG {tg}: {value:,.2f}" for tg, value in row.items())
        lines.append(f"- WACC {wacc}: {values}")

    lines.extend([
        "",
        "## Audit",
        "",
        f"Status: {result.audit_report.status}",
        f"Traceability score: {result.audit_report.traceability_score:.0%}",
    ])
    for finding in result.audit_report.findings:
        lines.append(f"- [{finding.severity}] {finding.field}: {finding.message}")

    lines.extend([
        "",
        "## Explanation",
        "",
        generate_explanation(result),
    ])

    return "\n".join(lines)

