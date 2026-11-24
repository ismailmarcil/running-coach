"""Unit tests for the reading guides of the Activity prompt (aero/prompts.py).

The guides themselves are a first version, adjusted with use: only their assembly and
their few hard rules are tested (no number, one guide per non-context label).
"""

import re

import pytest
from sqlalchemy.orm import Session

from coach.aero.prompts import (
    ACTIVITY_WRITING,
    AEROBIC_GUIDES,
    GENERAL_GUIDE,
    GLOSSARY_EF,
    LABEL_GUIDES,
    NON_AEROBIC_NOTE,
    activity_prompt,
)
from coach.analytics.services.labels import list_labels
from coach.domain.models import LabelFamily
from stored_runs import new_engine


@pytest.mark.parametrize(
    "labels",
    [[], ["treadmill", "trail"], ["not_in_the_guides"]],
    ids=["no label", "context labels only", "code without a guide"],
)
def test_a_run_without_a_guide_of_its_own_gets_the_general_guide(labels: list[str]) -> None:
    prompt = activity_prompt(labels)

    assert GENERAL_GUIDE in prompt
    assert GLOSSARY_EF in prompt
    assert NON_AEROBIC_NOTE not in prompt


def test_aerobic_guides_are_added_in_the_order_of_the_labels_with_the_glossary() -> None:
    prompt = activity_prompt(["easy", "long"])

    assert prompt.index(LABEL_GUIDES["easy"]) < prompt.index(LABEL_GUIDES["long"])
    assert GLOSSARY_EF in prompt
    assert GENERAL_GUIDE not in prompt
    assert NON_AEROBIC_NOTE not in prompt


def test_a_non_aerobic_guide_wins_over_the_aerobic_ones() -> None:
    prompt = activity_prompt(["long", "race"])

    assert LABEL_GUIDES["race"] in prompt
    assert LABEL_GUIDES["long"] not in prompt
    assert GLOSSARY_EF not in prompt
    assert NON_AEROBIC_NOTE in prompt


def test_a_context_label_adds_nothing_to_a_label_with_a_guide() -> None:
    assert activity_prompt(["race", "treadmill"]) == activity_prompt(["race"])


def test_the_guides_come_before_the_writing_rules() -> None:
    prompt = activity_prompt(["intervals"])

    assert prompt.endswith(ACTIVITY_WRITING)
    assert prompt.index(LABEL_GUIDES["intervals"]) < prompt.index(ACTIVITY_WRITING)


def test_no_guide_holds_a_number() -> None:
    for guide in [GENERAL_GUIDE, NON_AEROBIC_NOTE, *LABEL_GUIDES.values()]:
        assert re.search(r"\d", guide) is None, guide


def test_every_aerobic_and_non_aerobic_label_has_a_guide_and_no_context_label_has_one() -> None:
    # The catalogue may grow: a new aerobic or non-aerobic label without a guide would
    # silently fall back on the general guide.
    with Session(new_engine()) as session:
        catalogue = list_labels(session)

    with_guide = {label.code for label in catalogue if label.family != LabelFamily.CONTEXT}
    assert set(LABEL_GUIDES) == with_guide


def test_the_aerobic_guides_are_the_aerobic_family_of_the_catalogue() -> None:
    with Session(new_engine()) as session:
        catalogue = list_labels(session)

    aerobic = {label.code for label in catalogue if label.family == LabelFamily.AEROBIC}
    assert aerobic == AEROBIC_GUIDES


def test_the_recovery_guide_replaces_the_easy_one() -> None:
    prompt = activity_prompt(["easy", "recovery"])

    assert LABEL_GUIDES["recovery"] in prompt
    assert LABEL_GUIDES["easy"] not in prompt
