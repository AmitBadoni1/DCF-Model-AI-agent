from __future__ import annotations

from app.assumptions.models import WaccInputs


def calculate_cost_of_equity(risk_free_rate: float, beta: float, equity_risk_premium: float) -> float:
    return risk_free_rate + beta * equity_risk_premium


def calculate_after_tax_cost_of_debt(pre_tax_cost_of_debt: float, tax_rate: float) -> float:
    return pre_tax_cost_of_debt * (1.0 - tax_rate)


def calculate_wacc(inputs: WaccInputs) -> float:
    cost_of_equity = calculate_cost_of_equity(
        inputs.risk_free_rate.value,
        inputs.beta.value,
        inputs.equity_risk_premium.value,
    )
    after_tax_cost_of_debt = calculate_after_tax_cost_of_debt(
        inputs.pre_tax_cost_of_debt.value,
        inputs.tax_rate.value,
    )
    return (
        inputs.equity_weight.value * cost_of_equity
        + inputs.debt_weight.value * after_tax_cost_of_debt
    )

