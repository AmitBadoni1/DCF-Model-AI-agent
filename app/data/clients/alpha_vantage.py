from __future__ import annotations

from datetime import datetime, timedelta
import json
import time
from urllib.parse import urlencode
from urllib.request import urlopen

from app.core.config import settings
from app.core.audit_log import append_jsonl_log
from app.core.errors import DataIngestionError
from app.data.models import (
    CompanyFinancials,
    HistoricalFinancials,
    MarketData,
    SourceReference,
    TraceableValue,
)


class AlphaVantageClient:
    base_url = "https://www.alphavantage.co/query"
    _last_request_at = 0.0

    def _provider_error(self, message: str) -> DataIngestionError:
        lowered = message.lower()
        if "rate limit" in lowered or "daily rate" in lowered or "calls per day" in lowered:
            return DataIngestionError(
                "Alpha Vantage rate limit reached. Choose provider=yahoo for this run, or retry Alpha Vantage after the quota resets."
            )
        if "premium" in lowered or "subscribe" in lowered:
            return DataIngestionError(
                "Alpha Vantage returned an access notice for this endpoint or API key. Choose provider=yahoo, or verify the Alpha Vantage key and plan."
            )
        return DataIngestionError(message)

    def _request(self, function: str, **params) -> dict:
        elapsed = time.monotonic() - AlphaVantageClient._last_request_at
        if elapsed < 1.2:
            time.sleep(1.2 - elapsed)
        api_key = settings.alpha_vantage_api_key
        if not api_key:
            raise DataIngestionError("Alpha Vantage API key is missing. Set ALPHA_VANTAGE_API_KEY in .env.")
        query = urlencode({"function": function, "apikey": api_key, **params})
        append_jsonl_log(
            "alpha_vantage_calls",
            {
                "event": "request",
                "function": function,
                "symbol": params.get("symbol"),
            },
        )
        with urlopen(f"{self.base_url}?{query}") as response:
            payload = json.loads(response.read().decode("utf-8"))
        AlphaVantageClient._last_request_at = time.monotonic()
        if "Error Message" in payload:
            append_jsonl_log(
                "alpha_vantage_calls",
                {
                    "event": "provider_error",
                    "function": function,
                    "symbol": params.get("symbol"),
                    "error_type": "Error Message",
                },
            )
            raise self._provider_error(payload["Error Message"])
        if "Information" in payload:
            append_jsonl_log(
                "alpha_vantage_calls",
                {
                    "event": "provider_error",
                    "function": function,
                    "symbol": params.get("symbol"),
                    "error_type": "Information",
                },
            )
            raise self._provider_error(payload["Information"])
        append_jsonl_log(
            "alpha_vantage_calls",
            {
                "event": "success",
                "function": function,
                "symbol": params.get("symbol"),
            },
        )
        return payload

    def _reports_up_to(self, reports: list[dict], valuation_date: str | None) -> list[dict]:
        if not valuation_date:
            return reports
        cutoff = datetime.fromisoformat(valuation_date).date()
        filtered = [report for report in reports if datetime.fromisoformat(report["fiscalDateEnding"]).date() <= cutoff]
        return filtered or reports

    def _tv(self, source: SourceReference, name: str, value: float, unit: str, method: str, reasoning: str) -> TraceableValue:
        return TraceableValue(name, value, unit, source, method, reasoning, "medium")

    def _yahoo_close_price(self, ticker: str, valuation_date: str | None, alpha_error: Exception | None = None) -> TraceableValue:
        source = SourceReference(
            source_id=f"yahoo-price-{ticker.lower()}",
            source_type="api",
            name="Yahoo Finance",
            url=f"https://finance.yahoo.com/quote/{ticker}",
            period=f"up to {valuation_date}" if valuation_date else None,
        )
        try:
            import yfinance as yf  # type: ignore
        except ImportError:
            reason = "Alpha Vantage price endpoint was unavailable, and yfinance is not installed for price fallback."
            if alpha_error:
                reason += f" Alpha Vantage error: {alpha_error}"
            return self._tv(source, "current_share_price", 0.0, "currency/share", "missing_price", reason)

        stock = yf.Ticker(ticker)
        if valuation_date:
            cutoff = datetime.fromisoformat(valuation_date).date()
            start = (cutoff - timedelta(days=14)).isoformat()
            end = (cutoff + timedelta(days=1)).isoformat()
            history = stock.history(start=start, end=end)
            if not history.empty:
                eligible = history[history.index.date <= cutoff]
                if not eligible.empty:
                    close_value = float(eligible["Close"].iloc[-1])
                    chosen_date = eligible.index[-1].date().isoformat()
                    return self._tv(
                        source,
                        "current_share_price",
                        close_value,
                        "currency/share",
                        "yahoo_fallback_historical_close",
                        f"Alpha Vantage price endpoint was unavailable; used Yahoo Finance close on {chosen_date}.",
                    )
        else:
            fast_info = getattr(stock, "fast_info", {}) or {}
            close_value = fast_info.get("last_price") or fast_info.get("regular_market_price")
            if close_value:
                return self._tv(
                    source,
                    "current_share_price",
                    float(close_value),
                    "currency/share",
                    "yahoo_fallback_current_price",
                    "Alpha Vantage price endpoint was unavailable; used Yahoo Finance current quote.",
                )
            history = stock.history(period="5d")
            if not history.empty:
                return self._tv(
                    source,
                    "current_share_price",
                    float(history["Close"].iloc[-1]),
                    "currency/share",
                    "yahoo_fallback_recent_close",
                    "Alpha Vantage price endpoint was unavailable; used latest Yahoo Finance close.",
                )

        reason = "Alpha Vantage price endpoint was unavailable, and Yahoo Finance did not return a usable price."
        if alpha_error:
            reason += f" Alpha Vantage error: {alpha_error}"
        return self._tv(source, "current_share_price", 0.0, "currency/share", "missing_price", reason)

    def _current_quote_price(self, ticker: str, source: SourceReference) -> TraceableValue:
        quote = self._request("GLOBAL_QUOTE", symbol=ticker).get("Global Quote", {})
        price = quote.get("05. price") or quote.get("08. previous close")
        if not price:
            return self._tv(source, "current_share_price", 0.0, "currency/share", "missing_global_quote", "Alpha Vantage global quote did not include a usable price.")
        return self._tv(
            source,
            "current_share_price",
            float(price),
            "currency/share",
            "global_quote_price",
            "Current price from Alpha Vantage Global Quote.",
        )

    def _close_price(self, ticker: str, valuation_date: str | None, source: SourceReference) -> TraceableValue:
        if not valuation_date:
            try:
                return self._current_quote_price(ticker, source)
            except DataIngestionError as exc:
                return self._yahoo_close_price(ticker, valuation_date, exc)

        try:
            series = self._request("TIME_SERIES_DAILY", symbol=ticker, outputsize="full").get("Time Series (Daily)", {})
        except DataIngestionError as exc:
            return self._yahoo_close_price(ticker, valuation_date, exc)
        if not series:
            return self._tv(source, "current_share_price", 0.0, "currency/share", "missing_time_series", "Alpha Vantage daily time series was unavailable.")
        dates = sorted(series.keys())
        target_date = valuation_date or dates[-1]
        eligible = [date for date in dates if date <= target_date]
        chosen_date = eligible[-1] if eligible else dates[-1]
        close_value = float(series[chosen_date]["4. close"])
        return self._tv(
            source,
            "current_share_price",
            close_value,
            "currency/share",
            "historical_close_on_or_before_valuation_date",
            f"Alpha Vantage daily close on or before {target_date}; using {chosen_date}.",
        )

    def fetch_company_financials(self, ticker: str, valuation_date: str | None = None) -> CompanyFinancials:
        overview = self._request("OVERVIEW", symbol=ticker)
        income = self._request("INCOME_STATEMENT", symbol=ticker)
        cashflow = self._request("CASH_FLOW", symbol=ticker)
        balance = self._request("BALANCE_SHEET", symbol=ticker)

        income_reports = self._reports_up_to(income.get("annualReports", []), valuation_date)
        cashflow_reports = self._reports_up_to(cashflow.get("annualReports", []), valuation_date)
        balance_reports = self._reports_up_to(balance.get("annualReports", []), valuation_date)
        if not income_reports or not cashflow_reports:
            raise DataIngestionError(f"No usable Alpha Vantage statements for {ticker}.")

        source = SourceReference(
            source_id=f"alpha-vantage-{ticker.lower()}",
            source_type="api",
            name="Alpha Vantage",
            url=f"https://www.alphavantage.co/query?function=OVERVIEW&symbol={ticker}",
            period=f"up to {valuation_date}" if valuation_date else None,
        )

        years = [datetime.fromisoformat(report["fiscalDateEnding"]).year for report in reversed(income_reports)]
        revenue = [float(report.get("totalRevenue") or 0.0) for report in reversed(income_reports)]
        ebit = [float(report.get("ebit") or 0.0) for report in reversed(income_reports)]
        free_cash_flow = []
        for report in reversed(cashflow_reports):
            ocf = float(report.get("operatingCashflow") or 0.0)
            capex = abs(float(report.get("capitalExpenditures") or 0.0))
            free_cash_flow.append(ocf - capex)

        latest_balance = balance_reports[0] if balance_reports else {}
        cash_value = float(latest_balance.get("cashAndCashEquivalentsAtCarryingValue") or latest_balance.get("cashAndShortTermInvestments") or 0.0)
        debt_value = float(latest_balance.get("shortLongTermDebtTotal") or latest_balance.get("longTermDebt") or 0.0)
        interest_expense = abs(float(income_reports[0].get("interestExpense") or 0.0))
        shares_outstanding = float(overview.get("SharesOutstanding") or 0.0)
        beta = float(overview.get("Beta") or 1.0)

        price = self._close_price(ticker, valuation_date, source)
        sources = [source]
        if price.source and price.source.source_id != source.source_id:
            sources.append(price.source)

        return CompanyFinancials(
            ticker=ticker.upper(),
            company_name=overview.get("Name") or ticker.upper(),
            currency=overview.get("Currency") or "USD",
            historical=HistoricalFinancials(
                years=years[-len(revenue):],
                revenue=revenue,
                ebit=ebit,
                free_cash_flow=free_cash_flow[-len(revenue):],
            ),
            market_data=MarketData(
                price=price,
                shares_outstanding=self._tv(source, "shares_outstanding", shares_outstanding, "shares", "overview_field", "Shares outstanding from Alpha Vantage company overview."),
                beta=self._tv(source, "beta", beta, "x", "overview_field", "Beta from Alpha Vantage company overview."),
                cash=self._tv(source, "cash", cash_value, "currency", "latest_balance_sheet", "Cash from Alpha Vantage balance sheet."),
                debt=self._tv(source, "debt", debt_value, "currency", "latest_balance_sheet", "Debt from Alpha Vantage balance sheet."),
                interest_expense=self._tv(source, "interest_expense", interest_expense, "currency/year", "income_statement_field", "Interest expense from Alpha Vantage income statement."),
            ),
            sources=sources,
            valuation_date=valuation_date,
        )
