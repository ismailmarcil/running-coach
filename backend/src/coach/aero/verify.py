"""Check a model's answer against its context before it is ever shown.

Two rules: every number of the text appears in the context (rounding as the text gives
it is accepted), and every run cited as [run:ID] is a run of the context. The model is
told never to compute; this is where that is enforced.
"""

import re
from collections.abc import Iterator

from coach.aero.models import CoachAnswer, EfCoachContext

RUN_CITATION = re.compile(r"\[run:(\d+)\]")
NUMBER = re.compile(r"\d+(?:\.\d+)?")  # no sign: "dropped 3.2 %" for -3.2 is fine

# Numbers the prompt itself explains, accepted without being in the context: 0 (the
# boundary of the verdict), 4 (the "4-week average"), 5 (the decoupling threshold, %) and
# 95 (the "95 % range"). A closed list: other numbers of the prompt (its examples) are not.
PROMPT_NUMBERS = (0.0, 4.0, 5.0, 95.0)


def verify_answer(answer: CoachAnswer, context: EfCoachContext) -> list[str]:
    """Problems found in the headline and the answer; an empty list means valid.

    Each problem names the offending number or run id; the caller decides what to log.
    """
    run_ids = {run.id for run in context.eligible_runs} | {run.id for run in context.excluded_runs}
    known = [*_numbers_in(context.model_dump(mode="json")), *PROMPT_NUMBERS]
    problems: list[str] = []
    for text in (answer.headline, answer.answer):
        for cited in RUN_CITATION.findall(text):
            if int(cited) not in run_ids:
                problems.append(f"unknown run {cited}")
        # Citations are checked above: removed so their ids are not read as numbers.
        for written in NUMBER.findall(RUN_CITATION.sub(" ", text)):
            if not _is_known(written, known):
                problems.append(f"unknown number {written}")
    return problems


def _is_known(written: str, known: list[float]) -> bool:
    """True when a value of the context, rounded to the decimals written, gives it."""
    decimals = len(written.partition(".")[2])
    value = float(written)
    return any(abs(round(number, decimals) - value) < 1e-9 for number in known)


def _numbers_in(value: object) -> Iterator[float]:
    """Every number of the context's values, as absolute values: the numbers themselves,
    and those written inside strings (dates "2026-10-14", pace "6:49 /km", run names).
    Field names are not read ("avg_4w" does not make 4 a known number).
    """
    if isinstance(value, dict):
        for item in value.values():
            yield from _numbers_in(item)
    elif isinstance(value, list):
        for item in value:
            yield from _numbers_in(item)
    elif isinstance(value, bool):  # a bool is an int in Python: not a number here
        return
    elif isinstance(value, int | float):
        yield abs(float(value))
    elif isinstance(value, str):
        yield from (float(found) for found in NUMBER.findall(value))
