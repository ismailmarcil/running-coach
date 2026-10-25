"""Errors raised by the FIT parser."""


class FitParseError(Exception):
    """The bytes cannot become a ParsedActivity: not a FIT, no session, missing field..."""


class NotRunningError(FitParseError):
    """A valid FIT file, but the activity is not a run."""
