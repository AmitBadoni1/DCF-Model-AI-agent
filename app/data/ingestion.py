from __future__ import annotations

from app.data.clients.alpha_vantage import AlphaVantageClient
from app.data.clients.sample import SampleDataClient
from app.data.clients.yahoo_finance import YahooFinanceClient
from app.data.reconciliation import reconcile_financials
from app.data.models import CompanyFinancials
from app.core.config import settings
from app.core.errors import DataIngestionError


def fetch_financials(ticker: str, provider: str = "auto", valuation_date: str | None = None) -> CompanyFinancials:
    if provider == "auto":
        provider = "sample" if ticker.upper() == "SAMPLE" else "yahoo"
    if provider == "sample":
        return SampleDataClient().fetch_company_financials(ticker)
    if provider == "yahoo":
        return YahooFinanceClient().fetch_company_financials(ticker, valuation_date=valuation_date)
    if provider == "alphavantage":
        return AlphaVantageClient().fetch_company_financials(ticker, valuation_date=valuation_date)
    if provider == "blended":
        if not settings.alpha_vantage_enabled:
            return YahooFinanceClient().fetch_company_financials(ticker, valuation_date=valuation_date)
        yahoo_error = None
        alpha_error = None
        yahoo = None
        alpha = None
        try:
            yahoo = YahooFinanceClient().fetch_company_financials(ticker, valuation_date=valuation_date)
        except Exception as exc:  # pragma: no cover - depends on optional network dependency
            yahoo_error = exc
        try:
            alpha = AlphaVantageClient().fetch_company_financials(ticker, valuation_date=valuation_date)
        except Exception as exc:  # pragma: no cover - depends on network
            alpha_error = exc
        if yahoo is None and alpha is None:
            raise ValueError(f"Unable to fetch {ticker} from Yahoo or Alpha Vantage: {yahoo_error}; {alpha_error}")
        return reconcile_financials(yahoo, alpha, valuation_date=valuation_date)
    raise ValueError(f"Unsupported provider: {provider}")
