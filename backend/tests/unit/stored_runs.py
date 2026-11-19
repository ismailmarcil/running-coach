"""Hand-built runs stored in a test database, shared by test_analysis.py and test_progress.py.

Flat laps of 10 min at 6:00 /km, so each EF is easy to check by hand (EF = speed in
m/min / HR). The first 10 min are the warm-up removed by ef-1 (science.md §4): with laps
of 10 min, the first lap is removed whole and the portion starts at lap 2.

Not a test file (no `test_` prefix): imported like any module, because tests/unit is
put on sys.path by `pythonpath` in pyproject.toml.
"""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.analytics.services.labels import set_activity_labels
from coach.db.engine import make_engine, upgrade_schema
from coach.db.tables import ActivityRow, LapRow

EASY = 1000 / 360  # 6:00 /km, in m/s
WARM_UP = 1000 / 540  # 9:00 /km: removed with the first 10 min anyway
WARM_UP_HR = 120
LAP_S = 10 * 60
LOCAL_OFFSET = timedelta(hours=1)
WATCH_HR_MAX = 200  # aerobic ceiling: 75 % = 150 bpm
FROM = date(2026, 10, 1)
TO = date(2026, 10, 31)


def new_engine() -> Engine:
    """In-memory database built by the migrations: the label catalogue (F10) is there."""
    engine = make_engine(Path(":memory:"))
    upgrade_schema(engine)
    return engine


def ef_at(hr: float) -> float:
    """Expected EF of a portion at 6:00 /km: metres per minute / beats per minute."""
    return EASY * 60 / hr


def _lap(index: int, start: datetime, speed: float, hr: int, lap_s: float) -> LapRow:
    return LapRow(
        lap_index=index,
        start_time_utc=start + (index - 1) * timedelta(seconds=lap_s),
        end_time_utc=start + index * timedelta(seconds=lap_s),
        distance_m=speed * lap_s,
        timer_time_s=lap_s,
        elapsed_time_s=lap_s,
        avg_speed_mps=speed,
        avg_hr=hr,
        max_hr=hr + 5,
        trigger="time",
    )


def add_run(
    engine: Engine,
    day: date,
    hr: int = 145,
    lap_count: int = 5,  # the first 10 min removed: 4 laps in the portion, no few_laps
    watch_hr_max: int | None = WATCH_HR_MAX,
    warm_up: bool = False,
    name: str | None = None,
    lap_s: float = LAP_S,
    elevation_gain_m: float | None = 0.0,
    elevation_loss_m: float | None = 0.0,
    hour: int = 7,
) -> int:
    """One run at `hour` UTC (7:00 UTC, 8:00 local, by default): `lap_count` laps of
    `lap_s` at 6:00 /km and `hr`, after a warm-up lap at 9:00 /km and 120 bpm if
    `warm_up`. Returns its id. Its identifiers come from its start: several runs a day
    need different hours.

    The run totals cover every lap, warm-up included: they differ from the portion's.
    Elevation corrected by Garmin: 0 by default (known and flat, no grade flag); None for
    a run without a corrected elevation.
    """
    start = datetime(day.year, day.month, day.day, hour, 0, tzinfo=UTC)
    warm_up_lap = [(WARM_UP, WARM_UP_HR)] if warm_up else []
    speeds_and_hrs = warm_up_lap + [(EASY, hr)] * lap_count
    laps = [
        _lap(index, start, speed, lap_hr, lap_s)
        for index, (speed, lap_hr) in enumerate(speeds_and_hrs, start=1)
    ]
    distance_m = sum(lap.distance_m for lap in laps)
    duration_s = lap_s * len(laps)
    run = ActivityRow(
        source="garmin",
        external_id=start.isoformat(),
        sha256=start.isoformat(),
        device_serial=None,
        time_created=start,
        sport="running",
        sub_sport=None,
        name=name,
        start_time_utc=start,
        start_time_local=start.replace(tzinfo=None) + LOCAL_OFFSET,
        local_date=day,
        iso_year=day.isocalendar().year,
        iso_week=day.isocalendar().week,
        year=day.year,
        month=day.month,
        distance_m=distance_m,
        timer_time_s=duration_s,
        elapsed_time_s=duration_s,
        avg_speed_mps=distance_m / duration_s,
        avg_hr=round(sum(lap_hr for _, lap_hr in speeds_and_hrs) / len(laps)),  # equal laps
        max_hr=hr + 5,
        watch_hr_max=watch_hr_max,
        elevation_gain_m=elevation_gain_m,
        elevation_loss_m=elevation_loss_m,
        laps=laps,
    )
    with Session(engine) as session, session.begin():
        session.add(run)
        session.flush()  # assigns the id
        return run.id


def label(engine: Engine, run_id: int, codes: list[str]) -> None:
    with Session(engine) as session, session.begin():
        set_activity_labels(session, run_id, codes)
