from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import datetime
import json


def _default(value):
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def render_json(report) -> str:
    return json.dumps(report, default=_default, indent=2)

