from __future__ import annotations

import csv
from functools import lru_cache
from io import StringIO
from urllib.request import urlopen

from app.core.config import settings
from app.data.models import SourceReference, TraceableValue


DGS10_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"
DGS10_SERIES_URL = "https://fred.stlouisfed.org/series/DGS10"


@lru_cache(maxsize=1)
def fetch_10y_treasury_rate() -> TraceableValue:
    source = SourceReference(
        source_id="fred-dgs10",
        source_type="api",
        name="FRED DGS10",
        url=DGS10_SERIES_URL,
    )
    try:
        with urlopen(DGS10_CSV_URL, timeout=5) as response:
            payload = response.read().decode("utf-8")
        latest_date, latest_percent = _latest_observation(payload)
        return TraceableValue(
            "risk_free_rate",
            latest_percent / 100.0,
            "ratio",
            SourceReference(
                source_id=source.source_id,
                source_type=source.source_type,
                name=source.name,
                url=source.url,
                period=latest_date,
            ),
            "latest_non_missing_dgs10_observation",
            f"Latest non-missing DGS10 observation from FRED, reported as {latest_percent:.2f}% on {latest_date}.",
            "high",
        )
    except Exception as exc:
        return TraceableValue(
            "risk_free_rate",
            settings.default_risk_free_rate,
            "ratio",
            source,
            "configured_default_after_fred_fetch_failure",
            f"FRED DGS10 fetch failed, so the configured fallback risk-free rate was used. Error: {exc}",
            "low",
        )


def _latest_observation(payload: str) -> tuple[str, float]:
    latest: tuple[str, float] | None = None
    for row in csv.DictReader(StringIO(payload)):
        date = row.get("observation_date") or row.get("DATE")
        value = row.get("DGS10")
        if not date or not value or value == ".":
            continue
        latest = (date, float(value))
    if latest is None:
        raise ValueError("FRED DGS10 response did not contain a usable observation.")
    return latest
