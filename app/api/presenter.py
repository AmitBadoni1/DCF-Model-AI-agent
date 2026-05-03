from __future__ import annotations

import re

from app.data.models import CompanyFinancials, DataQualityIssue, SourceReference, TraceableValue
from app.reports.builder import ValuationReport


def _source_payload(source: SourceReference | None) -> dict | None:
    if source is None:
        return None
    return {
        "source_id": source.source_id,
        "source_type": source.source_type,
        "name": source.name,
        "url": source.url,
        "retrieved_at": source.retrieved_at.isoformat(),
        "period": source.period,
    }


def traceable_payload(value: TraceableValue, *, display: str | None = None, inputs: list[dict] | None = None) -> dict:
    return {
        "name": value.name,
        "value": value.value,
        "unit": value.unit,
        "display": display,
        "confidence": value.confidence,
        "method": value.method,
        "reasoning": value.reasoning,
        "source": _source_payload(value.source),
        "inputs": inputs or [],
    }


def _format_traceable(value: TraceableValue) -> str:
    if "share" in value.unit:
        return f"{value.value:,.2f} {value.unit}"
    if value.unit in {"ratio", "ratio_of_revenue"}:
        return f"{value.value:.2%}"
    if value.unit == "x":
        return f"{value.value:.2f}x"
    if value.unit == "shares":
        return f"{value.value:,.0f}"
    return f"{value.value:,.0f} {value.unit}".strip()


def _raw_traceable_payload(value: TraceableValue) -> dict:
    return {
        **traceable_payload(value, display=_format_traceable(value)),
        "raw_value": value.value,
    }


def _raw_data_payload(financials: CompanyFinancials) -> dict:
    market_values = [
        financials.market_data.price,
        financials.market_data.shares_outstanding,
        financials.market_data.beta,
        financials.market_data.cash,
        financials.market_data.debt,
    ]
    if financials.market_data.interest_expense is not None:
        market_values.append(financials.market_data.interest_expense)

    historical_rows = []
    for index, year in enumerate(financials.historical.years):
        historical_rows.append(
            {
                "year": year,
                "revenue": financials.historical.revenue[index] if index < len(financials.historical.revenue) else None,
                "ebit": financials.historical.ebit[index] if index < len(financials.historical.ebit) else None,
                "free_cash_flow": financials.historical.free_cash_flow[index] if index < len(financials.historical.free_cash_flow) else None,
                "currency": financials.currency,
                "sources": [_source_payload(source) for source in financials.sources],
            }
        )

    return {
        "company": {
            "ticker": financials.ticker,
            "company_name": financials.company_name,
            "currency": financials.currency,
            "valuation_date": financials.valuation_date,
        },
        "historical_financials": historical_rows,
        "market_data": [_raw_traceable_payload(value) for value in market_values],
        "sources": [_source_payload(source) for source in financials.sources],
    }


def _assumption_policy_payload(assumptions) -> dict:
    policy = assumptions.canonical_policy
    growth_path = assumptions.revenue_growth_rates
    revenue_build = policy.get("revenue_build", {})
    return {
        "scenario_key": policy.get("scenario_key", "base"),
        "matched_signals": policy.get("matched_signals", []),
        "stability_note": policy.get("stability_note", ""),
        "revenue_build": revenue_build,
        "policy_adjustments": [
            {
                "label": "Revenue growth path",
                "value": " -> ".join(f"{item.value:.2%}" for item in growth_path),
                "rule": (
                    f"Historical CAGR ({revenue_build.get('historical_cagr', 0):.2%}), "
                    f"segment growth ({revenue_build.get('segment_growth_rate', 0):.2%}), "
                    f"industry growth ({revenue_build.get('industry_growth_rate', 0):.2%}), "
                    f"and canonical prompt adjustment ({policy.get('growth_policy_bps', 0):+} bps), "
                    "with bounded year-specific event uplifts."
                ),
                "method": growth_path[0].method if growth_path else "",
                "reasoning": growth_path[0].reasoning if growth_path else "",
            },
            {
                "label": "WACC",
                "value": f"{assumptions.wacc.value:.2%}",
                "rule": f"CAPM/debt WACC with equity-risk-premium adjustment of {policy.get('wacc_policy_bps', 0):+} bps.",
                "method": assumptions.wacc.method,
                "reasoning": assumptions.wacc.reasoning,
            },
            {
                "label": "Terminal growth",
                "value": f"{assumptions.terminal_growth_rate.value:.2%}",
                "rule": f"Macro default plus {policy.get('terminal_growth_policy_bps', 0):+} bps, capped below risk-free rate and 3.5%.",
                "method": assumptions.terminal_growth_rate.method,
                "reasoning": assumptions.terminal_growth_rate.reasoning,
            },
        ],
    }


def _ratio_from_label(label: str) -> float | None:
    match = re.search(r"-?\d+(?:\.\d+)?", label)
    if not match:
        return None
    value = float(match.group(0))
    return value / 100.0 if "%" in label else value


def _issue_payload(issue: DataQualityIssue) -> dict:
    return {
        "issue_id": issue.issue_id,
        "title": issue.title,
        "field": issue.field,
        "message": issue.message,
        "severity": issue.severity,
        "color": issue.color,
        "related_fields": issue.related_fields,
        "source_names": issue.source_names,
    }


def _issues_for_fields(financials: CompanyFinancials, *fields: str) -> list[dict]:
    requested = set(fields)
    return [
        _issue_payload(issue)
        for issue in financials.quality_issues
        if issue.field in requested or requested.intersection(issue.related_fields)
    ]


def _decorate_trace(trace: dict, issues: list[dict]) -> dict:
    return {
        **trace,
        "alert": bool(issues),
        "alert_color": issues[0]["color"] if issues else None,
        "issues": issues,
    }


def derived_payload(
    *,
    name: str,
    value: float,
    unit: str,
    display: str,
    method: str,
    reasoning: str,
    inputs: list[dict],
) -> dict:
    return {
        "name": name,
        "value": value,
        "unit": unit,
        "display": display,
        "confidence": "high",
        "method": method,
        "reasoning": reasoning,
        "source": {
            "source_id": "deterministic-dcf-engine",
            "source_type": "calculation",
            "name": "Pure Python DCF engine",
            "url": None,
            "retrieved_at": None,
            "period": None,
        },
        "inputs": inputs,
    }


def build_ui_payload(report: ValuationReport) -> dict:
    result = report.result
    financials = result.financials
    currency = result.enterprise_value.unit
    assumptions = result.assumptions

    assumption_items = [
        *assumptions.revenue_growth_rates,
        assumptions.ebit_margin,
        assumptions.tax_rate,
        assumptions.reinvestment_rate,
        assumptions.wacc,
        assumptions.terminal_growth_rate,
        assumptions.wacc_inputs.risk_free_rate,
        assumptions.wacc_inputs.equity_risk_premium,
        assumptions.wacc_inputs.beta,
        assumptions.wacc_inputs.pre_tax_cost_of_debt,
        assumptions.wacc_inputs.equity_weight,
        assumptions.wacc_inputs.debt_weight,
    ]
    assumption_map = {
        item.name: _decorate_trace(
            {
                **traceable_payload(item),
                "display": _format_traceable(item),
            },
            _issues_for_fields(financials, item.name),
        )
        for item in assumption_items
    }

    projections = []
    prior_revenue = financials.historical.revenue[-1] if financials.historical.revenue else None
    row_issues = _issues_for_fields(
        financials,
        "historical_financials",
        "revenue_growth_rates",
        "ebit_margin",
        "tax_rate",
        "reinvestment_rate",
        "wacc",
    )
    for index, row in enumerate(result.projection_table, start=1):
        growth_key = f"revenue_growth_year_{index}"
        growth_trace = assumption_map[growth_key]
        revenue_trace = _decorate_trace(
            derived_payload(
                name=f"projected_revenue_year_{index}",
                value=row.revenue,
                unit=currency,
                display=f"{row.revenue:,.0f}",
                method="prior_revenue_times_one_plus_growth",
                reasoning="Projected revenue compounds the prior-year revenue using the selected annual growth assumption.",
                inputs=[
                    {
                        "name": "prior_year_revenue",
                        "value": prior_revenue,
                        "unit": currency,
                        "display": f"{prior_revenue:,.0f}" if prior_revenue is not None else "N/A",
                    },
                    growth_trace,
                ],
            ),
            row_issues,
        )
        ebit_trace = _decorate_trace(
            derived_payload(
                name=f"projected_ebit_year_{index}",
                value=row.ebit,
                unit=currency,
                display=f"{row.ebit:,.0f}",
                method="revenue_times_ebit_margin",
                reasoning="EBIT is projected revenue multiplied by the model EBIT margin assumption.",
                inputs=[revenue_trace, assumption_map["ebit_margin"]],
            ),
            row_issues,
        )
        nopat_trace = _decorate_trace(
            derived_payload(
                name=f"projected_nopat_year_{index}",
                value=row.nopat,
                unit=currency,
                display=f"{row.nopat:,.0f}",
                method="ebit_times_one_minus_tax_rate",
                reasoning="NOPAT is EBIT after applying the model tax rate.",
                inputs=[ebit_trace, assumption_map["tax_rate"]],
            ),
            row_issues,
        )
        fcf_trace = _decorate_trace(
            derived_payload(
                name=f"projected_fcf_year_{index}",
                value=row.free_cash_flow,
                unit=currency,
                display=f"{row.free_cash_flow:,.0f}",
                method="nopat_minus_reinvestment",
                reasoning="Free cash flow equals NOPAT minus reinvestment implied by the model reinvestment rate.",
                inputs=[nopat_trace, assumption_map["reinvestment_rate"]],
            ),
            row_issues,
        )
        pv_trace = _decorate_trace(
            derived_payload(
                name=f"pv_fcf_year_{index}",
                value=row.present_value_fcf,
                unit=currency,
                display=f"{row.present_value_fcf:,.0f}",
                method="fcf_times_discount_factor",
                reasoning="Present value discounts projected free cash flow back using the model WACC.",
                inputs=[fcf_trace, assumption_map["wacc"]],
            ),
            row_issues,
        )
        projections.append(
            {
                "year": row.year,
                "cells": {
                    "revenue": revenue_trace,
                    "revenue_growth": _decorate_trace(
                        {**growth_trace, "display": f"{row.revenue_growth:.2%}"},
                        row_issues + growth_trace["issues"],
                    ),
                    "ebit": ebit_trace,
                    "nopat": nopat_trace,
                    "free_cash_flow": fcf_trace,
                    "present_value_fcf": pv_trace,
                },
            }
        )
        prior_revenue = row.revenue

    sensitivity = []
    sensitivity_issues = _issues_for_fields(financials, "wacc", "terminal_growth_rate", "historical_financials", "value_per_share")
    for wacc, row in result.sensitivity.items():
        sensitivity.append(
            {
                "wacc": wacc,
                "values": [
                    _decorate_trace(
                        {
                            **derived_payload(
                                name=f"sensitivity_wacc_{wacc}_tg_{growth}",
                                value=value,
                                unit=f"{currency}/share",
                                display=f"{value:,.2f}",
                                method="dcf_sensitivity_grid",
                                reasoning="Sensitivity reruns the terminal value and discounting with alternate WACC and terminal growth assumptions.",
                                inputs=[
                                    {"name": "wacc", "value": _ratio_from_label(wacc), "unit": "ratio", "display": wacc},
                                    {"name": "terminal_growth", "value": _ratio_from_label(growth), "unit": "ratio", "display": growth},
                                ],
                            ),
                            "growth": growth,
                        },
                        sensitivity_issues,
                    )
                    for growth, value in row.items()
                ],
            }
        )

    return {
        "summary_metrics": [
            {
                "label": "Intrinsic value / share",
                "metric_id": "value_per_share",
                "trace": _decorate_trace(
                    traceable_payload(result.value_per_share, display=f"{result.value_per_share.value:,.2f} {result.value_per_share.unit}"),
                    _issues_for_fields(financials, "value_per_share", "shares_outstanding", "cash", "debt", "historical_financials"),
                ),
            },
            {
                "label": "Enterprise value",
                "metric_id": "enterprise_value",
                "trace": _decorate_trace(
                    traceable_payload(result.enterprise_value, display=f"{result.enterprise_value.value:,.0f} {result.enterprise_value.unit}"),
                    _issues_for_fields(financials, "enterprise_value", "historical_financials", "wacc"),
                ),
            },
            {
                "label": "Equity value",
                "metric_id": "equity_value",
                "trace": _decorate_trace(
                    traceable_payload(result.equity_value, display=f"{result.equity_value.value:,.0f} {result.equity_value.unit}"),
                    _issues_for_fields(financials, "equity_value", "cash", "debt", "historical_financials"),
                ),
            },
        ],
        "assumption_policy": _assumption_policy_payload(assumptions),
        "assumptions": [{"trace": assumption_map[item.name]} for item in assumption_items],
        "projection_rows": projections,
        "sensitivity_rows": sensitivity,
        "quality_issues": [_issue_payload(issue) for issue in financials.quality_issues],
        "raw_data": _raw_data_payload(financials),
    }
