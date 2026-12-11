"""Evaluation set of Aero: texts written by the real model from the real runs, to be read.

Manual (marked integration, excluded by default): it reads data/coach.db and calls the
model of the .env (AERO_BASE_URL, AERO_API_KEY, AERO_MODEL), so the contexts leave the
machine when the model is remote. Run it from backend/:

    uv run pytest -m integration tests/integration/test_aero_eval.py

Every reply is kept, valid or not, with the problems found, in
data/aero-eval/<date>-<model>.md (data/ is never committed: the texts describe the
runner's runs). Nothing is written to the database, the cache is not used. A model error
on one pass is written down and the evaluation goes on; the test fails only when every
pass is a model error (no key, no network): the quality is judged by reading the file, and
comparing the files of two models. The summary also counts the calls that needed the
client's second try (json_validate_failed), read from its log.
"""

import logging
from collections import Counter
from datetime import date, datetime

import pytest
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from coach.aero.client import JSON_VALIDATE_FAILED, Message, ModelError, OpenAIChatClient
from coach.aero.context import build_activity_context, build_ef_context
from coach.aero.models import CoachAnswer, EfCoachContext
from coach.aero.prompts import ACTIVITY_VERSION, PROGRESS_EF_VERSION
from coach.aero.service import activity_messages, progress_ef_messages
from coach.aero.verify import verify_answer
from coach.analytics.science.common.parameters import DEFAULT_PARAMETERS
from coach.analytics.services.activities import default_week_period
from coach.config import Settings
from coach.db.engine import make_engine

pytestmark = pytest.mark.integration

TODAY = date.today()
# (name, from, to, labels): the cases of the spec. "12 weeks" is the default period of
# the Progress page: the 12 whole weeks ending with the current one, up to today.
PROGRESS_CASES = [
    ("last 12 weeks", default_week_period(TODAY)[0], TODAY, []),
    ("2026-09-05 to 2026-10-19 (improving)", date(2026, 9, 5), date(2026, 10, 19), []),
    ("last 12 weeks, long runs", default_week_period(TODAY)[0], TODAY, ["long"]),
]
# (name, id, date): the runs of the spec, validated on 2026-11-20. Ids change when the
# database is rebuilt: the date tells when an id no longer points to the expected run.
ACTIVITY_CASES = [
    ("race: Málaga half marathon", 26, date(2026, 11, 8)),
    ("long, analysed", 19, date(2026, 10, 14)),
    ("easy, analysed", 21, date(2026, 10, 18)),
    ("long above the aerobic ceiling", 23, date(2026, 10, 26)),
    ("recovery after the race", 27, date(2026, 11, 12)),
    ("intervals", 22, date(2026, 10, 21)),
    ("intervals + race_pace", 20, date(2026, 10, 16)),
    ("tempo", 18, date(2026, 10, 8)),
    ("no label, empty history", 6, date(2026, 8, 29)),
]
# Separate calls for each case: two texts from the same messages show how much of a
# difference between two prompts is only the randomness of the model.
PASSES = 2


def test_the_model_writes_the_texts_of_the_evaluation_set(
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = Settings()
    if not settings.aero_enabled:
        pytest.skip("Aero is not configured: set AERO_API_KEY (and AERO_BASE_URL) in .env")
    client = OpenAIChatClient(
        settings.aero_base_url,
        settings.aero_api_key.get_secret_value(),
        settings.aero_model,
        settings.aero_reasoning_effort,
    )
    engine = make_engine(settings.db_path)

    # The outcome of every pass ("valid", "rejected", "error"), filled by _one_pass.
    outcomes: Counter[str] = Counter()
    sections = [f"# Progress, EF card (prompt `{PROGRESS_EF_VERSION}`)"]
    with (
        caplog.at_level(logging.WARNING, logger="coach.aero.client"),
        Session(engine) as session,
    ):
        for name, date_from, date_to, labels in PROGRESS_CASES:
            ctx = build_ef_context(session, date_from, date_to, DEFAULT_PARAMETERS, labels)
            sections.append(_evaluate_progress(client, outcomes, name, ctx))
        sections.append(f"# Activity page (prompt `{ACTIVITY_VERSION}`)")
        for name, activity_id, expected_date in ACTIVITY_CASES:
            sections.append(
                _evaluate_activity(client, outcomes, session, name, activity_id, expected_date)
            )
    total = outcomes.total()
    # One warning of the client per second try (client.py), whatever its outcome.
    retried = sum(JSON_VALIDATE_FAILED in record.getMessage() for record in caplog.records)
    summary = (
        f"# Summary\n\n{total} passes: {outcomes['valid']} valid, "
        f"{outcomes['rejected']} rejected, {outcomes['error']} model errors; "
        f"{retried} needed a second try ({JSON_VALIDATE_FAILED})."
    )

    out_dir = settings.data_dir / "aero-eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    model = settings.aero_model.replace("/", "_")
    path = out_dir / f"{datetime.now():%Y-%m-%d-%H%M}-{model}.md"
    effort = client.reasoning_effort or "provider default (not sent)"
    header = (
        f"# Aero, evaluation set\n\nModel: `{settings.aero_model}`, "
        f"reasoning effort: `{effort}`, {PASSES} passes per case."
    )
    path.write_text("\n\n".join([header, *sections, summary]) + "\n", encoding="utf-8")
    print(f"\nTexts written to {path}\n{summary}")
    assert total == 0 or outcomes["error"] < total, "every call to the model failed"


def _evaluate_progress(
    client: OpenAIChatClient, outcomes: Counter[str], name: str, ctx: EfCoachContext
) -> str:
    """One Progress case, as a Markdown section."""
    lines = [f"## {name}", ""]
    if ctx.trend is None:
        return "\n".join([*lines, "No trend line: not_enough_data, the model is not called."])
    trend = ctx.trend
    lines.append(
        f"Verdict `{trend.verdict}`, change {trend.change_pct} % "
        f"({trend.change_ci_low_pct} to {trend.change_ci_high_pct}), "
        f"{ctx.eligible_count} eligible runs of {ctx.run_count}, filter {ctx.filter}."
    )
    return _with_reply(lines, client, outcomes, progress_ef_messages(ctx), ctx)


def _evaluate_activity(
    client: OpenAIChatClient,
    outcomes: Counter[str],
    session: Session,
    name: str,
    activity_id: int,
    expected: date,
) -> str:
    """One Activity case, as a Markdown section."""
    lines = [f"## {name} ([run:{activity_id}])", ""]
    ctx = build_activity_context(session, activity_id, DEFAULT_PARAMETERS)
    if ctx is None or ctx.run.date != expected:
        found = "unknown id" if ctx is None else f"a run of {ctx.run.date}"
        return "\n".join([*lines, f"**Wrong run**: {found}, expected {expected} (rebuild?)."])
    run, analysis = ctx.run, ctx.analysis
    lines.append(
        f"{run.date}, labels {run.labels}, {len(ctx.laps)} laps, "
        f"{len(ctx.history)} runs in the history. Analysis: "
        + (
            f"EF {analysis.ef}, decoupling {analysis.decoupling_pct} % "
            f"(`{analysis.decoupling_verdict}`), flags {analysis.flags}, "
            f"reliability `{analysis.reliability}`."
            if analysis.analysable
            else f"not analysable, reasons {analysis.reasons}."
        )
    )
    return _with_reply(lines, client, outcomes, activity_messages(ctx), ctx)


def _with_reply(
    lines: list[str],
    client: OpenAIChatClient,
    outcomes: Counter[str],
    messages: list[Message],
    ctx: BaseModel,
) -> str:
    """The section's lines, then one subsection per pass: a reply of the model, its checks."""
    sections = ["\n".join(lines)]
    for number in range(1, PASSES + 1):
        outcome, text = _one_pass(number, client, messages, ctx)
        outcomes[outcome] += 1
        sections.append(text)
    return "\n\n".join(sections)


def _one_pass(
    number: int,
    client: OpenAIChatClient,
    messages: list[Message],
    ctx: BaseModel,
) -> tuple[str, str]:
    """One call to the model (no cache): its outcome, and a Markdown subsection."""
    title = f"### Pass {number}"
    try:
        reply = client.complete(messages)
    except ModelError as e:  # only the type and the provider's code (client.py)
        return "error", "\n".join([title, "", f"Checks: **model error**: {e}."])
    try:
        answer = CoachAnswer.model_validate_json(reply)
    except ValidationError:
        # Rejected, as in the service: the text would not be shown.
        lines = [title, "", "**Invalid reply** (not the expected JSON):", "", reply]
        return "rejected", "\n".join(lines)
    problems = verify_answer(answer, ctx)  # empty for now (verify.py): "valid"
    outcome = "valid" if not problems else "rejected"
    status = "valid" if not problems else f"**rejected**: {', '.join(problems)}"
    return outcome, "\n".join(
        [
            title,
            "",
            f"Checks: {status}. Answer: {len(answer.answer.split())} words.",
            "",
            f"**{answer.headline}**",
            "",
            answer.answer,
        ]
    )
