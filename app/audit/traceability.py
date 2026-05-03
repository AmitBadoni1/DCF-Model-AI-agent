from __future__ import annotations

from app.data.models import TraceableValue


def traceability_score(values: list[TraceableValue]) -> float:
    if not values:
        return 0.0
    traced = 0
    for value in values:
        if value.source and value.method and value.reasoning:
            traced += 1
    return traced / len(values)

