"""Custom exceptions for ChainAnalyticsDashboard."""
from __future__ import annotations


class ChainAnalyticsError(Exception):
    """Base exception for the application."""

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ConnectorError(ChainAnalyticsError):
    """Error in blockchain/API connector."""
    pass


class RPCError(ConnectorError):
    """RPC call failed."""
    pass


class ExplorerAPIError(ConnectorError):
    """Explorer API call failed."""
    pass


class DeFiAPIError(ConnectorError):
    """DeFi API call failed."""
    pass


class RateLimitError(ConnectorError):
    """API rate limit exceeded."""
    pass


class AgentError(ChainAnalyticsError):
    """Agent processing error."""
    pass


class IndexerError(AgentError):
    """Indexer-specific error."""
    pass


class PatternDetectionError(AgentError):
    """Pattern detection error."""
    pass


class AnalysisError(ChainAnalyticsError):
    """Analysis computation error."""
    pass


class StorageError(ChainAnalyticsError):
    """Database/storage error."""
    pass


class ConfigurationError(ChainAnalyticsError):
    """Configuration error."""
    pass


class ValidationError(ChainAnalyticsError):
    """Data validation error."""
    pass


class ReportGenerationError(AgentError):
    """Report generation error."""
    pass


class NetworkError(ChainAnalyticsError):
    """Network connectivity error."""
    pass


class TimeoutError(ChainAnalyticsError):
    """Operation timeout."""
    pass


class InsufficientDataError(AnalysisError):
    """Not enough data for analysis."""
    pass


class ChainNotSupportedError(ConfigurationError):
    """Chain not supported."""
    pass
