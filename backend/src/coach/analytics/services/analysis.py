"""EF and decoupling of one run (F9), the service of the Activity page: database rows ->
pure analysis (science/ef/ef.py) -> read models. The EF over a period is in progress.py.

Computed on demand at each call, never stored: a new HR max, label or parameter applies
at once to the whole history. Shared by the API and, later, the coach. The caller
provides the Session and the parameters.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from coach.analytics.models import ActivityAnalysis, AnalysisPortion
from coach.analytics.science.common.hr_max import choose_hr_max
from coach.analytics.science.common.parameters import EfParameters
from coach.analytics.science.ef.ef import (
    Portion,
    RunAnalysis,
    RunLabel,
    analyse_run,
    mean_abs_grade_pct,
    segments_from_laps,
)
from coach.db import repositories
from coach.db.tables import ActivityRow, LabelRow, LapRow
from coach.domain.models import LabelFamily, Lap


def get_activity_analysis(
    session: Session, activity_id: int, params: EfParameters
) -> ActivityAnalysis | None:
    """EF and decoupling of one run, or None if the id is unknown."""
    row = repositories.get_activity(session, activity_id)
    if row is None:
        return None
    entered_hr_max = repositories.get_entered_hr_max(session)
    labels = repositories.labels_by_activity(session, [row.id]).get(row.id, [])
    return _to_activity_analysis(row, analyse_stored_run(row, labels, entered_hr_max, params))


def analyse_stored_run(
    row: ActivityRow,
    labels: Sequence[LabelRow],
    entered_hr_max: int | None,
    params: EfParameters,
) -> RunAnalysis:
    """Run ef-1 on one stored run, with its labels (F10). Also used by progress.py.

    HR max: the entered one, else the watch value of this run. Grade: from the elevation
    corrected by Garmin, stored on the run (None, hence grade_unknown, without it).
    """
    segments = segments_from_laps([_to_lap(lap) for lap in row.laps])
    hr_max = choose_hr_max(entered_hr_max, row.watch_hr_max)
    grade = mean_abs_grade_pct(row.elevation_gain_m, row.elevation_loss_m, row.distance_m)
    run_labels = frozenset(
        RunLabel(code=label.code, family=LabelFamily(label.family)) for label in labels
    )
    return analyse_run(segments, hr_max, row.sub_sport, grade, params, labels=run_labels)


def _to_lap(row: LapRow) -> Lap:
    """Stored lap -> domain lap, the input of segments_from_laps."""
    return Lap(
        index=row.lap_index,
        start_time_utc=row.start_time_utc,
        end_time_utc=row.end_time_utc,
        distance_m=row.distance_m,
        timer_time_s=row.timer_time_s,
        elapsed_time_s=row.elapsed_time_s,
        avg_speed_mps=row.avg_speed_mps,
        avg_hr=row.avg_hr,
        max_hr=row.max_hr,
        trigger=row.trigger,
    )


def _to_activity_analysis(row: ActivityRow, analysis: RunAnalysis) -> ActivityAnalysis:
    return ActivityAnalysis(
        activity_id=row.id,
        algorithm_version=analysis.algorithm_version,
        analysable=analysis.analysable,
        reasons=list(analysis.reasons),
        portion=None if analysis.portion is None else _to_portion(analysis.portion, row),
        ef=analysis.ef,
        decoupling_pct=analysis.decoupling_pct,
        decoupling_verdict=analysis.decoupling_verdict,
        flags=list(analysis.flags),
        reliability=analysis.reliability,
    )


def _to_portion(portion: Portion, row: ActivityRow) -> AnalysisPortion:
    # Same offset for the whole run: a run never changes timezone in V1.
    utc_offset = row.start_time_local - row.start_time_utc.replace(tzinfo=None)
    return AnalysisPortion(
        first_lap=portion.first_lap,
        last_lap=portion.last_lap,
        lap_count=portion.lap_count,
        start_time_local=_to_local(portion.start_utc, utc_offset),
        end_time_local=_to_local(portion.end_utc, utc_offset),
        duration_s=portion.duration_s,
        distance_m=portion.distance_m,
        first_lap_fraction=portion.first_lap_fraction,
    )


def _to_local(instant_utc: datetime, utc_offset: timedelta) -> datetime:
    """Aware UTC instant -> naive local wall-clock time."""
    return instant_utc.replace(tzinfo=None) + utc_offset
