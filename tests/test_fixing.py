"""Tests for testing a corrected wording or Yes/No label without changing the form.

No Gemini calls: the fake client returns a fixed reply or a plain error.
"""

import json
from pathlib import Path

from skipcheck.fixing import (
    before_after_text,
    fix_label,
    fix_meaning,
    misrouted_count,
)
from skipcheck.form_reader import read_form
from skipcheck.meaning_check import GEMINI_MODEL, Answer, cache_key
from skipcheck.review import ReviewFile

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "sample_household.xlsx"
EN, FR = "English (en)", "French (fr)"


def sample_ready(tmp_path):
    """The sample form with all_children_online confirmed as MEANING CHANGED
    (every child vs at least one child), so one household is misrouted."""
    form = read_form(SAMPLE)
    review = ReviewFile(tmp_path / "sample.review.json")
    review.decide(
        "all_children_online", "MEANING CHANGED", agreed=False, fingerprint_value="x"
    )
    answers = {}
    for question in form.yes_no_questions:
        readings = {
            language: {
                "who": "your household",
                "what": "the thing",
                "quantity": "any",
                "polarity": "positive",
                "time_frame": "now",
                "deciding_words": {"who": "your household"},
            }
            for language in form.languages
        }
        answers[question.name] = Answer(
            question.name, "SAME MEANING", readings, "", raw="", from_cache=True
        )
    answers["all_children_online"] = Answer(
        "all_children_online",
        "MEANING CHANGED",
        {
            EN: {
                "who": "your household",
                "what": "children online",
                "quantity": "all",
                "polarity": "positive",
                "time_frame": "now",
                "deciding_words": {"quantity": "every child"},
            },
            FR: {
                "who": "your household",
                "what": "children online",
                "quantity": "any",
                "polarity": "positive",
                "time_frame": "now",
                "deciding_words": {"quantity": "au moins un"},
            },
        },
        "A household with two children, only one online.",
        raw="",
        from_cache=True,
        example_answers={EN: "no", FR: "yes"},
    )
    return form, review, answers


class FakeAsk:
    """Stands in for the Gemini client: returns one fixed reply."""

    def __init__(self, reply=None, error=None):
        self.reply = reply
        self.error = error
        self.calls = 0
        self.prompts = []

    def ask(self, prompt, **kwargs):
        self.calls += 1
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        return self.reply


def reply_json(languages, verdict, example_answers=None):
    readings = {
        language: {
            "who": "your household",
            "what": "children online",
            "quantity": "any",
            "polarity": "positive",
            "time_frame": "now",
            "deciding_words": {"quantity": "at least one child"},
        }
        for language in languages
    }
    data = {
        "readings": readings,
        "verdict": verdict,
        "example_household": (
            "A household with two children, only one online."
            if verdict == "MEANING CHANGED"
            else ""
        ),
    }
    if example_answers is not None:
        data["example_answers"] = example_answers
    return json.dumps(data)


def test_before_after_text_uses_households_and_skipped_words():
    assert before_after_text(12, 0) == "Before: 12 households skipped. After: 0 skipped."
    assert before_after_text(1, 0) == "Before: 1 household skipped. After: 0 skipped."
    assert before_after_text(0, 0) == "Before: 0 households skipped. After: 0 skipped."


def test_fix_meaning_asks_one_question_and_reports_before_and_after(tmp_path):
    form, review, answers = sample_ready(tmp_path)
    cache_file = tmp_path / "cache.json"
    client = FakeAsk(reply_json(form.languages, "SAME MEANING"))
    original_french = next(
        q for q in form.yes_no_questions if q.name == "all_children_online"
    ).labels[FR]

    result, error = fix_meaning(
        form,
        review,
        answers,
        "all_children_online",
        {EN: "Can every child in your household get online at home?", FR: "Fixed wording?"},
        cache_file,
        make_client=lambda model: client,
    )

    assert error is None
    assert client.calls == 1  # one Gemini request for that one question
    assert client.prompts[0].count("Question name:") == 1
    assert "Question name: all_children_online" in client.prompts[0]
    assert "Fixed wording?" in client.prompts[0]
    assert result.kind == "meaning"
    assert result.before == 1 and result.after == 0
    assert result.verdict == "SAME MEANING"
    assert before_after_text(result.before, result.after) == (
        "Before: 1 household skipped. After: 0 skipped."
    )
    # the new answer was saved to the cache, keyed by the edited wording
    saved = json.loads(cache_file.read_text(encoding="utf-8"))
    assert len(saved) == 1
    edited = next(
        q for q in form.yes_no_questions if q.name == "all_children_online"
    )
    edited_labels = dict(edited.labels)
    edited_labels[FR] = "Fixed wording?"
    from dataclasses import replace

    key = cache_key(
        GEMINI_MODEL,
        replace(edited, labels=edited_labels),
        form.choice_lists[edited.choice_list],
    )
    assert key in saved
    # the form and the review were not changed
    assert edited.labels[FR] == original_french
    assert review.get("all_children_online").verdict == "MEANING CHANGED"
    assert answers["all_children_online"].verdict == "MEANING CHANGED"


def test_fix_meaning_returns_plain_message_when_gemini_refuses(tmp_path):
    form, review, answers = sample_ready(tmp_path)
    client = FakeAsk(
        error=RuntimeError(
            "Gemini's free daily limit is used up (20 requests a day). It resets "
            "in about 20 hours. Nothing was saved, so trying again after the "
            "reset costs nothing."
        )
    )
    result, error = fix_meaning(
        form,
        review,
        answers,
        "all_children_online",
        {EN: "x", FR: "y"},
        tmp_path / "cache.json",
        make_client=lambda model: client,
    )
    assert result is None
    assert "free daily limit is used up" in error
    assert "after the reset" in error
    assert not (tmp_path / "cache.json").exists()  # nothing saved


def test_fix_label_swaps_the_labels_back_without_gemini(tmp_path):
    form, _review, _answers = sample_ready(tmp_path)
    before_yes = form.choice_lists["yes_no_dk"]["yes"][FR]
    assert before_yes == "Non"

    result = fix_label(
        form, "has_electricity", FR, {"yes": "Oui", "no": "Non"}
    )

    assert result.kind == "label"
    assert result.before == 1 and result.after == 0
    assert result.note == ""
    assert before_after_text(result.before, result.after) == (
        "Before: 1 household skipped. After: 0 skipped."
    )
    # the original form is untouched
    assert form.choice_lists["yes_no_dk"]["yes"][FR] == before_yes
    assert form.choice_lists["yes_no_dk"]["no"][FR] == "Oui"


def test_fix_label_still_wrong_reports_it(tmp_path):
    form, _review, _answers = sample_ready(tmp_path)
    result = fix_label(form, "has_electricity", FR, {"yes": "Non", "no": "Oui"})
    assert result.before == 1 and result.after == 1
    assert "still sit on the wrong codes" in result.note


def test_misrouted_count_counts_only_misrouted_households(tmp_path):
    from skipcheck.simulation import simulate

    form, review, answers = sample_ready(tmp_path)
    findings = simulate(
        form,
        review,
        answers,
        only={"all_children_online"},
        example_resolver=lambda q: answers[q.name].example_answers or None,
    )
    assert misrouted_count(findings, "all_children_online") == 1
    assert misrouted_count(findings, "missed_meal") == 0


def test_fix_meaning_passes_the_busy_notice_through_and_returns_busy_message(tmp_path):
    form, review, answers = sample_ready(tmp_path)

    class BusyClient:
        def __init__(self):
            self.calls = 0
            self.busy = []

        def ask(self, prompt, on_busy=None, **kwargs):
            self.calls += 1
            for number, wait in ((1, 5.0), (2, 15.0), (3, 30.0)):
                if on_busy is not None:
                    on_busy(number, wait)
                    self.busy.append((number, wait))
            raise RuntimeError(
                "Gemini is busy right now. Your wording is kept. "
                "Press Run again in a few minutes."
            )

    client = BusyClient()
    seen = []
    result, error = fix_meaning(
        form,
        review,
        answers,
        "all_children_online",
        {EN: "x", FR: "y"},
        tmp_path / "cache.json",
        make_client=lambda model: client,
        on_busy=lambda number, wait: seen.append((number, wait)),
    )
    assert result is None
    assert client.calls == 1  # the fake itself stands for the retry loop
    assert seen == [(1, 5.0), (2, 15.0), (3, 30.0)]
    assert error == (
        "Gemini is busy right now. Your wording is kept. "
        "Press Run again in a few minutes."
    )
