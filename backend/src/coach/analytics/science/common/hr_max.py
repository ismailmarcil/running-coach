"""The HR max an analysis uses: the value entered by the user, else the one set in the
watch (science.md §2 for EF, §14 step 0 for the speed by heart-rate band). Pure.

Which watch value is passed depends on the analysis: the one of the run for EF, the most
recent one for a period.
"""

from enum import StrEnum


class HrMaxSource(StrEnum):
    """Where the HR max used by an analysis comes from."""

    ENTERED = "entered"  # coach profile --hr-max
    WATCH = "watch"  # set in the watch, read from the FIT file


def choose_hr_max(entered_bpm: int | None, watch_bpm: int | None) -> int | None:
    """The HR max entered by the user, else the one set in the watch."""
    return entered_bpm if entered_bpm is not None else watch_bpm


def hr_max_source(entered_bpm: int | None, watch_bpm: int | None) -> HrMaxSource | None:
    """Where the value choose_hr_max returns comes from; None when it returns None."""
    if entered_bpm is not None:
        return HrMaxSource.ENTERED
    if watch_bpm is not None:
        return HrMaxSource.WATCH
    return None
