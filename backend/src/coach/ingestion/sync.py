"""Sync step: copy new activities from a data source into the raw zone.

No parsing and no database here: that is the job of `coach process`.
"""

import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from coach.sources.contract import DataSource
from coach.sources.errors import SourceAuthError, SourceError, SourceRateLimitError
from coach.storage.raw_store import RawStore


@dataclass(frozen=True)
class SyncReport:
    """Outcome of one sync, displayed by the CLI (or returned by the API)."""

    imported: int
    already_present: int
    failed: tuple[str, ...]  # external ids of activities that could not be fetched or saved
    rate_limited: bool  # True if the source stopped us: the report is partial


def compute_since(since: date | None, default_days: int) -> datetime:
    """Start date of the sync: the date asked by the user, else `default_days` ago (UTC)."""
    if since is not None:
        return datetime(since.year, since.month, since.day, tzinfo=UTC)
    return datetime.now(UTC) - timedelta(days=default_days)


def sync(source: DataSource, store: RawStore, since: datetime, delay_s: float) -> SyncReport:
    """Download every activity started since `since` that is not stored yet, oldest first.

    SourceAuthError is not caught: without a valid session, nothing else can work.
    """
    imported = 0
    already_present = 0
    failed: list[str] = []
    rate_limited = False

    for ref in source.list_activities(since):
        if store.exists(ref):
            already_present += 1
            continue
        try:
            fit_bytes = source.fetch_fit(ref)
            store.save(ref, fit_bytes)
        except SourceAuthError:
            raise
        except SourceRateLimitError:
            rate_limited = True
            break
        except SourceError:
            failed.append(ref.external_id)
        else:
            imported += 1
        time.sleep(delay_s)  # be gentle with the source between two downloads

    return SyncReport(imported, already_present, tuple(failed), rate_limited)
