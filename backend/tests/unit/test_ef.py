"""Unit tests for the EF and decoupling analysis of one run (ef-1, science.md §1 to §8).

Hand-built segments: each test describes a run lap by lap, so the expected result can be
checked by hand. Most runs start with a 10 min warm-up lap, which step 0 removes whole.
"""

from datetime import UTC, datetime, timedelta

import pytest

from coach.analytics.science.common.hr_max import choose_hr_max
from coach.analytics.science.common.parameters import DEFAULT_PARAMETERS
from coach.analytics.science.ef.ef import (
    DecouplingVerdict,
    Flag,
    Reason,
    Reliability,
    RunLabel,
    Segment,
    analyse_run,
    decoupling_verdict,
    efficiency_factor,
    eligible_run,
    find_portion,
    hr_above_ceiling_bpm,
    mean_abs_grade_pct,
    reliability,
    segments_from_laps,
    speed_cv,
    split_halves,
)
from coach.domain.models import LabelFamily, Lap

PARAMS = DEFAULT_PARAMETERS
T0 = datetime(2026, 11, 1, 7, 0, tzinfo=UTC)
HR_MAX = 200  # aerobic ceiling: 150 bpm
EASY = 1000 / 360  # 6:00 /km, in m/s
WARM_UP = 1000 / 540  # 9:00 /km
FAST = 1000 / 240  # 4:00 /km
FLAT = 0.0  # mean absolute grade of the whole run (%): known, no grade flag
# 10 min: exactly the warm-up removed by step 0 (science.md §4), so no lap is cut.
WARM_UP_LAP: tuple[float, float, float] = (10, WARM_UP, 120)

# Labels as the catalogue gives them (science.md §3).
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
            )
        )
        start = end
    return segments


def steady_run(lap_count: int, minutes: float = 6.0, hr: float = 145.0) -> list[Segment]:
    """The 10 min warm-up lap, then `lap_count` laps at 6:00 /km: laps 2 to lap_count + 1."""
    return make_run([WARM_UP_LAP] + [(minutes, EASY, hr)] * lap_count)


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
    )


def test_a_lap_of_0_m_is_dropped_and_values_are_kept() -> None:
    segments = segments_from_laps([make_lap(1, 1000.0), make_lap(2, 0.0), make_lap(3, 1000.0)])

    assert [s.lap_index for s in segments] == [1, 3]
    assert segments[0].duration_s == 360.0
    assert segments[0].avg_hr == 145


# --- HR max ----------------------------------------------------------------------------


def test_the_entered_hr_max_wins_over_the_watch() -> None:
    assert choose_hr_max(entered_bpm=185, watch_bpm=195) == 185
    assert choose_hr_max(entered_bpm=None, watch_bpm=195) == 195
    assert choose_hr_max(entered_bpm=None, watch_bpm=None) is None


def test_without_any_hr_max_the_result_is_flagged() -> None:
    result = analyse_run(steady_run(5), None, None, FLAT, PARAMS)

    assert result.analysable
    assert Flag.HR_MAX_UNKNOWN in result.flags


# --- Warm-up (science.md §4, step 0) ---------------------------------------------------


def test_the_first_10_minutes_are_removed_and_the_lap_is_cut_in_proportion() -> None:
    # Spec: 35 min steady from the start, laps of 7 min. Lap 1 (0 to 7 min) is removed,
    # lap 2 (7 to 14 min) keeps its last 4 min: the portion starts at 10 min, not at 0.
    result = analyse_run(make_run([(7, EASY, 145)] * 5), HR_MAX, None, FLAT, PARAMS)

    assert result.analysable
    assert result.portion is not None
    assert (result.portion.first_lap, result.portion.last_lap) == (2, 5)
    assert result.portion.start_utc == T0 + timedelta(minutes=10)
    assert result.portion.end_utc == T0 + timedelta(minutes=35)
    assert result.portion.duration_s == pytest.approx(25 * 60)
    assert result.portion.distance_m == pytest.approx(EASY * 25 * 60)
    assert result.portion.first_lap_fraction == pytest.approx(4 / 7)


def test_a_25_minute_run_is_too_short_once_the_warm_up_is_removed() -> None:
    # Spec: 15 min left after the warm-up, under the 20 min minimum.
    result = analyse_run(make_run([(5, EASY, 145)] * 5), HR_MAX, None, FLAT, PARAMS)

    assert result.reasons == (Reason.TOO_SHORT,)
    assert result.portion is not None
    assert result.portion.duration_s == pytest.approx(15 * 60)


def test_a_run_shorter_than_the_warm_up_has_no_portion() -> None:
    result = analyse_run(make_run([(8, EASY, 145)]), HR_MAX, None, FLAT, PARAMS)

    assert result.reasons == (Reason.NO_STEADY_PORTION,)
    assert result.portion is None


def test_a_lap_ending_at_10_minutes_is_removed_whole() -> None:
    result = analyse_run(steady_run(5), HR_MAX, None, FLAT, PARAMS)

    assert result.portion is not None
    assert (result.portion.first_lap, result.portion.last_lap) == (2, 6)
    assert result.portion.start_utc == T0 + timedelta(minutes=10)
    assert result.portion.first_lap_fraction == 1.0


# --- Portion ---------------------------------------------------------------------------


def test_a_slower_start_after_the_warm_up_is_left_out_of_the_portion() -> None:
    segments = make_run([WARM_UP_LAP, (5, WARM_UP, 125)] + [(6, EASY, 145)] * 5)

    result = analyse_run(segments, HR_MAX, None, FLAT, PARAMS)

    assert result.portion is not None
    assert (result.portion.first_lap, result.portion.last_lap) == (3, 7)
    assert result.portion.duration_s == 30 * 60


def test_intervals_have_no_portion_long_enough() -> None:
    # A single lap is always steady (one speed): the longest steady sequence is one
    # 4-minute repetition (or less, for the one cut by the warm-up), hence too_short.
    segments = make_run([(4, FAST, 145), (2, WARM_UP, 130)] * 6)

    result = analyse_run(segments, HR_MAX, None, FLAT, PARAMS)

    assert not result.analysable
    assert result.reasons == (Reason.TOO_SHORT,)
    assert result.ef is None


def test_no_usable_lap_gives_no_steady_portion() -> None:
    result = analyse_run(steady_run(5, hr=165), HR_MAX, None, FLAT, PARAMS)

    assert result.reasons == (Reason.NO_STEADY_PORTION,)
    assert result.portion is None


def test_a_portion_under_20_minutes_is_too_short_but_still_described() -> None:
    result = analyse_run(steady_run(3), HR_MAX, None, FLAT, PARAMS)  # 18 min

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
    # 6:00 /km = 166.7 m/min, at 145 bpm: 166.7 / 145 = 1.15 m per beat (science.md §5).
    assert efficiency_factor(make_run([(6, EASY, 145)] * 5)) == pytest.approx(1.15, abs=0.005)


def test_speed_and_hr_are_those_of_the_portion_hr_weighted_by_time() -> None:
    # Warm-up removed (science.md §4); in the portion, 10 min at 140 bpm then 20 min at
    # 146: (140 × 10 + 146 × 20) / 30 = 144 bpm. Per lap it would be 143; over the whole
    # run, warm-up included, 138.
    segments = make_run([WARM_UP_LAP, (10, EASY, 140), (20, EASY, 146)])

    result = analyse_run(segments, HR_MAX, None, FLAT, PARAMS)

    assert result.portion is not None
    assert (result.portion.first_lap, result.portion.last_lap) == (2, 3)
    assert result.avg_speed_mps == pytest.approx(EASY)
    assert result.avg_hr == pytest.approx(144)
    assert result.ef == pytest.approx(result.avg_speed_mps * 60 / result.avg_hr)


def test_a_run_not_analysable_has_no_speed_nor_hr() -> None:
    result = analyse_run(steady_run(3), HR_MAX, None, FLAT, PARAMS)  # 18 min: too short

    assert result.reasons == (Reason.TOO_SHORT,)
    assert result.avg_speed_mps is None
    assert result.avg_hr is None


def test_with_an_odd_number_of_laps_the_middle_lap_is_shared() -> None:
    first, second = split_halves(make_run([(5, EASY, 145)] * 5))  # middle at 12:30, in lap 3

    assert sum(s.duration_s for s in first) == sum(s.duration_s for s in second) == 750
    assert [s.lap_index for s in first] == [1, 2, 3]
    assert [s.lap_index for s in second] == [3, 4, 5]
    assert first[-1].duration_s == second[0].duration_s == 150


def test_decoupling_of_a_heart_rate_drift() -> None:
    # Same speed, 145 then 150 bpm: (1 − 145/150) × 100 = 3.33 %.
    segments = make_run([WARM_UP_LAP] + [(6, EASY, 145)] * 2 + [(6, EASY, 150)] * 2)

    result = analyse_run(segments, HR_MAX, None, FLAT, PARAMS)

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
    result = analyse_run(steady_run(1, minutes=30), HR_MAX, None, FLAT, PARAMS)

    assert result.analysable
    assert result.ef == pytest.approx(1.15, abs=0.005)
    assert result.decoupling_pct is None
    assert result.decoupling_verdict is None
    assert result.reasons == (Reason.NOT_ENOUGH_LAPS,)
    assert result.flags == (Flag.FEW_LAPS,)
    assert result.reliability == Reliability.MEDIUM


def test_a_steady_run_is_analysable_with_high_reliability() -> None:
    result = analyse_run(steady_run(5), HR_MAX, None, FLAT, PARAMS)

    assert result.analysable
    assert result.reasons == ()
    assert result.decoupling_pct == pytest.approx(0.0)
    assert result.flags == ()
    assert result.reliability == Reliability.HIGH
    assert result.algorithm_version == "ef-1"


def test_an_eligible_run_gives_its_values_and_the_pace_of_its_portion() -> None:
    result = analyse_run(steady_run(5), HR_MAX, None, FLAT, PARAMS)
    run = eligible_run(result)

    assert result.portion is not None
    assert run.ef == result.ef
    assert run.avg_hr == result.avg_hr
    assert run.portion == result.portion
    assert run.reliability == result.reliability
    assert run.avg_pace_s_per_km == pytest.approx(
        result.portion.duration_s / result.portion.distance_m * 1000
    )


def test_a_run_not_analysable_is_not_eligible() -> None:
    result = analyse_run(steady_run(3), HR_MAX, None, FLAT, PARAMS)  # 18 min: too short

    with pytest.raises(ValueError, match="not analysable"):
        eligible_run(result)


# --- Grade (science.md §7) -------------------------------------------------------------


def test_the_grade_is_measured_on_the_whole_run() -> None:
    # Spec: 26 m up and 26 m down corrected on 6 km: 0.87 %, not hilly.
    assert mean_abs_grade_pct(26.0, 26.0, 6000.0) == pytest.approx(52 / 6000 * 100)


@pytest.mark.parametrize(
    ("gain", "loss", "distance"),
    [(None, 26.0, 6000.0), (26.0, None, 6000.0), (0.0, 0.0, 0.0)],
)
def test_a_missing_elevation_or_distance_gives_an_unknown_grade(
    gain: float | None, loss: float | None, distance: float
) -> None:
    assert mean_abs_grade_pct(gain, loss, distance) is None  # never 0


def test_a_hilly_run_is_flagged() -> None:
    result = analyse_run(steady_run(5), HR_MAX, None, 3.0, PARAMS)

    assert result.flags == (Flag.HILLY,)


def test_a_grade_at_the_threshold_is_not_hilly() -> None:
    result = analyse_run(steady_run(5), HR_MAX, None, PARAMS.hilly_grade_pct, PARAMS)

    assert result.flags == ()


def test_an_unknown_grade_gives_grade_unknown() -> None:
    result = analyse_run(steady_run(5), HR_MAX, None, None, PARAMS)

    assert result.analysable
    assert result.flags == (Flag.GRADE_UNKNOWN,)


# --- Labels, treadmill and reliability ---------------------------------------------------


def test_a_non_aerobic_label_wins_over_an_aerobic_one() -> None:
    labels = frozenset({LONG_LABEL, RACE_LABEL})

    result = analyse_run(steady_run(5), HR_MAX, None, FLAT, PARAMS, labels=labels)

    assert result.reasons == (Reason.EXCLUDED_BY_LABEL,)


def test_an_aerobic_label_skips_the_ceiling_check_but_flags_a_portion_above_it() -> None:
    # Spec: an easy run at 82 % of HR max (164 bpm, ceiling 150) is analysed, flagged.
    labels = frozenset({EASY_LABEL})

    result = analyse_run(steady_run(5, hr=164), HR_MAX, None, FLAT, PARAMS, labels=labels)

    assert result.analysable
    assert result.flags == (Flag.ABOVE_AEROBIC_CEILING,)
    assert result.reliability == Reliability.MEDIUM


def test_an_aerobic_label_below_the_ceiling_adds_no_flag() -> None:
    labels = frozenset({EASY_LABEL})

    result = analyse_run(steady_run(5), HR_MAX, None, FLAT, PARAMS, labels=labels)

    assert result.flags == ()


def test_a_label_counts_by_its_family_not_by_its_code() -> None:
    # A label added to the catalogue later: its family decides, whatever its code.
    labels = frozenset({RunLabel("new_hard_session", LabelFamily.NON_AEROBIC)})

    result = analyse_run(steady_run(5), HR_MAX, None, FLAT, PARAMS, labels=labels)

    assert result.reasons == (Reason.EXCLUDED_BY_LABEL,)


def test_a_context_label_changes_nothing() -> None:
    labels = frozenset({TRAIL_LABEL})

    result = analyse_run(steady_run(5, hr=165), HR_MAX, None, FLAT, PARAMS, labels=labels)

    assert not result.analysable  # the ceiling is still checked
    assert result.reasons == (Reason.NO_STEADY_PORTION,)


def test_with_an_aerobic_label_an_unknown_hr_max_is_not_flagged() -> None:
    labels = frozenset({EASY_LABEL})

    result = analyse_run(steady_run(5), None, None, FLAT, PARAMS, labels=labels)

    assert result.flags == ()


def test_a_treadmill_run_is_flagged() -> None:
    result = analyse_run(steady_run(5), HR_MAX, "treadmill", FLAT, PARAMS)

    assert result.flags == (Flag.TREADMILL,)


def test_the_treadmill_label_adds_the_treadmill_flag() -> None:
    labels = frozenset({TREADMILL_LABEL})

    result = analyse_run(steady_run(5), HR_MAX, None, FLAT, PARAMS, labels=labels)

    assert result.flags == (Flag.TREADMILL,)


def test_reliability_depends_on_the_number_of_flags() -> None:
    assert reliability([]) == Reliability.HIGH
    assert reliability([Flag.HILLY]) == Reliability.MEDIUM
    assert reliability([Flag.HILLY, Flag.TREADMILL]) == Reliability.LOW


# --- Gap to the aerobic ceiling (science.md §2) ----------------------------------------


@pytest.mark.parametrize(
    ("avg_hr", "ceiling", "expected"),
    [(160.0, 150.0, 10.0), (140.0, 150.0, -10.0), (140.0, None, None)],
    ids=["above", "below: negative", "no HR max"],
)
def test_the_gap_to_the_ceiling_is_signed(
    avg_hr: float, ceiling: float | None, expected: float | None
) -> None:
    assert hr_above_ceiling_bpm(avg_hr, ceiling) == expected
