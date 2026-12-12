"""Check the speed by heart-rate band on the real runs (spec, step 3b, sub-step 4).

Not part of the app, not a test: it prints the measures written down in science-notes.md
(note of 12/12/2026). Works on a copy of the database, made in a temporary folder: the
real one is only read. Prints counts and aggregates only, never a list of points.

Usage (from backend/): uv run python scripts/speed_by_hr_band_check.py ../data/coach.db
"""

import sqlite3
import statistics
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from coach.analytics.science.common.pace import pace_s_per_km
from coach.analytics.science.common.parameters import (
    DEFAULT_SPEED_BY_HR_BAND_PARAMETERS,
    SpeedByHrBandParameters,
)
from coach.analytics.science.speed_by_hr_band.bands import (
    BandProfile,
    BandStatus,
    HrBand,
    mean_speed_mps,
)
from coach.analytics.science.speed_by_hr_band.period import (
    PeriodRun,
    SpeedByHrBand,
    speed_by_hr_band,
)
from coach.analytics.science.speed_by_hr_band.stretches import Slice, run_stretches
from coach.analytics.services.speed_by_hr_band import get_speed_by_hr_band
from coach.db import repositories
from coach.db.engine import make_engine
from coach.domain.models import LabelFamily, Record

PARAMS = DEFAULT_SPEED_BY_HR_BAND_PARAMETERS
PERIOD_FROM, PERIOD_TO = date(2000, 1, 1), date.today()  # every run of the database


# --- Loading -------------------------------------------------------------------------


def copy_database(source: Path) -> Path:
    """A consistent copy of the database (WAL included), through SQLite's backup API."""
    target = Path(tempfile.mkdtemp()) / "coach.db"
    with sqlite3.connect(f"file:{source}?mode=ro", uri=True) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
    return target


def load_runs(session: Session) -> list[PeriodRun]:
    """Every run with its points, oldest first, as the service builds them."""
    rows = repositories.list_activities_between(session, PERIOD_FROM, PERIOD_TO)
    rows.reverse()
    points = repositories.records_by_activity(session, [row.id for row in rows])
    return [
        PeriodRun(
            run_id=row.id,
            records=tuple(
                Record(
                    index=p.record_index,
                    lap_index=p.lap_index,
                    time_utc=p.time_utc,
                    timer_segment=p.timer_segment,
                    heart_rate=p.heart_rate,
                    speed_mps=p.speed_mps,
                    distance_m=p.distance_m,
                )
                for p in points[row.id]
            ),
        )
        for row in rows
    ]


def non_aerobic_run_ids(session: Session, run_ids: Sequence[int]) -> set[int]:
    """Runs with at least one label of the non-aerobic family (tempo, intervals...)."""
    return {
        run_id
        for run_id, labels in repositories.labels_by_activity(session, run_ids).items()
        if any(label.family == LabelFamily.NON_AEROBIC for label in labels)
    }


# --- Formatting ----------------------------------------------------------------------


def band_name(band: HrBand) -> str:
    if band.start_pct is None:
        return f"<{band.end_pct}"
    if band.end_pct is None:
        return f">{band.start_pct}"
    return f"{band.start_pct}-{band.end_pct}"


def pace(speed_mps: float | None) -> str:
    if speed_mps is None:
        return "-"
    seconds = round(pace_s_per_km(speed_mps, 1.0))
    return f"{seconds // 60}:{seconds % 60:02d}"


def minutes(duration_s: float) -> str:
    return f"{duration_s / 60:.0f}"


def all_stretches(runs: Sequence[PeriodRun], params: SpeedByHrBandParameters) -> list[list[Slice]]:
    return [stretch for run in runs for stretch in run_stretches(run.records, params)]


# --- Measures ------------------------------------------------------------------------


def print_totals(runs: Sequence[PeriodRun], params: SpeedByHrBandParameters) -> None:
    """Stretches and minutes, after and before the removal of their first slice."""
    kept = all_stretches(runs, params)
    whole = all_stretches(runs, replace(params, slices_removed_at_stretch_start=0))
    with_stretch = sum(1 for run in runs if run_stretches(run.records, params))
    print(f"Runs: {len(runs)}, with at least one stretch: {with_stretch}")
    kept_s = sum(s.duration_s for stretch in kept for s in stretch)
    whole_s = sum(s.duration_s for stretch in whole for s in stretch)
    print(
        f"Stretches: {len(kept)}; minutes kept: {minutes(kept_s)},"
        f" with the first slice: {minutes(whole_s)}"
    )


def print_profile(result: SpeedByHrBand) -> None:
    """Per band: runs, segments, minutes, status, mean pace and quartiles (and the mean
    of the bands under the minimum, for information only)."""
    print(f"HR max: {result.hr_max_bpm} ({result.hr_max_source}), runs: {result.runs_count}")
    print("band     runs  segs  min  status            mean   (q slow - q fast)  mean if shown")
    for band in result.bands:
        print(
            f"{band_name(band.band):<8} {band.runs_count:>4}  {len(band.segments):>4}"
            f"  {minutes(band.duration_s):>3}  {band.status:<16}  {pace(band.mean_speed_mps):>5}"
            f"  ({pace(band.slow_quartile_speed_mps)} - {pace(band.fast_quartile_speed_mps)})"
            f"      {pace(mean_speed_mps(band.segments))}"
        )


def print_increasing(result: SpeedByHrBand) -> None:
    shown = [b for b in result.bands if b.status == BandStatus.OK]
    speeds = [b.mean_speed_mps for b in shown]
    increasing = all(a < b for a, b in zip(speeds, speeds[1:], strict=False))  # type: ignore[operator]
    print(f"Shown bands: {[band_name(b.band) for b in shown]}; mean speed increasing: {increasing}")


def print_biggest_run_removed(result: SpeedByHrBand) -> None:
    """For each shown band, the mean without the run that has the most minutes in it."""
    for band in result.bands:
        if band.status != BandStatus.OK:
            continue
        by_run: dict[int, float] = {}
        for s in band.segments:
            by_run[s.run_id] = by_run.get(s.run_id, 0.0) + s.duration_s
        biggest = max(by_run, key=lambda run_id: by_run[run_id])
        rest = [s for s in band.segments if s.run_id != biggest]
        mean, without = band.mean_speed_mps, mean_speed_mps(rest)
        assert mean is not None
        share = 100 * by_run[biggest] / band.duration_s
        print(
            f"{band_name(band.band):<8} biggest run: {share:.0f} %"
            f" of the minutes; mean {pace(mean)} -> {pace(without)}"
            f" ({100 * (without - mean) / mean:+.1f} % of speed)"
        )


def print_sensitivity(
    runs: Sequence[PeriodRun], entered: int | None, watch: int | None, bands: Sequence[HrBand]
) -> None:
    """One threshold changed at a time: stretches, minutes, and per band runs / mean pace."""
    variants = [
        ("default", PARAMS),
        ("slice 30 s", replace(PARAMS, slice_s=30.0)),
        ("stable 4 %", replace(PARAMS, max_speed_deviation=0.04)),
        ("stable 6 %", replace(PARAMS, max_speed_deviation=0.06)),
        ("min 3 min", replace(PARAMS, min_stretch_s=3 * 60)),
        ("min 5 min", replace(PARAMS, min_stretch_s=5 * 60)),
    ]
    print("variant      stretches  min  " + "  ".join(f"{band_name(b):>12}" for b in bands))
    for name, params in variants:
        stretches = all_stretches(runs, params)
        result = speed_by_hr_band(runs, entered, watch, params)
        found: dict[HrBand, BandProfile] = {b.band: b for b in result.bands}
        cells = []
        for band in bands:
            profile = found.get(band)
            cell = (
                "-" if profile is None else f"{profile.runs_count} {pace(profile.mean_speed_mps)}"
            )
            cells.append(f"{cell:>12}")
        total = minutes(sum(s.duration_s for st in stretches for s in st))
        print(f"{name:<12} {len(stretches):>9}  {total:>3}  " + "  ".join(cells))


def print_recorded_speed_gap(runs: Sequence[PeriodRun]) -> None:
    """Recorded speed (time-weighted: each point covers the seconds since the previous
    one) against distance / duration, on the kept stretches only."""
    gaps: list[tuple[float, float]] = []  # (gap in %, duration in s), one per stretch
    for run in runs:
        for stretch in run_stretches(run.records, PARAMS):
            start = stretch[0].start_utc
            end = stretch[-1].start_utc + timedelta(seconds=stretch[-1].duration_s)
            inside = [r for r in run.records if start <= r.time_utc <= end]
            area = duration = 0.0
            for a, b in zip(inside, inside[1:], strict=False):
                if b.speed_mps is None:
                    continue
                dt = (b.time_utc - a.time_utc).total_seconds()
                area, duration = area + b.speed_mps * dt, duration + dt
            if duration == 0:
                continue
            distance = sum(s.distance_m for s in stretch)
            measured = distance / sum(s.duration_s for s in stretch)
            gaps.append((100 * (area / duration - measured) / measured, duration))
    values = sorted(g for g, _ in gaps)
    weighted = sum(g * d for g, d in gaps) / sum(d for _, d in gaps)
    print(
        f"Stretches: {len(gaps)}; recorded vs distance / duration: weighted mean {weighted:+.1f} %,"
        f" median {statistics.median(values):+.1f} %, min {values[0]:+.1f} %,"
        f" max {values[-1]:+.1f} %"
    )


def print_without_pace_changes(
    runs: Sequence[PeriodRun], excluded: set[int], entered: int | None, watch: int | None
) -> None:
    """The profile with and without the runs of the non-aerobic family."""
    kept = [run for run in runs if run.run_id not in excluded]
    print(f"Runs left out (non-aerobic label): {len(excluded)}")
    full = speed_by_hr_band(runs, entered, watch, PARAMS)
    without = {b.band: b for b in speed_by_hr_band(kept, entered, watch, PARAMS).bands}
    print("band     all: runs  min  mean    without: runs  min  mean")
    for band in full.bands:
        other = without.get(band.band)
        right = "-"
        if other is not None:
            right = (
                f"{other.runs_count:>4}  {minutes(other.duration_s):>3}"
                f"  {pace(other.mean_speed_mps)}"
            )
        print(
            f"{band_name(band.band):<8} {band.runs_count:>9}  {minutes(band.duration_s):>3}"
            f"  {pace(band.mean_speed_mps):>5}    {right}"
        )


def main() -> None:
    engine = make_engine(copy_database(Path(sys.argv[1]).resolve()))
    with Session(engine) as session:
        runs = load_runs(session)
        entered = repositories.get_entered_hr_max(session)
        latest = repositories.latest_watch_hr_max(session)
        watch = None if latest is None else latest[0]
        excluded = non_aerobic_run_ids(session, [run.run_id for run in runs])
        api_result = get_speed_by_hr_band(session, PERIOD_FROM, PERIOD_TO, PARAMS)
    result = speed_by_hr_band(runs, entered, watch, PARAMS)
    assert result.runs_count == api_result.runs_count  # the service gives the same profile

    print("\n== 1. Totals and profile per band ==")
    print_totals(runs, PARAMS)
    print_profile(result)
    print("\n== 2. Mean speed by band ==")
    print_increasing(result)
    print("\n== 3. Biggest run of each shown band removed ==")
    print_biggest_run_removed(result)
    print("\n== 4. Sensitivity to the thresholds (runs and mean pace per band) ==")
    print_sensitivity(runs, entered, watch, [b.band for b in result.bands])
    print("\n== 5. Recorded speed against distance / duration, kept stretches ==")
    print_recorded_speed_gap(runs)
    print("\n== 6. With and without the runs with pace changes ==")
    print_without_pace_changes(runs, excluded, entered, watch)


if __name__ == "__main__":
    main()
