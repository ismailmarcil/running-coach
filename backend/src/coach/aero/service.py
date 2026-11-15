"""Aero's text for the EF card of Progress: context -> cache -> model -> checks -> cache.

The model never sees anything but the context, and its reply is shown only once it is
valid JSON of the expected shape whose numbers and run ids all come from the context.
Anything else gives the status "error", never a doubtful text. The caller provides the
Session, the client (None when Aero is not configured) and the current instant, and
commits the transaction.
"""

import hashlib
import json
import logging
from collections.abc import Collection
from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.orm import Session

from coach.aero.client import ChatClient, Message, ModelError
from coach.aero.context import build_ef_context
from coach.aero.models import CoachAnswer, EfCoachContext
from coach.aero.prompts import BASE, PROGRESS_EF, PROMPT_VERSION
from coach.aero.verify import verify_answer
from coach.analytics.science.parameters import EfParameters
from coach.db import repositories

# Codes and counts only: never the context, the reply or the error message.
logger = logging.getLogger(__name__)


class AeroStatus(StrEnum):
    OK = "ok"
    NOT_ENOUGH_DATA = "not_enough_data"  # no trend line: the front shows a fixed sentence
    DISABLED = "disabled"  # no model configured (address or key missing)
    ERROR = "error"  # model unreachable, or a reply that failed a check


class AeroAnswer(BaseModel):
    """Response of /api/aero/progress-ef. The status is a code, translated by the front."""

    model_config = ConfigDict(frozen=True)

    status: AeroStatus
    headline: str | None  # only with "ok"
    answer: str | None
    cached: bool  # True: read from the cache, the model was not called


def get_progress_ef_answer(
    session: Session,
    client: ChatClient | None,
    date_from: date,
    date_to: date,
    params: EfParameters,
    now: datetime,
    labels: Collection[str] = (),
    unlabelled: bool = False,
) -> AeroAnswer:
    """Aero's reading of the EF of a period, with the same filter as the card."""
    if client is None:
        return _without_text(AeroStatus.DISABLED)
    context = build_ef_context(session, date_from, date_to, params, labels, unlabelled)
    if context.trend is None:
        return _without_text(AeroStatus.NOT_ENOUGH_DATA)

    key = fingerprint(context, PROMPT_VERSION, client.model)
    cached = repositories.get_aero_answer(session, key)
    if cached is not None:
        return AeroAnswer(
            status=AeroStatus.OK, headline=cached.headline, answer=cached.answer, cached=True
        )

    answer = _ask(client, context)
    if answer is None:
        return _without_text(AeroStatus.ERROR)
    repositories.save_aero_answer(
        session, key, PROMPT_VERSION, client.model, answer.headline, answer.answer, now
    )
    return AeroAnswer(
        status=AeroStatus.OK, headline=answer.headline, answer=answer.answer, cached=False
    )


def fingerprint(context: EfCoachContext, prompt_version: str, model: str) -> str:
    """sha256 of everything that shapes the text: same inputs, same key.

    Keys sorted and no spaces: the same values always give the same bytes.
    """
    payload = {
        "context": context.model_dump(mode="json"),
        "prompt_version": prompt_version,
        "model": model,
    }
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def progress_ef_messages(context: EfCoachContext) -> list[Message]:
    """The messages sent to the model: the prompts, then the context as JSON.

    Public for the evaluation set, which sends the same messages and keeps every reply.
    """
    return [
        {"role": "system", "content": BASE + "\n" + PROGRESS_EF},
        {"role": "user", "content": context.model_dump_json()},
    ]


def _ask(client: ChatClient, context: EfCoachContext) -> CoachAnswer | None:
    """Call the model and check its reply; None (logged as a code) when anything fails."""
    try:
        reply = client.complete(progress_ef_messages(context))
    except ModelError as e:
        logger.warning("aero progress-ef: model error (%s)", e)
        return None
    try:
        answer = CoachAnswer.model_validate_json(reply)
    except ValidationError:
        logger.warning("aero progress-ef: reply is not a valid answer")
        return None
    problems = verify_answer(answer, context)
    if problems:
        logger.warning("aero progress-ef: %d unverified number(s) or run id(s)", len(problems))
        return None
    return answer


def _without_text(status: AeroStatus) -> AeroAnswer:
    return AeroAnswer(status=status, headline=None, answer=None, cached=False)
