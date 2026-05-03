from __future__ import annotations

from app.core.config import settings
from app.core.errors import DataIngestionError
from app.data.models import CompanyFinancials


class YahooFinanceClient:
    """Thin optional adapter around yfinance.

    The deterministic valuation engine does not depend on yfinance. This
    adapter is intentionally isolated so production data fetches can be swapped
    or cached without touching valuation logic.
    """

    def fetch_company_financials(self, ticker: str, valuation_date: str | None = None) -> CompanyFinancials:
        try:
            import yfinance as yf  # type: ignore
        except ImportError as exc:
            raise DataIngestionError(
                "yfinance is not installed. Install optional data dependencies "
                "or use SampleDataClient."
            ) from exc

        cache_dir = settings.data_cache_dir / "yfinance"
        cache_dir.mkdir(parents=True, exist_ok=True)
        yf.set_tz_cache_location(str(cache_dir))

        stock = yf.Ticker(ticker)
        info = stock.info
        financials = stock.financials
        cashflow = stock.cashflow
        balance_sheet = stock.balance_sheet
        price_history = None
        if valuation_date:
            price_history = stock.history(start=valuation_date, end=valuation_date)
            if price_history.empty:
                price_history = stock.history(period="1mo", end=valuation_date)

        if financials.empty or cashflow.empty:
            raise DataIngestionError(f"No usable Yahoo Finance statements for {ticker}.")

        from app.data.normalization import normalize_yfinance

        return normalize_yfinance(
            ticker=ticker,
            info=info,
            financials=financials,
            cashflow=cashflow,
            balance_sheet=balance_sheet,
            valuation_date=valuation_date,
            price_history=price_history,
        )
