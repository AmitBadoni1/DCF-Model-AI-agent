from __future__ import annotations

from app.core.errors import ValidationError


def gordon_growth_terminal_value(final_year_fcf: float, wacc: float, terminal_growth: float) -> float:
    if wacc <= terminal_growth:
        raise ValidationError("WACC must be greater than terminal growth.")
    return final_year_fcf * (1.0 + terminal_growth) / (wacc - terminal_growth)

