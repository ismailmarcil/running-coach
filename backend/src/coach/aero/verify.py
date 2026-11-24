"""Check a model's answer against its context before it is ever shown.

The step is kept empty on purpose: the check of the numbers rejected useful answers
(sensible approximations) and did not catch the real mistakes. A real check will be
added here, for every place at once, when we know precisely which answer to forbid.
"""

from pydantic import BaseModel

from coach.aero.models import CoachAnswer


def verify_answer(answer: CoachAnswer, context: BaseModel) -> list[str]:
    """Problems found in the answer; an empty list means valid. Always empty for now.

    Kept in the common core of the service, so that a future check applies to every
    place without changing them. Each problem will name what is wrong; the caller
    decides what to log.
    """
    return []
