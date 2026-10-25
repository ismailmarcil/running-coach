"""Errors raised by data sources (Garmin, imported FIT files, demo etc)."""


class SourceError(Exception):
    """Base class for all data source errors."""


class SourceAuthError(SourceError):
    """Missing, expired or rejected credentials/tokens."""


class SourceRateLimitError(SourceError):
    """The remote service asked us to slow down (HTTP 429)."""


class SourceDataError(SourceError):
    """The remote service returned something unexpected (e.g. no FIT in the zip)."""
