"""Unit tests for the checks of a model's answer (aero/verify.py).

A small context built by hand: every number the tests write is either in it or not, on
purpose. Rules: numbers of the text come from the context (rounding as written and sign
aside) or from the closed list of the prompt; cited runs are among those the caller allows.
The check knows no place: the run ids and the prompt's numbers are given here, as a
place of the service would.
"""

from datetime import date

import pytest

from coach.aero.models import (
    CoachAnswer,
    CoachEligibleRun,
    CoachExcludedRun,
    CoachPeriod,
    CoachProfile,
    CoachTrend,
    EfCoachContext,
)
from coach.aero.verify import verify_answer
from coach.analytics.science.ef import DecouplingVerdict, Reason, Reliability
from coach.analytics.science.trends import TrendVerdict

CONTEXT = EfCoachContext(
    period=CoachPeriod(start=date(2026, 9, 5), end=date(2026, 10, 19)),
    filter=[],
    profile=CoachProfile(hr_max_bpm=192, hr_max_source=None, aerobic_ceiling_bpm=144),
    run_count=2,
    eligible_count=1,
    trend=CoachTrend(
        change_pct=6.43,  # more decimals than the backend gives: to test the rounding
        change_ci_low_pct=-3.2,
        change_ci_high_pct=18.1,
        verdict=TrendVerdict.UNCLEAR,
    ),
    eligible_runs=[
        CoachEligibleRun(
            id=19,
            date=date(2026, 10, 14),
            name="Long run",
            labels=["long"],
            ef=1.12,
            decoupling_pct=2.7,
            decoupling_verdict=DecouplingVerdict.STABLE,
            pace="6:49 /km",
            avg_hr=139,
            portion_km=12.3,
            portion_min=84,
            hr_above_ceiling_bpm=-5,
            avg_4w=1.08,
            ef_vs_avg_4w=3.7,
            flags=[],
            reliability=Reliability.HIGH,
        )
    ],
    excluded_runs=[
        CoachExcludedRun(
            id=23,
            date=date(2026, 10, 18),
            name=None,
            labels=["race"],
            distance_km=21.1,
            reason=Reason.EXCLUDED_BY_LABEL,
        )
    ],
)


RUN_IDS = frozenset({19, 23})  # the runs of CONTEXT, eligible and excluded
PROMPT_NUMBERS = (0.0, 4.0, 95.0)  # those of PROGRESS_EF, as an example


def problems(
    answer: str,
    headline: str = "Your efficiency may be rising.",
    run_ids: frozenset[int] = RUN_IDS,
) -> list[str]:
    return verify_answer(
        CoachAnswer(headline=headline, answer=answer), CONTEXT, run_ids, PROMPT_NUMBERS
    )


def test_an_answer_made_of_the_context_is_valid() -> None:
    text = (
        "Your EF changed by 6.43 % over the period, a range of -3.2 to 18.1 %. "
        "The long run of Oct 14 [run:19] at 6:49 /km and 139 bpm reached 1.12, "
        "with a drift of 2.7 %, four days before your race of Oct 18 [run:23] (21.1 km)."
    )

    assert problems(text) == []


def test_a_number_absent_from_the_context_is_reported() -> None:
    assert problems("Your EF rose by 7.5 %.") == ["unknown number 7.5"]


def test_a_number_in_the_headline_is_checked_too() -> None:
    assert problems("Fine.", headline="Up 13 % in a month.") == ["unknown number 13"]


def test_a_whole_number_is_accepted_when_a_value_rounds_to_it() -> None:
    # A known limit of the rounding rule: 12 is accepted because 12.3 km rounds to it.
    assert problems("About 12 km.") == []


@pytest.mark.parametrize(
    ("written", "valid"),
    [("6.4", True), ("6", True), ("6.43", True), ("6.5", False), ("6.42", False)],
)
def test_a_number_may_be_rounded_as_written_but_not_changed(written: str, valid: bool) -> None:
    # The context has 6.43: rounded to the decimals written, it gives 6.4, 6 and 6.43.
    assert (problems(f"A change of {written} %.") == []) is valid


def test_the_sign_is_not_checked() -> None:
    # The context has -3.2: "dropped by 3.2 %" is a correct reading of it.
    assert problems("In the worst case it dropped by 3.2 %.") == []


def test_dates_and_paces_give_their_numbers() -> None:
    # 2026-10-14 gives 14 (and 10, 2026); "6:49 /km" gives 6 and 49.
    assert problems("On Oct 14 you ran 6:49 per km, in 2026.") == []


def test_numbers_explained_by_the_prompt_are_accepted_and_no_others() -> None:
    assert problems("Over the 95 % range, the 4-week average, away from 0.") == []
    # 120 is in the prompt too ("60 to 120 words"), but not in the closed list.
    assert problems("About 120 runs.") == ["unknown number 120"]


def test_a_cited_run_must_be_in_the_context() -> None:
    assert problems("The run of Oct 14 [run:20] stood out.") == ["unknown run 20"]


def test_only_the_runs_the_caller_allows_may_be_cited() -> None:
    # 23 is a run of the context, but this caller allows 19 only.
    assert problems("Your race [run:23].", run_ids=frozenset({19})) == ["unknown run 23"]


def test_the_id_of_a_citation_is_not_read_as_a_number() -> None:
    # 23 is an id, but nothing else in the text is checked against it: only the citation.
    assert problems("Your race [run:23].") == []
