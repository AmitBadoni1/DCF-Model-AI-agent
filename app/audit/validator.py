from __future__ import annotations

from app.assumptions.models import DcfAssumptions
from app.audit.models import AuditFinding, AuditReport
from app.audit.rules import assumption_rules
from app.audit.traceability import traceability_score
from app.core.errors import ValidationError
from app.data.models import CompanyFinancials, TraceableValue


def _assumption_values(assumptions: DcfAssumptions) -> list[TraceableValue]:
    return [
        *assumptions.revenue_growth_rates,
        assumptions.ebit_margin,
        assumptions.tax_rate,
        assumptions.reinvestment_rate,
        assumptions.terminal_growth_rate,
        assumptions.wacc,
        assumptions.wacc_inputs.risk_free_rate,
        assumptions.wacc_inputs.equity_risk_premium,
        assumptions.wacc_inputs.beta,
        assumptions.wacc_inputs.pre_tax_cost_of_debt,
        assumptions.wacc_inputs.equity_weight,
        assumptions.wacc_inputs.debt_weight,
    ]


def validate_assumptions(financials: CompanyFinancials, assumptions: DcfAssumptions) -> AuditReport:
    findings = assumption_rules(financials, assumptions)
    findings.extend(
        AuditFinding(issue.field, issue.message, issue.severity)
        for issue in financials.quality_issues
    )
    score = traceability_score(_assumption_values(assumptions))
    if score < 1.0:
        findings.append(
            AuditFinding(
                "traceability",
                "One or more assumptions lack complete source, method, or reasoning metadata.",
                "medium",
            )
        )

    high_severity = [finding for finding in findings if finding.severity == "high"]
    if high_severity:
        raise ValidationError("; ".join(f.message for f in high_severity))

    return AuditReport(
        status="passed_with_warnings" if findings else "passed",
        findings=findings,
        traceability_score=score,
    )
