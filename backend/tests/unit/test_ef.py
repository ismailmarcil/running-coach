"""Unit tests for the EF and decoupling analysis of one run (ef-1, science.md §2 to §11).

Hand-built segments: each test describes a run lap by lap, so the expected result can be
checked by hand.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from coach.analytics.ef import (
    DecouplingVerdict,
    Flag,
    Reason,
    Reliability,
    RunLabel,
    Segment,
    analyse_run,
    choose_hr_max,
    decoupling_verdict,
    efficiency_factor,
    find_portion,
    reliability,
    segments_from_laps,
    speed_cv,
    split_halves,
)
from coach.analytics.parameters import DEFAULT_PARAMETERS
from coach.domain.models import LabelFamily, Lap

PARAMS = DEFAULT_PARAMETERS
T0 = datetime(2026, 11, 1, 7, 0, tzinfo=UTC)
HR_MAX = 200  # aerobic ceiling: 150 bpm
EASY = 1000 / 360  # 6:00 /km, in m/s
WARM_UP = 1000 / 540  # 9:00 /km
FAST = 1000 / 240  # 4:00 /km

# Labels as the catalogue gives them (science.md §4).
EASY_LABEL = RunLabel("easy", LabelFamily.AEROBIC)
LONG_LABEL = RunLabel("long", LabelFamily.AEROBIC)
RACE_LABEL = RunLabel("race", LabelFamily.NON_AEROBIC)
TRAIL_LABEL = RunLabel("trail", LabelFamily.CONTEXT)
TREADMILL_LABEL = RunLabel("treadmill", LabelFamily.CONTEXT)


def make_run(laps: list[tuple[float, float | None, float | None]]) -> list[Segment]:
    """Consecutive flat segments from (minutes, speed in m/s, average HR) tuples."""
    segments = []
    start = T0
    for index, (minutes, speed, hr) in enumerate(laps, start=1):
        duration = minutes * 60
        end = start + timedelta(seconds=duration)
        segments.append(
            Segment(
                lap_index=index,
                start_utc=start,
                end_utc=end,
                duration_s=duration,
                distance_m=(speed or EASY) * duration,
                avg_speed_mps=speed,
                avg_hr=hr,
                ascent_m=0.0,
                descent_m=0.0,
            )
        )
        start = end
    return segments


def steady_run(lap_count: int, minutes: float = 6.0, hr: float = 145.0) -> list[Segment]:
    return make_run([(minutes, EASY, hr)] * lap_count)


# --- Segments --------------------------------------------------------------------------


def make_lap(index: int, distance_m: float) -> Lap:
    start = T0 + timedelta(minutes=6 * index)
    return Lap(
        index=index,
        start_time_utc=start,
        end_time_utc=start + timedelta(minutes=6),
        distance_m=distance_m,
        timer_time_s=360.0,
        elapsed_time_s=360.0,
        avg_speed_mps=distance_m / 360,
        avg_hr=145,
        max_hr=150,
        trigger="distance",
        ascent_m=3.0,
        descent_m=None,
    )


def test_a_lap_of_0_m_is_dropped_and_values_are_kept() -> None:
    segments = segments_from_laps([make_lap(1, 1000.0), make_lap(2, 0.0), make_lap(3, 1000.0)])

    assert [s.lap_index for s in segments] == [1, 3]
    assert segments[0].duration_s == 360.0
    assert segments[0].ascent_m == 3.0
    assert segments[0].descent_m is None  # never replaced by 0


# --- HR max ----------------------------------------------------------------------------


def test_the_entered_hr_max_wins_over_the_watch() -> None:
    assert choose_hr_max(entered_bpm=185, watch_bpm=195) == 185
    assert choose_hr_max(entered_bpm=None, watch_bpm=195) == 195
    assert choose_hr_max(entered_bpm=None, watch_bpm=None) is None


def test_without_any_hr_max_the_result_is_flagged() -> None:
    result = analyse_run(steady_run(5), None, None, PARAMS)

    assert result.analysable
    assert Flag.HR_MAX_UNKNOWN in result.flags


# --- Portion ---------------------------------------------------------------------------


def test_a_slower_warm_up_is_left_out_of_the_portion() -> None:
    segments = make_run([(5, WARM_UP, 120), (5, WARM_UP, 125)] + [(6, EASY, 145)] * 5)

    result = analyse_run(segments, HR_MAX, None, PARAMS)

    assert result.portion is not None
    assert (result.portion.first_lap, result.portion.last_lap) == (3, 7)
    assert result.portion.duration_s == 30 * 60


def test_intervals_have_no_portion_long_enough() -> None:
    # A single lap is always steady (one speed): the longest steady sequence is one
    # 4-minute repetition, hence too_short.
    segments = make_run([(4, FAST, 145), (2, WARM_UP, 130)] * 6)

    result = analyse_run(segments, HR_MAX, None, PARAMS)

    assert not result.analysable
    assert result.reasons == (Reason.TOO_SHORT,)
    assert result.ef is None


def test_no_usable_lap_gives_no_steady_portion() -> None:
    result = analyse_run(steady_run(5, hr=165), HR_MAX, None, PARAMS)

    assert result.reasons == (Reason.NO_STEADY_PORTION,)
    assert result.portion is None


def test_a_portion_under_20_minutes_is_too_short_but_still_described() -> None:
    result = analyse_run(steady_run(3), HR_MAX, None, PARAMS)  # 18 min

    assert not result.analysable
    assert result.reasons == (Reason.TOO_SHORT,)
    assert result.portion is not None
    assert result.portion.duration_s == 18 * 60
    assert result.reliability is None


def test_a_lap_above_the_aerobic_ceiling_interrupts_the_portion() -> None:
    segments = make_run([(6, EASY, 145)] * 2 + [(6, EASY, 160)] + [(6, EASY, 145)] * 5)

    portion = find_portion(segments, 150.0, PARAMS)

    assert [s.lap_index for s in portion] == [4, 5, 6, 7, 8]


def test_a_lap_without_speed_interrupts_the_portion() -> None:
    segments = make_run([(6, EASY, 145)] * 2 + [(6, None, 145)] + [(6, EASY, 145)] * 4)

    portion = find_portion(segments, 150.0, PARAMS)

    assert [s.lap_index for s in portion] == [4, 5, 6, 7]


@pytest.mark.parametrize(
    ("ratio", "steady_laps"),
    [
        (1.4, 1),  # 0.07 with the ef-1 threshold of 0.05: only one lap stays steady
        (0.8, 6),  # 0.04: the whole run is steady
    ],
)
def test_steadiness_follows_the_speed_cv_threshold(ratio: float, steady_laps: int) -> None:
    # Laps alternate at ±cv around 6:00 /km, with equal durations: their CV is exactly cv.
    # cv is derived from the parameter, so the test follows a new calibration.
    cv = ratio * PARAMS.max_speed_cv
    segments = make_run([(6, EASY * (1 + cv), 145), (6, EASY * (1 - cv), 145)] * 3)

    portion = find_portion(segments, 150.0, PARAMS)

    assert speed_cv(segments) == pytest.approx(cv)
    assert len(portion) == steady_laps


def test_on_a_tie_the_earliest_portion_is_kept() -> None:
    segments = make_run([(6, EASY, 145)] * 4 + [(6, EASY, 165)] + [(6, EASY, 145)] * 4)

    portion = find_portion(segments, 150.0, PARAMS)

    assert [s.lap_index for s in portion] == [1, 2, 3, 4]


# --- EF and decoupling -----------------------------------------------------------------


def test_ef_of_the_hand_computed_example() -> None:
    # 6:00 /km = 166.7 m/min, at 145 bpm: 166.7 / 145 = 1.15 m per beat (science.md §6.1).
    assert efficiency_factor(steady_run(5)) == pytest.approx(1.15, abs=0.005)


def test_speed_and_hr_are_those_of_the_portion_hr_weighted_by_time() -> None:
    # Warm-up left out (science.md §5); in the portion, 10 min at 140 bpm then 20 min at
    # 146: (140 × 10 + 146 × 20) / 30 = 144 bpm. Per lap it would be 143; over the whole
    # run, warm-up included, 138.
    segments = make_run([(10, WARM_UP, 120), (10, EASY, 140), (20, EASY, 146)])

    result = analyse_run(segments, HR_MAX, None, PARAMS)

    assert result.portion is not None
    assert (result.portion.first_lap, result.portion.last_lap) == (2, 3)
    assert result.avg_speed_mps == pytest.approx(EASY)
    assert result.avg_hr == pytest.approx(144)
    assert result.ef == pytest.approx(result.avg_speed_mps * 60 / result.avg_hr)


def test_a_run_not_analysable_has_no_speed_nor_hr() -> None:
    result = analyse_run(steady_run(3), HR_MAX, None, PARAMS)  # 18 min: too short

    assert result.reasons == (Reason.TOO_SHORT,)
    assert result.avg_speed_mps is None
    assert result.avg_hr is None


def test_with_an_odd_number_of_laps_the_middle_lap_is_shared() -> None:
    first, second = split_halves(steady_run(5, minutes=5))  # middle at 12 min 30, in lap 3

    assert sum(s.duration_s for s in first) == sum(s.duration_s for s in second) == 750
    assert [s.lap_index for s in first] == [1, 2, 3]
    assert [s.lap_index for s in second] == [3, 4, 5]
    assert first[-1].duration_s == second[0].duration_s == 150


def test_decoupling_of_a_heart_rate_drift() -> None:
    # Same speed, 145 then 150 bpm: (1 − 145/150) × 100 = 3.33 %.
    segments = make_run([(6, EASY, 145)] * 2 + [(6, EASY, 150)] * 2)

    result = analyse_run(segments, HR_MAX, None, PARAMS)

    assert result.decoupling_pct == pytest.approx(3.33, abs=0.01)
    assert result.decoupling_verdict == DecouplingVerdict.STABLE


@pytest.mark.parametrize(
    ("pct", "verdict"),
    [
        (-1.0, DecouplingVerdict.NEGATIVE),  # more efficient second half
        (0.0, DecouplingVerdict.STABLE),  # 0 itself is stable
        (3.2, DecouplingVerdict.STABLE),
        (5.0, DecouplingVerdict.DRIFT),  # the threshold itself is a drift
        (6.0, DecouplingVerdict.DRIFT),
        (None, None),  # no decoupling, no verdict
    ],
)
def test_decoupling_verdict(pct: float | None, verdict: DecouplingVerdict | None) -> None:
    assert decoupling_verdict(pct, PARAMS) == verdict


def test_a_single_lap_run_gives_ef_but_no_decoupling() -> None:
    result = analyse_run(steady_run(1, minutes=30), HR_MAX, None, PARAMS)

    assert result.analysable
    assert result.ef == pytest.approx(1.15, abs=0.005)
    assert result.decoupling_pct is None
    assert result.decoupling_verdict is None
    assert result.reasons == (Reason.NOT_ENOUGH_LAPS,)
    assert result.flags == (Flag.FEW_LAPS,)
    assert result.reliability == Reliability.MEDIUM


def test_a_steady_run_is_analysable_with_high_reliability() -> None:
    result = analyse_run(steady_run(5), HR_MAX, None, PARAMS)

    assert result.analysable
    assert result.reasons == ()
    assert result.decoupling_pct == pytest.approx(0.0)
    assert result.flags == ()
    assert result.reliability == Reliability.HIGH
    assert result.algorithm_version == "ef-1"


# --- Grade -----------------------------------------------------------------------------


def test_a_hilly_portion_is_flagged() -> None:
    # 1 km laps with 15 m up and 15 m down: (15 + 15) / 1000 = 3 % > 2 %.
    segments = [replace(s, ascent_m=15.0, descent_m=15.0) for s in steady_run(5)]

    result = analyse_run(segments, HR_MAX, None, PARAMS)

    assert result.flags == (Flag.HILLY,)


def test_a_missing_elevation_gives_grade_unknown() -> None:
    segments = steady_run(5)
    segments[2] = replace(segments[2], ascent_m=None)

    result = analyse_run(segments, HR_MAX, None, PARAMS)

    assert result.analysable
    assert result.flags == (Flag.GRADE_UNKNOWN,)


def test_climbing_in_one_half_only_gives_uneven_terrain() -> None:
    # Halves at 0 % and 2 %: 2 points apart (> 1); the portion, at 1 %, is not hilly.
    segments = steady_run(4)
    segments[2:] = [replace(s, ascent_m=10.0, descent_m=10.0) for s in segments[2:]]

    result = analyse_run(segments, HR_MAX, None, PARAMS)

    assert result.flags == (Flag.UNEVEN_TERRAIN,)


# --- Labels, treadmill and reliability ---------------------------------------------------


def test_a_non_aerobic_label_wins_over_an_aerobic_one() -> None:
    labels = frozenset({LONG_LABEL, RACE_LABEL})

    result = analyse_run(steady_run(5), HR_MAX, None, PARAMS, labels=labels)

    assert result.reasons == (Reason.EXCLUDED_BY_LABEL,)


def test_an_aerobic_label_skips_the_ceiling_check() -> None:
    labels = frozenset({EASY_LABEL})

    result = analyse_run(steady_run(5, hr=165), HR_MAX, None, PARAMS, labels=labels)

    assert result.analysable


def test_a_label_counts_by_its_family_not_by_its_code() -> None:
    # A label added to the catalogue later: its family decides, whatever its code.
    labels = frozenset({RunLabel("new_hard_session", LabelFamily.NON_AEROBIC)})

    result = analyse_run(steady_run(5), HR_MAX, None, PARAMS, labels=labels)

    assert result.reasons == (Reason.EXCLUDED_BY_LABEL,)


def test_a_context_label_changes_nothing() -> None:
    labels = frozenset({TRAIL_LABEL})

    result = analyse_run(steady_run(5, hr=165), HR_MAX, None, PARAMS, labels=labels)

    assert not result.analysable  # the ceiling is still checked
    assert result.reasons == (Reason.NO_STEADY_PORTION,)


def test_with_an_aerobic_label_an_unknown_hr_max_is_not_flagged() -> None:
    labels = frozenset({EASY_LABEL})

    result = analyse_run(steady_run(5), None, None, PARAMS, labels=labels)

    assert result.flags == ()


def test_a_treadmill_run_is_flagged() -> None:
    result = analyse_run(steady_run(5), HR_MAX, "treadmill", PARAMS)

    assert result.flags == (Flag.TREADMILL,)


def test_the_treadmill_label_adds_the_treadmill_flag() -> None:
    labels = frozenset({TREADMILL_LABEL})

    result = analyse_run(steady_run(5), HR_MAX, None, PARAMS, labels=labels)

    assert result.flags == (Flag.TREADMILL,)


def test_reliability_depends_on_the_number_of_flags() -> None:
    assert reliability([]) == Reliability.HIGH
    assert reliability([Flag.HILLY]) == Reliability.MEDIUM
    assert reliability([Flag.HILLY, Flag.TREADMILL]) == Reliability.LOW
