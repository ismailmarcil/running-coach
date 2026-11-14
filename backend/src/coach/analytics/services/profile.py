"""The runner's profile (F9: HR max): read it, and change what the user entered.

Shared by the CLI now, and later by the analyses and the API. The caller provides the
Session and owns the transaction.
"""

from sqlalchemy.orm import Session

from coach.analytics.models import HrMaxProfile
from coach.db import repositories

# Accepted range for an entered HR max: rejects typos (18, 1820) without judging the runner.
HR_MAX_MIN_BPM = 100
HR_MAX_MAX_BPM = 230


def get_hr_max_profile(session: Session) -> HrMaxProfile:
    """The entered HR max and the most recent watch HR max, each None when unknown."""
    latest_watch = repositories.latest_watch_hr_max(session)
    return HrMaxProfile(
        entered_bpm=repositories.get_entered_hr_max(session),
        latest_watch_bpm=None if latest_watch is None else latest_watch[0],
        latest_watch_date=None if latest_watch is None else latest_watch[1],
    )


def set_hr_max(session: Session, bpm: int) -> None:
    """Store the HR max entered by the user. Raises ValueError outside the accepted range."""
    if not HR_MAX_MIN_BPM <= bpm <= HR_MAX_MAX_BPM:
        raise ValueError(f"HR max must be between {HR_MAX_MIN_BPM} and {HR_MAX_MAX_BPM} bpm")
    repositories.set_entered_hr_max(session, bpm)


def clear_hr_max(session: Session) -> None:
    """Forget the entered HR max: each run then uses the HR max of its watch."""
    repositories.set_entered_hr_max(session, None)
