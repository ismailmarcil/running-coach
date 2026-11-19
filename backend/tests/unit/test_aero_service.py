"""Unit tests for the orchestration of Aero (aero/service.py), with the fake model client.

No network: FakeChatClient returns the replies given by each test and records the calls.
Hand-built runs in an in-memory database built by the migrations (stored_runs.py), so the
cache table exists. Each call runs in its own Session and commits, as the route does: a
text read back from the cache really comes from the database.
"""

import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.aero.client import FakeChatClient, ModelError
from coach.aero.context import build_ef_context
from coach.aero.models import EfCoachContext
from coach.aero.prompts import BASE, PROGRESS_EF, PROGRESS_EF_VERSION
from coach.aero.service import AeroAnswer, AeroStatus, fingerprint, get_progress_ef_answer
from coach.analytics.science.parameters import DEFAULT_PARAMETERS
from stored_runs import FROM, TO, add_run, new_engine

PARAMS = DEFAULT_PARAMETERS
NOW = datetime(2026, 11, 15, 12, 0, tzinfo=UTC)


@pytest.fixture
def engine() -> Engine:
    return new_engine()


@pytest.fixture
def runs(engine: Engine) -> list[int]:
    """5 runs over 16 days: enough for a trend line. Returns their ids."""
    return [
        add_run(engine, FROM + timedelta(days=offset), hr=150 - index)
        for index, offset in enumerate([0, 4, 8, 12, 16])
    ]


def ask(engine: Engine, client: FakeChatClient | None) -> AeroAnswer:
    with Session(engine) as session:
        answer = get_progress_ef_answer(session, client, FROM, TO, PARAMS, NOW)
        session.commit()
        return answer


def context(engine: Engine) -> EfCoachContext:
    with Session(engine) as session:
        return build_ef_context(session, FROM, TO, PARAMS)


def reply(headline: str, answer: str) -> str:
    return json.dumps({"headline": headline, "answer": answer})


def valid_reply(run_id: int) -> str:
    return reply("Your efficiency may be rising.", f"Your run of Oct 1 [run:{run_id}] began it.")


def test_a_valid_reply_is_returned_then_read_from_the_cache_without_a_call(
    engine: Engine, runs: list[int]
) -> None:
    client = FakeChatClient([valid_reply(runs[0])])

    first = ask(engine, client)
    second = ask(engine, client)

    assert first == AeroAnswer(
        status=AeroStatus.OK,
        headline="Your efficiency may be rising.",
        answer=f"Your run of Oct 1 [run:{runs[0]}] began it.",
        cached=False,
    )
    assert second == first.model_copy(update={"cached": True})
    assert len(client.calls) == 1


def test_the_model_receives_the_prompts_then_the_context(engine: Engine, runs: list[int]) -> None:
    client = FakeChatClient([valid_reply(runs[0])])

    ask(engine, client)

    ((system, user),) = client.calls
    assert system == {"role": "system", "content": BASE + "\n" + PROGRESS_EF}
    assert user["role"] == "user"
    assert json.loads(user["content"]) == context(engine).model_dump(mode="json")


def test_a_new_run_changes_the_fingerprint_and_the_text_is_written_again(
    engine: Engine, runs: list[int]
) -> None:
    client = FakeChatClient([valid_reply(runs[0]), valid_reply(runs[0])])
    ask(engine, client)
    before = fingerprint(context(engine), PROGRESS_EF_VERSION, client.model)

    add_run(engine, TO)
    after = fingerprint(context(engine), PROGRESS_EF_VERSION, client.model)
    answer = ask(engine, client)

    assert after != before
    assert answer.cached is False
    assert len(client.calls) == 2


def test_the_fingerprint_depends_on_the_prompt_version_and_the_model(
    engine: Engine, runs: list[int]
) -> None:
    ctx = context(engine)
    key = fingerprint(ctx, "v1", "model-a")

    assert fingerprint(ctx, "v1", "model-a") == key  # same inputs, same key
    assert len(key) == 64  # sha256 in hexadecimal
    assert fingerprint(ctx, "v2", "model-a") != key
    assert fingerprint(ctx, "v1", "model-b") != key


@pytest.mark.parametrize(
    "bad_reply",
    [
        "Your efficiency is rising.",  # not JSON
        json.dumps({"headline": "Rising."}),  # no answer
        reply("Rising by 42.4 %.", "Keep going."),  # a number that is not in the context
        reply("Rising.", "Your run [run:99999] stood out."),  # an unknown run
    ],
    ids=["not JSON", "missing field", "unknown number", "unknown run"],
)
def test_a_doubtful_reply_gives_an_error_and_is_not_cached(
    engine: Engine, runs: list[int], bad_reply: str
) -> None:
    client = FakeChatClient([bad_reply, valid_reply(runs[0])])

    failed = ask(engine, client)
    retried = ask(engine, client)

    assert failed == AeroAnswer(status=AeroStatus.ERROR, headline=None, answer=None, cached=False)
    assert (retried.status, retried.cached) == (AeroStatus.OK, False)  # the model was asked again
    assert len(client.calls) == 2


def test_an_unreachable_model_gives_an_error(engine: Engine, runs: list[int]) -> None:
    answer = ask(engine, FakeChatClient([ModelError("APIConnectionError")]))

    assert answer.status == AeroStatus.ERROR


def test_without_a_trend_line_there_is_no_call(engine: Engine) -> None:
    add_run(engine, FROM)
    client = FakeChatClient([])

    answer = ask(engine, client)

    assert answer == AeroAnswer(
        status=AeroStatus.NOT_ENOUGH_DATA, headline=None, answer=None, cached=False
    )
    assert client.calls == []


def test_without_a_client_aero_is_disabled(engine: Engine, runs: list[int]) -> None:
    assert ask(engine, None).status == AeroStatus.DISABLED
