"""Unit tests for the orchestration of Aero (aero/service.py), with the fake model client.

No network: FakeChatClient returns the replies given by each test and records the calls.
Hand-built runs in an in-memory database built by the migrations (stored_runs.py), so the
cache table exists. Each call runs in its own Session and commits, as the route does: a
text read back from the cache really comes from the database.
"""

import json
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.aero.client import FakeChatClient, ModelError
from coach.aero.context import build_activity_context, build_ef_context
from coach.aero.models import ActivityCoachContext, EfCoachContext
from coach.aero.prompts import (
    ACTIVITY_VERSION,
    BASE,
    PROGRESS_EF,
    PROGRESS_EF_VERSION,
    activity_prompt,
)
from coach.aero.service import (
    AeroAnswer,
    AeroStatus,
    fingerprint,
    get_activity_answer,
    get_progress_ef_answer,
)
from coach.analytics.science.common.parameters import DEFAULT_PARAMETERS
from stored_runs import FROM, TO, add_run, label, new_engine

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
    before = fingerprint(
        context(engine), PROGRESS_EF_VERSION, client.model, client.reasoning_effort
    )

    add_run(engine, TO)
    after = fingerprint(context(engine), PROGRESS_EF_VERSION, client.model, client.reasoning_effort)
    answer = ask(engine, client)

    assert after != before
    assert answer.cached is False
    assert len(client.calls) == 2


def test_the_fingerprint_depends_on_the_prompt_version_the_model_and_the_effort(
    engine: Engine, runs: list[int]
) -> None:
    ctx = context(engine)
    key = fingerprint(ctx, "v1", "model-a", "high")

    assert fingerprint(ctx, "v1", "model-a", "high") == key  # same inputs, same key
    assert len(key) == 64  # sha256 in hexadecimal
    assert fingerprint(ctx, "v2", "model-a", "high") != key
    assert fingerprint(ctx, "v1", "model-b", "high") != key
    assert fingerprint(ctx, "v1", "model-a", "low") != key
    assert fingerprint(ctx, "v1", "model-a", None) != key  # not sent: another text


def test_a_cached_text_is_not_served_for_another_effort(engine: Engine, runs: list[int]) -> None:
    high = FakeChatClient([valid_reply(runs[0])], reasoning_effort="high")
    low = FakeChatClient([valid_reply(runs[0])], reasoning_effort="low")

    ask(engine, high)
    answer = ask(engine, low)

    assert answer.cached is False
    assert len(low.calls) == 1


@pytest.mark.parametrize(
    "bad_reply",
    [
        "Your efficiency is rising.",  # not JSON
        json.dumps({"headline": "Rising."}),  # no answer
    ],
    ids=["not JSON", "missing field"],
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


# ---- The Activity page: get_activity_answer ----

DAY = date(2026, 10, 20)


@pytest.fixture
def activity(engine: Engine) -> tuple[int, list[int]]:
    """A run on DAY and 3 runs in the weeks before it. Returns the run and its history."""
    history = [add_run(engine, DAY - timedelta(days=days), lap_count=4) for days in [7, 5, 3]]
    return add_run(engine, DAY, lap_count=4), history


def ask_activity(engine: Engine, client: FakeChatClient | None, run_id: int) -> AeroAnswer | None:
    with Session(engine) as session:
        answer = get_activity_answer(session, client, run_id, PARAMS, NOW)
        session.commit()
        return answer


def activity_context(engine: Engine, run_id: int) -> ActivityCoachContext:
    with Session(engine) as session:
        context = build_activity_context(session, run_id, PARAMS)
    assert context is not None
    return context


def test_a_run_text_is_returned_then_read_from_the_cache_without_a_call(
    engine: Engine, activity: tuple[int, list[int]]
) -> None:
    run_id, history = activity
    text = reply("A steady run.", f"As steady as on Oct 13 [run:{history[0]}] [run:{run_id}].")
    client = FakeChatClient([text])

    first = ask_activity(engine, client, run_id)
    second = ask_activity(engine, client, run_id)

    assert first is not None
    assert (first.status, first.cached) == (AeroStatus.OK, False)
    assert second == first.model_copy(update={"cached": True})
    assert len(client.calls) == 1


def test_the_model_receives_the_guides_of_the_run_labels(
    engine: Engine, activity: tuple[int, list[int]]
) -> None:
    run_id, _ = activity
    label(engine, run_id, ["easy", "recovery"])
    client = FakeChatClient([reply("A gentle run.", "Light all along.")])

    ask_activity(engine, client, run_id)

    ((system, user),) = client.calls
    assert system == {
        "role": "system",
        "content": BASE + "\n" + activity_prompt(["easy", "recovery"]),
    }
    assert json.loads(user["content"]) == activity_context(engine, run_id).model_dump(mode="json")


def test_a_label_changed_on_a_history_run_writes_the_text_again(
    engine: Engine, activity: tuple[int, list[int]]
) -> None:
    run_id, history = activity
    client = FakeChatClient([reply("A steady run.", "Steady."), reply("A steady run.", "Steady.")])
    ask_activity(engine, client, run_id)
    before = fingerprint(
        activity_context(engine, run_id), ACTIVITY_VERSION, client.model, client.reasoning_effort
    )

    label(engine, history[0], ["long"])
    after = fingerprint(
        activity_context(engine, run_id), ACTIVITY_VERSION, client.model, client.reasoning_effort
    )
    answer = ask_activity(engine, client, run_id)

    assert after != before
    assert answer is not None and answer.cached is False
    assert len(client.calls) == 2


def test_an_unknown_run_gives_none_without_a_call(engine: Engine) -> None:
    client = FakeChatClient([])

    assert ask_activity(engine, client, 99999) is None
    assert client.calls == []


def test_without_a_client_the_run_text_is_disabled(
    engine: Engine, activity: tuple[int, list[int]]
) -> None:
    answer = ask_activity(engine, None, activity[0])

    assert answer is not None and answer.status == AeroStatus.DISABLED
