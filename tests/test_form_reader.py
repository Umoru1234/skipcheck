"""Tests for skipcheck.form_reader, using the fictional sample form."""

from pathlib import Path

import pytest
from openpyxl import Workbook

from skipcheck.form_reader import parse_relevant, read_form

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "sample_household.xlsx"


@pytest.fixture(scope="module")
def form():
    return read_form(SAMPLE)


def controls(form) -> dict[str, list[str]]:
    """Question name -> the follow-up questions it controls, in order."""
    result = {question.name: [] for question in form.yes_no_questions}
    for dependency in form.dependencies:
        if dependency.question in result:
            result[dependency.question].append(dependency.dependent)
    return result


def test_languages_are_read(form):
    assert form.languages == ["English (en)", "French (fr)"]


def test_lists_every_yes_no_question(form):
    assert [question.name for question in form.yes_no_questions] == [
        "all_children_online",
        "missed_meal",
        "head_working",
        "extra_support",
        "cash_support",
        "has_electricity",
        "owns_radio",
        "owns_bicycle",
    ]


def test_question_that_asks_for_a_number_is_not_listed(form):
    assert "rooms" not in [question.name for question in form.yes_no_questions]


def test_labels_in_every_language(form):
    first = form.yes_no_questions[0]
    assert first.labels["English (en)"] == (
        "Can every child in your household get online at home?"
    )
    assert first.labels["French (fr)"].startswith("Au moins un enfant")


def test_controlled_questions(form):
    assert controls(form) == {
        "all_children_online": ["online_barriers"],
        "missed_meal": ["meal_days", "extra_support"],
        "head_working": ["not_working_reason", "extra_support"],
        "extra_support": [],
        "cash_support": ["support_source"],
        "has_electricity": ["light_source"],
        "owns_radio": [],
        "owns_bicycle": [],
    }


def test_rule_pieces_are_kept(form):
    assert ("missed_meal", "extra_support", "${missed_meal} = 'yes'") in [
        (dependency.question, dependency.dependent, dependency.clause)
        for dependency in form.dependencies
    ]


def test_sample_has_no_unreadable_rules(form):
    assert form.unreadable_rules == []


def test_parse_relevant_understands_and():
    assert parse_relevant("${a} = 'yes' and ${b} = 'no'") == [("a", "yes"), ("b", "no")]


def test_parse_relevant_understands_empty_rule():
    assert parse_relevant("") == []


def test_parse_relevant_rejects_other_rules():
    assert parse_relevant("${a} = 'yes' or ${b} = 'no'") is None
    assert parse_relevant("${a} > 3") is None


def test_unreadable_rule_is_reported_not_guessed(tmp_path):
    path = tmp_path / "tiny.xlsx"
    workbook = Workbook()
    survey = workbook.active
    survey.title = "survey"
    survey.append(["type", "name", "label::English (en)", "relevant"])
    survey.append(["select_one yes_no", "q1", "One?", ""])
    survey.append(["text", "q2", "Two?", "${q1} = 'yes' or ${q1} = 'no'"])

    choices = workbook.create_sheet("choices")
    choices.append(["list_name", "name", "label::English (en)"])
    choices.append(["yes_no", "yes", "Yes"])
    choices.append(["yes_no", "no", "No"])
    workbook.save(path)

    result = read_form(path)

    assert result.dependencies == []
    assert result.unreadable_rules == [("q2", "${q1} = 'yes' or ${q1} = 'no'")]
