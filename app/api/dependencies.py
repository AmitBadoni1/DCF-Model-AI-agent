from __future__ import annotations


def get_supported_providers() -> tuple[str, ...]:
    return ("auto", "sample", "yahoo", "alphavantage", "blended")
