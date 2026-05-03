from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from urllib.request import Request, urlopen

from app.core.config import settings


SEC_USER_AGENT = "TransparentDCF/0.1 contact@example.com"
_TICKER_INDEX_TTL = timedelta(days=7)


def _sec_cache_dir() -> Path:
    path = settings.data_cache_dir / "sec"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _read_json_url(url: str, timeout: int = 8) -> dict:
    request = Request(url, headers={"User-Agent": SEC_USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _ticker_index_cache_path() -> Path:
    return _sec_cache_dir() / "company_tickers.json"


def _load_ticker_index() -> dict:
    cache_path = _ticker_index_cache_path()
    if cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            retrieved_at = datetime.fromisoformat(cached.get("retrieved_at", ""))
            if datetime.now(timezone.utc) - retrieved_at < _TICKER_INDEX_TTL:
                return cached.get("payload", {})
        except Exception:
            pass

    payload = _read_json_url("https://www.sec.gov/files/company_tickers.json")
    cache_path.write_text(
        json.dumps({"retrieved_at": datetime.now(timezone.utc).isoformat(), "payload": payload}, indent=2),
        encoding="utf-8",
    )
    return payload


def cik_for_ticker(ticker: str) -> str | None:
    symbol = ticker.upper()
    try:
        entries = _load_ticker_index().values()
    except Exception:
        return None
    for entry in entries:
        if str(entry.get("ticker", "")).upper() == symbol:
            return str(entry.get("cik_str", "")).zfill(10)
    return None


def latest_10k_url(ticker: str) -> str | None:
    cik = cik_for_ticker(ticker)
    if not cik:
        return None
    try:
        payload = _read_json_url(f"https://data.sec.gov/submissions/CIK{cik}.json", timeout=5)
        recent = payload.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        accession_numbers = recent.get("accessionNumber", [])
        primary_documents = recent.get("primaryDocument", [])
        for index, form in enumerate(forms):
            if form == "10-K":
                accession = accession_numbers[index].replace("-", "")
                document = primary_documents[index]
                return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}/{document}"
    except Exception:
        return None
    return None
