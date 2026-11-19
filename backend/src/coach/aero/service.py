"""Aero's texts: context -> cache -> model -> checks -> cache, one function per place.

The model never sees anything but the context, and its reply is shown only once it is
valid JSON of the expected shape whose numbers and run ids all come from the context.
Anything else gives the status "error", never a doubtful text. The caller provides the
Session, the client (None when Aero is not configured) and the current instant, and
commits the transaction.

Each place (get_progress_ef_answer, get_activity_answer) builds its context and says
what its answer may cite; the common core (_answer) does the rest, the same way for every place.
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
from coach.aero.context import build_activity_context, build_ef_context
from coach.aero.models import ActivityCoachContext, CoachAnswer, EfCoachContext
from coach.aero.prompts import (
    ACTIVITY_VERSION,
    BASE,
    PROGRESS_EF,
    PROGRESS_EF_VERSION,
    activity_prompt,
)
from coach.aero.verify import verify_answer
from coach.analytics.science.parameters import EfParameters
from coach.db import repositories

# Codes and counts only: never the context, the reply or the error message.
logger = logging.getLogger(__name__)

# Numbers the PROGRESS_EF prompt explains, accepted without being in the context: 0 (the
# boundary of the verdict), 4 (the "4-week average") and 95 (the "95 % range").
PROGRESS_EF_NUMBERS = (0.0, 4.0, 95.0)
# Numbers the ACTIVITY prompt explains: 4 (the "4-week average") and 8 (the "8 weeks"
# of history).
ACTIVITY_NUMBERS = (4.0, 8.0)


class AeroStatus(StrEnum):
    OK = "ok"
    NOT_ENOUGH_DATA = "not_enough_data"  # no trend line: the front shows a fixed sentence
    DISABLED = "disabled"  # no model configured (address or key missing)
    ERROR = "error"  # model unreachable, or a reply that failed a check


class AeroAnswer(BaseModel):
    """Response of the /api/aero/ routes. The status is a code, translated by the front."""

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
    run_ids = {run.id for run in context.eligible_runs} | {run.id for run in context.excluded_runs}
    return _answer(
        session,
        client,
        context,
        progress_ef_messages(context),
        PROGRESS_EF_VERSION,
        run_ids,
        PROGRESS_EF_NUMBERS,
        now,
    )


def progress_ef_messages(context: EfCoachContext) -> list[Message]:
    """The messages sent to the model for the EF card of Progress.

    Public for the evaluation set, which sends the same messages and keeps every reply.
    """
    return _messages(PROGRESS_EF, context)


def get_activity_answer(
    session: Session,
    client: ChatClient | None,
    activity_id: int,
    params: EfParameters,
    now: datetime,
) -> AeroAnswer | None:
    """Aero's reading of one run, against the 8 weeks before it; None if the id is unknown."""
    if client is None:
        return _without_text(AeroStatus.DISABLED)
    context = build_activity_context(session, activity_id, params)
    if context is None:
        return None
    run_ids = {context.run.id} | {run.id for run in context.history}
    return _answer(
        session,
        client,
        context,
        activity_messages(context),
        ACTIVITY_VERSION,
        run_ids,
        ACTIVITY_NUMBERS,
        now,
    )


def activity_messages(context: ActivityCoachContext) -> list[Message]:
    """The messages sent to the model for the Activity page, guides chosen by its labels.

    Public for the evaluation set, which sends the same messages and keeps every reply.
    """
    return _messages(activity_prompt(context.run.labels), context)


def fingerprint(context: BaseModel, prompt_version: str, model: str) -> str:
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


def _answer(
    session: Session,
    client: ChatClient,
    context: BaseModel,
    messages: list[Message],
    prompt_version: str,
    run_ids: Collection[int],
    prompt_numbers: Collection[float],
    now: datetime,
) -> AeroAnswer:
    """The common core: the cached text if any, else a new, checked one (then cached)."""
    key = fingerprint(context, prompt_version, client.model)
    cached = repositories.get_aero_answer(session, key)
    if cached is not None:
        return AeroAnswer(
            status=AeroStatus.OK, headline=cached.headline, answer=cached.answer, cached=True
        )

    answer = _ask(client, messages, prompt_version)
    if answer is None:
        return _without_text(AeroStatus.ERROR)
    problems = verify_answer(answer, context, run_ids, prompt_numbers)
    if problems:
        logger.warning(
            "aero %s: %d unverified number(s) or run id(s)", prompt_version, len(problems)
        )
        return _without_text(AeroStatus.ERROR)
    repositories.save_aero_answer(
        session, key, prompt_version, client.model, answer.headline, answer.answer, now
    )
    return AeroAnswer(
        status=AeroStatus.OK, headline=answer.headline, answer=answer.answer, cached=False
    )


def _messages(prompt: str, context: BaseModel) -> list[Message]:
    """The prompts (BASE, then the place's), then the context as JSON."""
    return [
        {"role": "system", "content": BASE + "\n" + prompt},
        {"role": "user", "content": context.model_dump_json()},
    ]


def _ask(client: ChatClient, messages: list[Message], prompt_version: str) -> CoachAnswer | None:
    """Call the model and parse its reply; None (logged as a code) when either fails."""
    try:
        reply = client.complete(messages)
    except ModelError as e:
        logger.warning("aero %s: model error (%s)", prompt_version, e)
        return None
    try:
        return CoachAnswer.model_validate_json(reply)
    except ValidationError:
        logger.warning("aero %s: reply is not a valid answer", prompt_version)
        return None


def _without_text(status: AeroStatus) -> AeroAnswer:
    return AeroAnswer(status=status, headline=None, answer=None, cached=False)
