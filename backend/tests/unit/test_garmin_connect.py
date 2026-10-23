"""Unit tests for GarminConnectSource, with a fake Garmin client (no network).

The garminconnect exceptions are imported through coach.sources.garmin_connect, so that
`garminconnect` itself is only ever imported in that module (architecture rule).
"""

import io
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from coach.sources.contract import ActivityRef
from coach.sources.errors import SourceAuthError, SourceDataError, SourceError, SourceRateLimitError
from coach.sources.garmin_connect import (
    Garmin,
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
    GarminConnectSource,
    GarminConnectTooManyRequestsError,
    resume_session,
)

SINCE = datetime(2026, 10, 1, tzinfo=UTC)


class FakeGarminClient:
    """Stands in for `garminconnect.Garmin`: returns canned answers and records the calls."""

    def __init__(
        self,
        activities: Any = None,
        zip_bytes: bytes = b"",
        error: Exception | None = None,
    ) -> None:
        self.activities = activities if activities is not None else []
        self.zip_bytes = zip_bytes
        self.error = error  # raised by every call when set
        self.list_kwargs: dict[str, Any] = {}
        self.download_format: Any = None

    def get_activities_by_date(self, startdate: str, enddate: str, **kwargs: Any) -> Any:
        self.list_kwargs = {"startdate": startdate, "enddate": enddate, **kwargs}
        if self.error:
            raise self.error
        return self.activities

    def download_activity(self, activity_id: str, dl_fmt: Any) -> bytes:
        self.download_format = dl_fmt
        if self.error:
            raise self.error
        return self.zip_bytes


def garmin_activity(activity_id: int, start_time_gmt: str) -> dict[str, Any]:
    """Minimal activity summary, shaped like Garmin's JSON."""
    return {"activityId": activity_id, "startTimeGMT": start_time_gmt, "activityName": "Run"}


def make_zip(files: dict[str, bytes]) -> bytes:
    """Build a zip archive in memory, like the ORIGINAL download of Garmin."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def make_ref() -> ActivityRef:
    return ActivityRef(source="garmin", external_id="111", start_time=SINCE)


# ---- list_activities ----


def test_list_activities_returns_refs_sorted_oldest_first_in_utc() -> None:
    client = FakeGarminClient(
        activities=[
            garmin_activity(222, "2026-10-05 18:00:00"),  # Garmin returns the newest first
            garmin_activity(111, "2026-10-02 07:30:00"),
        ]
    )

    refs = GarminConnectSource(client).list_activities(SINCE)

    assert [ref.external_id for ref in refs] == ["111", "222"]
    assert refs[0].source == "garmin"
    assert refs[0].start_time == datetime(2026, 10, 2, 7, 30, tzinfo=UTC)
    assert refs[0].summary == garmin_activity(111, "2026-10-02 07:30:00")


def test_list_activities_accepts_a_dict_with_activity_list() -> None:
    """Some Garmin answers are a dict wrapping the list (known pitfall, see CLAUDE.md)."""
    client = FakeGarminClient(
        activities={"activityList": [garmin_activity(111, "2026-10-02 07:30:00")]}
    )

    refs = GarminConnectSource(client).list_activities(SINCE)

    assert [ref.external_id for ref in refs] == ["111"]


def test_list_activities_asks_garmin_for_running_only_since_the_given_date() -> None:
    client = FakeGarminClient()

    GarminConnectSource(client).list_activities(SINCE)

    assert client.list_kwargs["startdate"] == "2026-10-01"
    assert client.list_kwargs["activitytype"] == "running"


# ---- fetch_fit ----


def test_fetch_fit_extracts_the_fit_from_the_original_zip() -> None:
    client = FakeGarminClient(zip_bytes=make_zip({"111_ACTIVITY.fit": b"fit content"}))

    fit_bytes = GarminConnectSource(client).fetch_fit(make_ref())

    assert fit_bytes == b"fit content"
    assert client.download_format == Garmin.ActivityDownloadFormat.ORIGINAL  # never TCX


def test_fetch_fit_rejects_a_zip_without_fit() -> None:
    client = FakeGarminClient(zip_bytes=make_zip({"readme.txt": b"no fit here"}))

    with pytest.raises(SourceDataError):
        GarminConnectSource(client).fetch_fit(make_ref())


def test_fetch_fit_rejects_a_zip_with_several_fits() -> None:
    client = FakeGarminClient(zip_bytes=make_zip({"a.fit": b"1", "b.fit": b"2"}))

    with pytest.raises(SourceDataError):
        GarminConnectSource(client).fetch_fit(make_ref())


def test_fetch_fit_rejects_bytes_that_are_not_a_zip() -> None:
    client = FakeGarminClient(zip_bytes=b"not a zip")

    with pytest.raises(SourceDataError):
        GarminConnectSource(client).fetch_fit(make_ref())


# ---- error translation ----


def test_rate_limit_is_translated_to_source_rate_limit_error() -> None:
    client = FakeGarminClient(error=GarminConnectTooManyRequestsError("429"))

    with pytest.raises(SourceRateLimitError):
        GarminConnectSource(client).fetch_fit(make_ref())


def test_authentication_error_is_translated_to_source_auth_error() -> None:
    client = FakeGarminClient(error=GarminConnectAuthenticationError("expired"))

    with pytest.raises(SourceAuthError):
        GarminConnectSource(client).list_activities(SINCE)


def test_connection_error_is_translated_to_source_error() -> None:
    client = FakeGarminClient(error=GarminConnectConnectionError("timeout"))

    with pytest.raises(SourceError):
        GarminConnectSource(client).list_activities(SINCE)


# ---- session ----


def test_resume_session_without_tokens_raises_source_auth_error(tmp_path: Path) -> None:
    """No token in the folder: the library fails locally, before any network call."""
    with pytest.raises(SourceAuthError):
        resume_session(tmp_path / "no_tokens_here")
