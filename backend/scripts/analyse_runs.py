"""Print the EF analysis (ef-1) of the 5 latest runs, or of one run by its id.

Exploration script, not part of the app: reads the database built by `coach process`.
Usage (from backend/): uv run python scripts/analyse_runs.py [activity_id]
"""

import sys
from datetime import date
from pprint import pprint

from sqlalchemy.orm import Session

from coach.analytics.ef import analyse_run, choose_hr_max, segments_from_laps
from coach.analytics.parameters import DEFAULT_PARAMETERS
from coach.config import Settings
from coach.db import repositories
from coach.db.engine import make_engine
from coach.db.tables import LapRow
from coach.domain.models import Lap


def to_lap(row: LapRow) -> Lap:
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
        ascent_m=row.ascent_m,
        descent_m=row.descent_m,
    )


engine = make_engine(Settings().db_path)
with Session(engine) as session:
    if len(sys.argv) > 1:
        ids = [int(sys.argv[1])]
    else:
        latest = repositories.list_activities_between(session, date.min, date.max)[:5]
        ids = [activity.id for activity in latest]
    entered_hr_max = repositories.get_entered_hr_max(session)

    for activity_id in ids:
        activity = repositories.get_activity(session, activity_id)
        if activity is None:
            print(f"#{activity_id}: unknown id")
            continue
        segments = segments_from_laps([to_lap(row) for row in activity.laps])
        hr_max = choose_hr_max(entered_hr_max, activity.watch_hr_max)
        analysis = analyse_run(segments, hr_max, activity.sub_sport, DEFAULT_PARAMETERS)
        print(f"\n#{activity.id}  {activity.start_time_local:%Y-%m-%d %H:%M}  {len(segments)} laps")
        pprint(analysis)
