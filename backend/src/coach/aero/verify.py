"""Check a model's answer against its context before it is ever shown.

Two rules: every number of the text appears in the context (rounding as the text gives
it is accepted) or among the numbers its prompt explains, and every run cited as
[run:ID] is one the context allows. The model is told never to compute; this is where
that is enforced. The same check serves every place: each one says what it allows.
"""

import re
from collections.abc import Collection, Iterator

from pydantic import BaseModel

from coach.aero.models import CoachAnswer

RUN_CITATION = re.compile(r"\[run:(\d+)\]")
NUMBER = re.compile(r"\d+(?:\.\d+)?")  # no sign: "dropped 3.2 %" for -3.2 is fine


def verify_answer(
    answer: CoachAnswer,
    context: BaseModel,
    run_ids: Collection[int],
    prompt_numbers: Collection[float],
) -> list[str]:
    """Problems found in the headline and the answer; an empty list means valid.

    run_ids: the runs the answer may cite. prompt_numbers: the numbers the place's prompt
    itself explains ("4-week average"), accepted without being in the context; a closed
    list, so the other numbers of the prompt (its examples) are not.
    Each problem names the offending number or run id; the caller decides what to log.
    """
    known = [*_numbers_in(context.model_dump(mode="json")), *prompt_numbers]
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
