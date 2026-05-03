class ValuationError(Exception):
    """Base exception for valuation failures."""


class DataIngestionError(ValuationError):
    """Raised when financial data cannot be fetched or normalized."""


class ValidationError(ValuationError):
    """Raised when assumptions cannot pass required audit checks."""

