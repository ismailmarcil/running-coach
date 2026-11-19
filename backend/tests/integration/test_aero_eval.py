"""Evaluation set of Aero: texts written by the real model from the real runs, to be read.

Manual (marked integration, excluded by default): it reads data/coach.db and calls the
model of the .env (AERO_BASE_URL, AERO_API_KEY, AERO_MODEL), so the contexts leave the
machine when the model is remote. Run it from backend/:

    uv run pytest -m integration tests/integration/test_aero_eval.py

Every reply is kept, valid or not, with the problems found, in
data/aero-eval/<date>-<model>.md (data/ is never committed: the texts describe the
runner's runs). Nothing is written to the database, the cache is not used. The test fails
only when the model cannot be reached: the quality is judged by reading the file, and
comparing the files of two models.
"""

from datetime import date, datetime

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from coach.aero.client import OpenAIChatClient
from coach.aero.context import build_ef_context
from coach.aero.models import CoachAnswer, EfCoachContext
from coach.aero.prompts import PROGRESS_EF_VERSION
from coach.aero.service import PROGRESS_EF_NUMBERS, progress_ef_messages
from coach.aero.verify import verify_answer
from coach.analytics.science.parameters import DEFAULT_PARAMETERS
from coach.analytics.services.activities import default_week_period
from coach.config import Settings
from coach.db.engine import make_engine

pytestmark = pytest.mark.integration

TODAY = date.today()
# (name, from, to, labels): the cases of the spec. "12 weeks" is the default period of
# the Progress page: the 12 whole weeks ending with the current one, up to today.
CASES = [
    ("last 12 weeks", default_week_period(TODAY)[0], TODAY, []),
    ("2026-09-05 to 2026-10-19 (improving)", date(2026, 9, 5), date(2026, 10, 19), []),
    ("last 12 weeks, long runs", default_week_period(TODAY)[0], TODAY, ["long"]),
]


def test_the_model_writes_the_texts_of_the_evaluation_set() -> None:
    settings = Settings()
    if not settings.aero_enabled:
        pytest.skip("Aero is not configured: set AERO_API_KEY (and AERO_BASE_URL) in .env")
    client = OpenAIChatClient(
        settings.aero_base_url, settings.aero_api_key.get_secret_value(), settings.aero_model
    )
    engine = make_engine(settings.db_path)

    sections = []
    with Session(engine) as session:
        for name, date_from, date_to, labels in CASES:
            ctx = build_ef_context(session, date_from, date_to, DEFAULT_PARAMETERS, labels)
            sections.append(_evaluate(client, name, ctx))

    out_dir = settings.data_dir / "aero-eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    model = settings.aero_model.replace("/", "_")
    path = out_dir / f"{datetime.now():%Y-%m-%d-%H%M}-{model}.md"
    header = (
        f"# Aero, evaluation set\n\nModel: `{settings.aero_model}`, prompt `{PROGRESS_EF_VERSION}`"
    )
    path.write_text("\n\n".join([header, *sections]) + "\n", encoding="utf-8")
    print(f"\nTexts written to {path}")
    assert path.exists()


def _evaluate(client: OpenAIChatClient, name: str, ctx: EfCoachContext) -> str:
    """One case: the reply of the model and its checks, as a Markdown section."""
    lines = [f"## {name}", ""]
    if ctx.trend is None:
        return "\n".join([*lines, "No trend line: not_enough_data, the model is not called."])
    trend = ctx.trend
    lines.append(
        f"Verdict `{trend.verdict}`, change {trend.change_pct} % "
        f"({trend.change_ci_low_pct} to {trend.change_ci_high_pct}), "
        f"{ctx.eligible_count} eligible runs of {ctx.run_count}, filter {ctx.filter}."
    )
    reply = client.complete(progress_ef_messages(ctx))  # ModelError: the test fails
    try:
        answer = CoachAnswer.model_validate_json(reply)
    except ValidationError:
        return "\n".join([*lines, "", "**Invalid reply** (not the expected JSON):", "", reply])
    # The same runs as get_progress_ef_answer allows: eligible and excluded.
    run_ids = {run.id for run in ctx.eligible_runs} | {run.id for run in ctx.excluded_runs}
    problems = verify_answer(answer, ctx, run_ids, PROGRESS_EF_NUMBERS)
    status = "valid" if not problems else f"**rejected**: {', '.join(problems)}"
    return "\n".join(
        [
            *lines,
            f"Checks: {status}. Answer: {len(answer.answer.split())} words.",
            "",
            f"**{answer.headline}**",
            "",
            answer.answer,
        ]
    )
