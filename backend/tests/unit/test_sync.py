"""Unit tests for the sync step, with an in-memory fake source and a RawStore on `tmp_path`.

No network: FakeSource stands in for Garmin and respects the DataSource contract.
"""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from coach.ingestion.sync import compute_since, sync
from coach.sources.contract import ActivityRef
from coach.sources.errors import SourceAuthError, SourceDataError, SourceRateLimitError
from coach.storage.raw_store import RawStore

SINCE = datetime(2026, 1, 1, tzinfo=UTC)


class FakeSource:
    """In-memory DataSource: serves fake FIT bytes and can raise an error for chosen ids."""

    name = "garmin"

    def __init__(self, activity_ids: list[str]) -> None:
        self.refs = [
            ActivityRef(
                source=self.name,
                external_id=activity_id,
                start_time=SINCE + timedelta(days=day),
                summary={"activityId": activity_id},
            )
            for day, activity_id in enumerate(activity_ids)
        ]
        self.errors: dict[str, BaseException] = {}  # external_id -> exception raised by fetch_fit
        self.fetched_ids: list[str] = []  # every id passed to fetch_fit, to count downloads

    def list_activities(self, since: datetime) -> list[ActivityRef]:
        return [ref for ref in self.refs if ref.start_time >= since]

    def fetch_fit(self, ref: ActivityRef) -> bytes:
        self.fetched_ids.append(ref.external_id)
        if ref.external_id in self.errors:
            raise self.errors[ref.external_id]
        return f"fit-{ref.external_id}".encode()


def stored_fit_ids(raw_root: Path) -> list[str]:
    """Ids of the FIT files present in the raw zone, sorted."""
    return sorted(path.stem for path in (raw_root / "garmin" / "fit").glob("*.fit"))


# ---- sync ----


def test_sync_imports_every_new_activity(tmp_path: Path) -> None:
    source = FakeSource(["1", "2", "3"])

    report = sync(source, RawStore(tmp_path), SINCE, delay_s=0)

    assert report.imported == 3
    assert report.already_present == 0
    assert report.failed == ()
    assert not report.rate_limited
    assert stored_fit_ids(tmp_path) == ["1", "2", "3"]


def test_second_sync_downloads_nothing(tmp_path: Path) -> None:
    """Spec acceptance criterion: two syncs in a row, the second one imports nothing."""
    source = FakeSource(["1", "2"])
    store = RawStore(tmp_path)
    sync(source, store, SINCE, delay_s=0)
    source.fetched_ids.clear()

    report = sync(source, store, SINCE, delay_s=0)

    assert report.imported == 0
    assert report.already_present == 2
    assert source.fetched_ids == []  # no download at all


def test_rate_limit_stops_sync_and_next_sync_resumes(tmp_path: Path) -> None:
    """Spec acceptance criterion: interrupted by a 429 then relaunched, no gap and no duplicate."""
    source = FakeSource(["1", "2", "3"])
    store = RawStore(tmp_path)
    source.errors["2"] = SourceRateLimitError("429")

    first = sync(source, store, SINCE, delay_s=0)

    assert first.rate_limited
    assert first.imported == 1
    assert "3" not in source.fetched_ids  # stopped right after the 429
    assert stored_fit_ids(tmp_path) == ["1"]

    source.errors.clear()  # the rate limit is over
    second = sync(source, store, SINCE, delay_s=0)

    assert second.imported == 2
    assert second.already_present == 1
    assert stored_fit_ids(tmp_path) == ["1", "2", "3"]


def test_ctrl_c_stops_sync_and_next_sync_resumes(tmp_path: Path) -> None:
    """Spec acceptance criterion: interrupted by Ctrl+C then relaunched, no gap and no duplicate."""
    source = FakeSource(["1", "2", "3"])
    store = RawStore(tmp_path)
    source.errors["2"] = KeyboardInterrupt()  # what Python raises on Ctrl+C

    with pytest.raises(KeyboardInterrupt):
        sync(source, store, SINCE, delay_s=0)
    assert stored_fit_ids(tmp_path) == ["1"]

    source.errors.clear()
    report = sync(source, store, SINCE, delay_s=0)

    assert report.imported == 2
    assert stored_fit_ids(tmp_path) == ["1", "2", "3"]


def test_failed_activity_is_reported_and_sync_continues(tmp_path: Path) -> None:
    source = FakeSource(["1", "2", "3"])
    source.errors["2"] = SourceDataError("no FIT in the zip")

    report = sync(source, RawStore(tmp_path), SINCE, delay_s=0)

    assert report.failed == ("2",)
    assert report.imported == 2
    assert not report.rate_limited
    assert stored_fit_ids(tmp_path) == ["1", "3"]


def test_auth_error_propagates(tmp_path: Path) -> None:
    source = FakeSource(["1"])
    source.errors["1"] = SourceAuthError("session expired")

    with pytest.raises(SourceAuthError):
        sync(source, RawStore(tmp_path), SINCE, delay_s=0)


# ---- compute_since ----


def test_compute_since_uses_given_date_at_midnight_utc() -> None:
    assert compute_since(date(2026, 3, 15), default_days=365) == datetime(2026, 3, 15, tzinfo=UTC)


def test_compute_since_defaults_to_default_days_ago() -> None:
    before = datetime.now(UTC)
    since = compute_since(None, default_days=30)
    after = datetime.now(UTC)

    # now() moves during the call, so we check that the result is between two bounds.
    assert before - timedelta(days=30) <= since <= after - timedelta(days=30)
