from __future__ import annotations

from functools import lru_cache
from io import BytesIO
import re
from urllib.request import urlopen
from zipfile import ZipFile

from app.core.config import settings
from app.data.models import SourceReference, TraceableValue


DEVELOPED_3_FACTORS_ZIP_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Developed_3_Factors_TXT.zip"
KEN_FRENCH_LIBRARY_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html"


@lru_cache(maxsize=1)
def fetch_market_risk_premium() -> TraceableValue:
    source = SourceReference(
        source_id="ken-french-developed-3-factors",
        source_type="api",
        name="Kenneth French Developed 3 Factors",
        url=DEVELOPED_3_FACTORS_ZIP_URL,
    )
    try:
        with urlopen(DEVELOPED_3_FACTORS_ZIP_URL, timeout=10) as response:
            payload = response.read()
        text = _read_first_text_file(payload)
        latest_period, latest_percent = _latest_annual_mkt_rf_observation(text)
        return TraceableValue(
            "equity_risk_premium",
            latest_percent / 100.0,
            "ratio",
            SourceReference(
                source_id=source.source_id,
                source_type=source.source_type,
                name=source.name,
                url=source.url,
                period=latest_period,
            ),
            "latest_annual_mkt_minus_rf_observation",
            f"Latest annual Mkt-RF observation from Kenneth French Developed 3 Factors Annual Factors: January-December, reported as {latest_percent:.2f}% for {latest_period}.",
            "high",
        )
    except Exception as exc:
        return TraceableValue(
            "equity_risk_premium",
            settings.default_equity_risk_premium,
            "ratio",
            source,
            "configured_default_after_ken_french_fetch_failure",
            f"Kenneth French Developed 3 Factors fetch failed, so the configured fallback equity risk premium was used. Error: {exc}",
            "low",
        )


def _read_first_text_file(payload: bytes) -> str:
    with ZipFile(BytesIO(payload)) as archive:
        names = [name for name in archive.namelist() if name.lower().endswith(".txt")]
        if not names:
            raise ValueError("Kenneth French ZIP did not contain a text file.")
        return archive.read(names[0]).decode("utf-8-sig")


def _latest_annual_mkt_rf_observation(text: str) -> tuple[str, float]:
    latest: tuple[str, float] | None = None
    in_annual_table = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith("annual factors"):
            in_annual_table = True
            continue
        if not in_annual_table:
            continue
        match = re.match(r"^(\d{4})\s+([-+]?\d+(?:\.\d+)?)\s+", stripped)
        if not match:
            continue
        latest = (match.group(1), float(match.group(2)))
    if latest is None:
        raise ValueError("Kenneth French text did not contain a usable annual Mkt-RF observation.")
    return latest
