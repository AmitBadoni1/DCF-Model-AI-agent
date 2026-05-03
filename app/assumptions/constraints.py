from __future__ import annotations


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def bounded_terminal_growth(value: float, risk_free_rate: float) -> float:
    return clamp(value, 0.0, min(0.035, risk_free_rate - 0.0025))


def bounded_tax_rate(value: float) -> float:
    return clamp(value, 0.10, 0.35)


def bounded_reinvestment_rate(value: float) -> float:
    return clamp(value, 0.0, 0.65)


def bounded_margin(value: float, historical_min: float, historical_max: float) -> float:
    lower = max(0.0, historical_min - 0.05)
    upper = min(0.65, historical_max + 0.05)
    return clamp(value, lower, upper)

