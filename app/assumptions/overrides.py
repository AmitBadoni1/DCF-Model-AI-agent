from __future__ import annotations

from dataclasses import replace

from app.assumptions.models import DcfAssumptions, WaccInputs
from app.data.models import SourceReference, TraceableValue


def _override_source() -> SourceReference:
    return SourceReference(
        source_id="interactive-user-override",
        source_type="user_input",
        name="Interactive chat override",
    )


def _updated_value(current: TraceableValue, value: float, method: str, reasoning: str) -> TraceableValue:
    return TraceableValue(
        name=current.name,
        value=value,
        unit=current.unit,
        source=_override_source(),
        method=method,
        reasoning=reasoning,
        confidence="medium",
    )


def _override_growth_rates(growth_rates: list[TraceableValue], overrides: dict) -> list[TraceableValue]:
    explicit = overrides.get("revenue_growth_rates")
    if explicit:
        updated: list[TraceableValue] = []
        for index, item in enumerate(growth_rates):
            new_value = explicit[index] if index < len(explicit) else explicit[-1]
            updated.append(
                _updated_value(
                    item,
                    new_value,
                    "interactive_override_growth_curve",
                    "Revenue growth was updated from the interactive chat workspace.",
                )
            )
        return updated

    first_year = overrides.get("revenue_growth_first_year")
    growth_delta = overrides.get("revenue_growth_delta")
    if first_year is None and growth_delta is None:
        return growth_rates

    updated = []
    for index, item in enumerate(growth_rates):
        if index == 0 and first_year is not None:
            value = first_year
        else:
            value = item.value + (growth_delta or 0.0)
        updated.append(
            _updated_value(
                item,
                value,
                "interactive_override_growth_curve",
                "Revenue growth was adjusted from the interactive chat workspace.",
            )
        )
    return updated


def apply_assumption_overrides(assumptions: DcfAssumptions, overrides: dict | None = None) -> DcfAssumptions:
    if not overrides:
        return assumptions

    growth_rates = _override_growth_rates(assumptions.revenue_growth_rates, overrides)
    ebit_margin = assumptions.ebit_margin
    tax_rate = assumptions.tax_rate
    reinvestment_rate = assumptions.reinvestment_rate
    terminal_growth_rate = assumptions.terminal_growth_rate
    wacc = assumptions.wacc
    wacc_inputs = assumptions.wacc_inputs

    if "ebit_margin" in overrides:
        ebit_margin = _updated_value(
            ebit_margin,
            overrides["ebit_margin"],
            "interactive_override",
            "EBIT margin was updated from the interactive chat workspace.",
        )
    if "tax_rate" in overrides:
        tax_rate = _updated_value(
            tax_rate,
            overrides["tax_rate"],
            "interactive_override",
            "Tax rate was updated from the interactive chat workspace.",
        )
        wacc_inputs = replace(wacc_inputs, tax_rate=tax_rate)
    if "reinvestment_rate" in overrides:
        reinvestment_rate = _updated_value(
            reinvestment_rate,
            overrides["reinvestment_rate"],
            "interactive_override",
            "Reinvestment rate was updated from the interactive chat workspace.",
        )
    if "terminal_growth_rate" in overrides:
        terminal_growth_rate = _updated_value(
            terminal_growth_rate,
            overrides["terminal_growth_rate"],
            "interactive_override",
            "Terminal growth was updated from the interactive chat workspace.",
        )
    if "wacc" in overrides:
        wacc = _updated_value(
            wacc,
            overrides["wacc"],
            "interactive_override",
            "WACC was updated from the interactive chat workspace.",
        )
    if "beta" in overrides:
        wacc_inputs = replace(
            wacc_inputs,
            beta=_updated_value(
                wacc_inputs.beta,
                overrides["beta"],
                "interactive_override",
                "Beta was updated from the interactive chat workspace.",
            ),
        )
    if "risk_free_rate" in overrides:
        wacc_inputs = replace(
            wacc_inputs,
            risk_free_rate=_updated_value(
                wacc_inputs.risk_free_rate,
                overrides["risk_free_rate"],
                "interactive_override",
                "Risk-free rate was updated from the interactive chat workspace.",
            ),
        )
    if "equity_risk_premium" in overrides:
        wacc_inputs = replace(
            wacc_inputs,
            equity_risk_premium=_updated_value(
                wacc_inputs.equity_risk_premium,
                overrides["equity_risk_premium"],
                "interactive_override",
                "Equity risk premium was updated from the interactive chat workspace.",
            ),
        )
    if "pre_tax_cost_of_debt" in overrides:
        wacc_inputs = replace(
            wacc_inputs,
            pre_tax_cost_of_debt=_updated_value(
                wacc_inputs.pre_tax_cost_of_debt,
                overrides["pre_tax_cost_of_debt"],
                "interactive_override",
                "Pre-tax cost of debt was updated from the interactive chat workspace.",
            ),
        )

    return DcfAssumptions(
        revenue_growth_rates=growth_rates,
        ebit_margin=ebit_margin,
        tax_rate=tax_rate,
        reinvestment_rate=reinvestment_rate,
        terminal_growth_rate=terminal_growth_rate,
        wacc_inputs=wacc_inputs,
        wacc=wacc,
        canonical_policy=assumptions.canonical_policy,
    )
