"""Contract shared by every data source (Garmin, imported FIT files, demo etc).
 
The rest of the application depends only on this module, never on a concrete source.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Protocol


@dataclass(frozen=True)
class ActivityRef : 
    """lighteight pointer to an activity in a data source (no FIT content)"""

    source: str  # "garmin", "imported_fit_file", "demo", etc ...
    external_id: str  # actvity id in the source.
    start_time: datetime #UTC, timezone-aware
    summary: dict[str, Any] | None =  field(default=None, compare=False)

    def __post_init__(self) -> None: 
        #verifies that start_time is timezone-aware and in UTC
        if self.start_time.utcoffset() != timedelta(0):
            raise ValueError("ActivityRef.start_time must be timezone-aware and in UTC")

class DataSource(Protocol):
    """Contract every data source must fulfil"""

    name : str
    
    def list_activities(self,since: datetime) -> list[ActivityRef]:
        """Running activities started on or after 'since', the oldest first."""
        ...

    def fetch_fit(self,ref: ActivityRef) -> bytes:
        """Raw bytes of the FIT file for the activity."""
        ...