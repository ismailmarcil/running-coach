"""Unit tests for the reading guides of the Activity prompt (aero/prompts.py).

The guides themselves are a first version, adjusted with use: only their assembly and
their few hard rules are tested (no number, one guide per non-context label).
"""

import re

import pytest
from sqlalchemy.orm import Session

from coach.aero.prompts import ACTIVITY, GENERAL_GUIDE, LABEL_GUIDES, activity_prompt
from coach.analytics.services.labels import list_labels
from coach.domain.models import LabelFamily
from stored_runs import new_engine


@pytest.mark.parametrize(
    "labels",
    [[], ["treadmill", "trail"], ["not_in_the_guides"]],
    ids=["no label", "context labels only", "code without a guide"],
)
def test_a_run_without_a_guide_of_its_own_gets_the_general_guide(labels: list[str]) -> None:
    assert activity_prompt(labels) == ACTIVITY + GENERAL_GUIDE + "\n"


def test_every_label_with_a_guide_adds_it_in_the_order_of_the_labels() -> None:
    prompt = activity_prompt(["easy", "recovery"])

    assert prompt == ACTIVITY + LABEL_GUIDES["easy"] + "\n" + LABEL_GUIDES["recovery"] + "\n"
    assert GENERAL_GUIDE not in prompt


def test_a_context_label_adds_nothing_to_a_label_with_a_guide() -> None:
    assert activity_prompt(["race", "treadmill"]) == ACTIVITY + LABEL_GUIDES["race"] + "\n"


def test_no_guide_holds_a_number() -> None:
    # The numbers the model may write without the context are ACTIVITY's only (4 and 8).
    for guide in [GENERAL_GUIDE, *LABEL_GUIDES.values()]:
        assert re.search(r"\d", guide) is None, guide


def test_every_aerobic_and_non_aerobic_label_has_a_guide_and_no_context_label_has_one() -> None:
    # The catalogue may grow: a new aerobic or non-aerobic label without a guide would
    # silently fall back on the general guide.
    with Session(new_engine()) as session:
        catalogue = list_labels(session)

    with_guide = {label.code for label in catalogue if label.family != LabelFamily.CONTEXT}
    assert set(LABEL_GUIDES) == with_guide
