"""Tests for skipcheck.meaning_check.

These tests only use saved example answers; they never call Gemini.
"""

import json
from pathlib import Path

import pytest

from skipcheck.form_reader import Question
from skipcheck.meaning_check import (
    INSTRUCTION,
    MeaningChecker,
    build_prompt,
    cache_key,
    parse_answer,
)

EXAMPLES = Path(__file__).parent / "example_answers"
LANGUAGES = ["English (en)", "French (fr)"]


def example(name) -> str:
    return (EXAMPLES / f"{name}.json").read_text(encoding="utf-8")


def make_question(name="all_children_online", labels=None):
    labels = labels or {
        "English (en)": "Can every child in your household get online at home?",
        "French (fr)": "Au moins un enfant de votre ménage peut-il accéder à Internet ?",
    }
    return Question(name, "select_one yes_no", labels, "", 0, "yes_no")


class FakeClient:
    """Stands in for Gemini; counts how many times it was asked."""

    def __init__(self, reply):
        self.reply = reply
        self.calls = 0

    def ask(self, prompt):
        self.calls += 1
        return self.reply


def fake_client_factory(shared):
    """Returns a factory whose every client shares one reply and one count."""

    def factory(model):
        if "client" not in shared:
            shared["client"] = FakeClient(shared["reply"])
        return shared["client"]

    return factory


# --- parsing saved example answers --------------------------------------------

@pytest.mark.parametrize(
    "name, verdict",
    [
        ("all_children_online", "MEANING CHANGED"),
        ("missed_meal", "SAME MEANING"),
        ("cash_support", "NEEDS A PERSON TO DECIDE"),
        ("owns_bicycle", "MEANING CHANGED"),
    ],
)
def test_saved_example_answers_parse(name, verdict):
    parsed = parse_answer(example(name), LANGUAGES)
    assert parsed is not None
    assert parsed["verdict"] == verdict
    for language in LANGUAGES:
        assert language in parsed["readings"]


def test_short_language_codes_are_accepted():
    reply = json.loads(example("all_children_online"))
    reply["readings"] = {
        "en": reply["readings"]["English (en)"],
        "fr": reply["readings"]["French (fr)"],
    }
    parsed = parse_answer(json.dumps(reply), LANGUAGES)
    assert parsed is not None
    assert parsed["verdict"] == "MEANING CHANGED"


def test_reading_fields_are_present():
    parsed = parse_answer(example("missed_meal"), LANGUAGES)
    reading = parsed["readings"]["English (en)"]
    for field in ("who", "what", "quantity", "polarity", "time_frame"):
        assert field in reading
    assert isinstance(reading["deciding_words"], dict)


# --- replies that must be refused ----------------------------------------------

def test_plain_text_is_refused():
    assert parse_answer("I would say the meanings match.", LANGUAGES) is None


def test_unknown_verdict_is_refused():
    reply = json.loads(example("missed_meal"))
    reply["verdict"] = "PROBABLY FINE"
    assert parse_answer(json.dumps(reply), LANGUAGES) is None


def test_missing_language_is_refused():
    reply = json.loads(example("missed_meal"))
    del reply["readings"]["French (fr)"]
    assert parse_answer(json.dumps(reply), LANGUAGES) is None


def test_unknown_quantity_is_refused():
    reply = json.loads(example("missed_meal"))
    reply["readings"]["English (en)"]["quantity"] = "some"
    assert parse_answer(json.dumps(reply), LANGUAGES) is None


def test_changed_meaning_without_example_household_is_refused():
    reply = json.loads(example("all_children_online"))
    reply["example_household"] = ""
    assert parse_answer(json.dumps(reply), LANGUAGES) is None


def test_code_fences_are_stripped():
    fenced = "```json\n" + example("missed_meal") + "\n```"
    assert parse_answer(fenced, LANGUAGES) is not None


# --- the prompt ----------------------------------------------------------------

def test_prompt_contains_instruction_labels_and_options():
    question = make_question()
    options = {
        "yes": {"English (en)": "Yes", "French (fr)": "Oui"},
        "no": {"English (en)": "No", "French (fr)": "Non"},
    }
    prompt = build_prompt(question, options)
    assert INSTRUCTION in prompt
    assert question.name in prompt
    for label in question.labels.values():
        assert label in prompt
    assert "yes = Yes" in prompt and "yes = Oui" in prompt


# --- the cache -----------------------------------------------------------------

def test_second_run_answers_from_cache_without_new_calls(tmp_path):
    shared = {"reply": example("all_children_online")}
    cache_file = tmp_path / "cache.json"

    first = MeaningChecker(cache_file, make_client=fake_client_factory(shared))
    answer = first.check(make_question(), {})
    assert answer.verdict == "MEANING CHANGED"
    assert answer.from_cache is False
    assert shared["client"].calls == 1

    second = MeaningChecker(cache_file, make_client=fake_client_factory(shared))
    again = second.check(make_question(), {})
    assert again.verdict == "MEANING CHANGED"
    assert again.from_cache is True
    assert shared["client"].calls == 1  # no new call


def test_cache_key_changes_when_labels_change():
    options = {"yes": {"English (en)": "Yes"}}
    changed = make_question(
        labels={
            "English (en)": "Does every child get online at home?",
            "French (fr)": "Chaque enfant peut-il accéder à Internet ?",
        }
    )
    assert cache_key("model", make_question(), options) != cache_key(
        "model", changed, options
    )


def test_unreadable_reply_becomes_needs_a_person(tmp_path):
    shared = {"reply": "Sorry, I cannot help with that."}
    checker = MeaningChecker(
        tmp_path / "cache.json", make_client=fake_client_factory(shared)
    )
    answer = checker.check(make_question(), {})
    assert answer.verdict == "NEEDS A PERSON TO DECIDE"
    assert answer.readings == {}
    assert answer.note
