"""Garmin Connect data source implementation."""


import io
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from garminconnect import (
    Garmin,
    GarminConnectAuthenticationError,
    GarminConnectConnectionError,
    GarminConnectTooManyRequestsError,
)

from coach.sources.contract import ActivityRef
from coach.sources.errors import (
    SourceAuthError,
    SourceDataError,
    SourceError,
    SourceRateLimitError,
)

SOURCE_NAME = "garmin"
GARMIN_DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


#----Session-----

def login(email:str, password:str, prompt_mfa: Callable[[], str], tokenstore: Path) -> Garmin: 
    """Login to Garmin Connect, return a client, and save token to tokenstore."""
    garmin = Garmin(email, password, prompt_mfa=prompt_mfa)
    try:
        garmin.login(str(tokenstore))
    except GarminConnectAuthenticationError as e:
        raise SourceAuthError("Garmin rejected the credentials or MFA code") from e
    return garmin


def resume_session(tokenstore: Path) -> Garmin:
    """Reuse saved tokens, never prompts. Used by `coach sync`."""
    garmin = Garmin()
    try:
        garmin.login(str(tokenstore))
    except Exception as e:  # missing, expired or revoked tokens: all mean "log in again"
        raise SourceAuthError("No valid Garmin session, run `coach login`") from e
    return garmin

#----Source -----

@contextmanager
def _translate_errors() -> Iterator[None]:
    """Turn garminconnect exceptions into our own, so callers never import garminconnect."""
    try:
        yield
    except GarminConnectTooManyRequestsError as e:
        raise SourceRateLimitError("Garmin rate limit reached") from e
    except GarminConnectAuthenticationError as e:
        raise SourceAuthError("Garmin session expired, run `coach login`") from e
    except GarminConnectConnectionError as e:
        raise SourceError(f"Garmin connection error: {e}") from e



class GarminConnectSource: 
    """Garmin Connect data source implementation."""

    name = SOURCE_NAME
    
    def __init__(self, garmin: Garmin) -> None:
        self._garmin = garmin

    def list_activities(self, since: datetime) -> list[ActivityRef]:
        """Running activities started on or after 'since', the oldest first."""
        
        today = datetime.now(UTC).date()
        with _translate_errors():
            raw_activities = self._garmin.get_activities_by_date(
                since.date().isoformat(), today.isoformat(), activitytype="running"
            )
            if isinstance(raw_activities, dict):
                raw_activities = raw_activities.get("activityList", [])
            refs = [_to_ref(a) for a in raw_activities]
            return sorted(refs, key=lambda r: r.start_time)

    def fetch_fit(self, ref: ActivityRef) -> bytes:
        """Raw bytes of the FIT file for the activity."""
        with _translate_errors():
            zip_bytes = self._garmin.download_activity(
                ref.external_id, dl_fmt=Garmin.ActivityDownloadFormat.ORIGINAL
            )
        return _extract_single_fit(zip_bytes)

#----Helpers-----

def _to_ref(activity: dict[str, Any]) -> ActivityRef:
    start = datetime.strptime(activity["startTimeGMT"], GARMIN_DATETIME_FORMAT).replace(tzinfo=UTC)
    return ActivityRef(
        source=SOURCE_NAME,
        external_id=str(activity["activityId"]),
        start_time=start,
        summary=activity,
    )

def _extract_single_fit(zip_bytes: bytes) -> bytes:
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
            fit_names = [n for n in archive.namelist() if n.lower().endswith(".fit")]
            if len(fit_names) != 1:
                raise SourceDataError(f"Expected 1 .fit file in the zip, found {len(fit_names)}")
            return archive.read(fit_names[0])
    except zipfile.BadZipFile as e:
        raise SourceDataError("Garmin returned an invalid zip") from e
