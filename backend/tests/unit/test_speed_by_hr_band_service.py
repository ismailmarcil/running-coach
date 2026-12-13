"""Tests of the speed by heart-rate band service (science.md §14): database -> calculation
-> API model. The calculation itself is tested in test_speed_by_hr_band_*.py; here, what
the service reads and adds (period, label filter, HR max, local dates, paces, order).

Each run is the steady run of test_speed_by_hr_band_period.py, stored: 2.5 m/s (400 s/km)
and 150 bpm, one point every 4 s from 0 to 1200 s. After the warm-up and the first slice
of its stretch: 9 slices, 540 s, in one band (75-80 % of a watch HR max of 200).
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.analytics.models import SpeedByHrBandResult
from coach.analytics.science.common.hr_max import HrMaxSource
from coach.analytics.science.common.parameters import SpeedByHrBandParameters
from coach.analytics.science.speed_by_hr_band.bands import BandStatus
from coach.analytics.science.speed_by_hr_band.period import ResultStatus
from coach.analytics.services.speed_by_hr_band import get_speed_by_hr_band
from coach.db import repositories
from coach.db.tables import ActivityRow, RecordRow
from stored_runs import FROM, TO, add_run, label, new_engine

PARAMS = SpeedByHrBandParameters()
SPEED = 2.5  # m/s
PACE = 400.0  # s/km, at 2.5 m/s


@pytest.fixture
def engine() -> Engine:
    return new_engine()


def add_steady_run(engine: Engine, day: date, heart_rate: int = 150, **kwargs) -> int:
    """A run of the period (stored_runs.add_run) with the points of a steady run."""
    run_id = add_run(engine, day, **kwargs)
    with Session(engine) as session, session.begin():
        start = session.get_one(ActivityRow, run_id).start_time_utc
        session.add_all(
            RecordRow(
                activity_id=run_id,
                record_index=i + 1,
                lap_index=1,
                time_utc=start + timedelta(seconds=s),
                timer_segment=1,
                heart_rate=heart_rate,
                speed_mps=None,
                distance_m=SPEED * s,
            )
            for i, s in enumerate(range(0, 1201, 4))
        )
    return run_id


def compute(engine: Engine, **kwargs) -> SpeedByHrBandResult:
    with Session(engine) as session:
        return get_speed_by_hr_band(session, FROM, TO, PARAMS, **kwargs)


def test_six_steady_runs_give_one_band_with_its_paces(engine: Engine) -> None:
    for day in range(1, 7):
        add_steady_run(engine, date(2026, 10, day))

    result = compute(engine)

    assert result.status == ResultStatus.OK
    assert result.algorithm_version == "speed-by-hr-band-1"
    assert (result.hr_max_bpm, result.hr_max_source) == (200, HrMaxSource.WATCH)
    assert (result.period_from, result.period_to) == (FROM, TO)
    assert result.runs_count == 6
    assert (result.period_runs_count, result.min_runs_per_band) == (6, 6)
    [band] = result.bands
    assert (band.band_start_pct, band.band_end_pct) == (75, 80)
    assert (band.band_start_bpm, band.band_end_bpm) == (150, 160)
    assert (band.status, band.runs_count) == (BandStatus.OK, 6)
    assert band.duration_s == pytest.approx(6 * 540)
    assert band.mean_pace_s_per_km == pytest.approx(PACE)
    assert band.slow_quartile_pace_s_per_km == pytest.approx(PACE)
    assert band.fast_quartile_pace_s_per_km == pytest.approx(PACE)
    segment = band.segments[0]
    assert (segment.local_date, segment.hr_pct) == (date(2026, 10, 1), pytest.approx(75.0))
    assert (segment.distance_m, segment.duration_s) == (pytest.approx(1350), pytest.approx(540))
    assert segment.pace_s_per_km == pytest.approx(PACE)


def test_segments_are_oldest_run_first_whatever_the_order_of_storage(engine: Engine) -> None:
    late = add_steady_run(engine, date(2026, 10, 20))
    early = add_steady_run(engine, date(2026, 10, 5))

    [band] = compute(engine).bands

    assert [s.activity_id for s in band.segments] == [early, late]
    assert [s.local_date for s in band.segments] == [date(2026, 10, 5), date(2026, 10, 20)]


def test_a_band_with_fewer_than_six_runs_has_no_pace_but_keeps_its_segments(
    engine: Engine,
) -> None:
    for day in range(1, 6):
        add_steady_run(engine, date(2026, 10, day))

    result = compute(engine)

    assert result.status == ResultStatus.OK
    [band] = result.bands
    assert (band.status, band.runs_count, len(band.segments)) == (
        BandStatus.NOT_ENOUGH_RUNS,
        5,
        5,
    )
    assert band.mean_pace_s_per_km is None
    assert band.slow_quartile_pace_s_per_km is None
    assert band.fast_quartile_pace_s_per_km is None


def test_the_entered_hr_max_wins_over_the_watch_one(engine: Engine) -> None:
    add_steady_run(engine, date(2026, 10, 1))
    with Session(engine) as session, session.begin():
        repositories.set_entered_hr_max(session, 150)  # 150 bpm = 100 %

    result = compute(engine)

    assert (result.hr_max_bpm, result.hr_max_source) == (150, HrMaxSource.ENTERED)
    assert [(b.band_start_pct, b.band_end_pct) for b in result.bands] == [(95, 100)]


def test_without_any_hr_max_nothing_is_computed(engine: Engine) -> None:
    add_steady_run(engine, date(2026, 10, 1), watch_hr_max=None)

    result = compute(engine)

    assert result.status == ResultStatus.HR_MAX_UNKNOWN
    assert (result.hr_max_bpm, result.hr_max_source) == (None, None)
    assert (result.runs_count, result.bands) == (0, [])
    assert result.period_runs_count == 1


def test_a_period_without_run_has_no_steady_stretch(engine: Engine) -> None:
    """The HR max is known, from a run before the period: only the runs are missing."""
    add_steady_run(engine, FROM - timedelta(days=1))

    result = compute(engine)

    assert result.status == ResultStatus.NO_STEADY_STRETCH
    assert result.hr_max_bpm == 200
    assert (result.runs_count, result.period_runs_count, result.bands) == (0, 0, [])


def test_the_label_filter_leaves_out_the_other_runs(engine: Engine) -> None:
    kept = add_steady_run(engine, date(2026, 10, 1))
    add_steady_run(engine, date(2026, 10, 2))
    label(engine, kept, ["easy"])

    result = compute(engine, labels=["easy"])

    assert (result.runs_count, result.period_runs_count) == (1, 1)
    assert [s.activity_id for s in result.bands[0].segments] == [kept]


def test_a_band_without_stretch_between_two_others_is_listed_empty(engine: Engine) -> None:
    # Watch HR max 200: 140 bpm = 70 %, 170 bpm = 85 %.
    add_steady_run(engine, date(2026, 10, 1), heart_rate=140)
    add_steady_run(engine, date(2026, 10, 2), heart_rate=170)

    bands = compute(engine).bands

    assert [(b.band_start_pct, b.runs_count) for b in bands] == [(70, 1), (75, 0), (80, 0), (85, 1)]
    empty = bands[1]
    assert (empty.status, empty.duration_s, empty.segments) == (BandStatus.NOT_ENOUGH_RUNS, 0, [])
    assert (empty.band_start_bpm, empty.band_end_bpm) == (150, 160)
    assert empty.mean_pace_s_per_km is None


def test_runs_without_stretch_count_in_the_runs_of_the_period(engine: Engine) -> None:
    add_steady_run(engine, date(2026, 10, 1))
    add_run(engine, date(2026, 10, 2))  # no point: no stretch

    result = compute(engine)

    assert (result.runs_count, result.period_runs_count) == (1, 2)
