"""Unit tests for the checks of a model's answer (aero/verify.py).

The step is kept empty on purpose (see verify.py): every answer passes, even one whose
numbers and cited runs are not in the context.
"""

from datetime import date

from coach.aero.models import CoachAnswer, CoachPeriod, CoachProfile, EfCoachContext
from coach.aero.verify import verify_answer


def test_every_answer_passes() -> None:
    context = EfCoachContext(
        period=CoachPeriod(start=date(2026, 9, 5), end=date(2026, 10, 19)),
        filter=[],
        profile=CoachProfile(hr_max_bpm=192, hr_max_source=None, aerobic_ceiling_bpm=144),
        run_count=0,
        eligible_count=0,
        trend=None,
        eligible_runs=[],
        excluded_runs=[],
    )
    answer = CoachAnswer(headline="Up 42.4 % in a month.", answer="Like your run [run:99999].")

    assert verify_answer(answer, context) == []
