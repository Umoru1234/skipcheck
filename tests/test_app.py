"""Tests for the web page itself, run with Streamlit's headless test runner.

The page's state is seeded directly, so no upload and no Gemini are needed.
"""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from skipcheck.form_reader import read_form
from skipcheck.meaning_check import Answer
from skipcheck.review import ReviewFile, fingerprint

APP = Path(__file__).resolve().parents[1] / "app.py"
SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "sample_household.xlsx"


def seeded_answers(form):
    """A plain SAME MEANING answer for every yes/no question on the form."""
    answers = {}
    for question in form.yes_no_questions:
        readings = {
            language: {
                "who": "someone",
                "what": "something",
                "quantity": "any",
                "polarity": "positive",
                "time_frame": "now",
                "deciding_words": {"who": "someone"},
            }
            for language in form.languages
        }
        answers[question.name] = Answer(
            question.name,
            "SAME MEANING",
            readings,
            "",
            raw="",
            from_cache=True,
            # seeded so the page never needs to ask Gemini for them
            example_answers={language: "yes" for language in form.languages},
        )
    return answers


def make_page(tmp_path):
    """The page with the sample form loaded and answers ready."""
    form = read_form(SAMPLE)
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.session_state["form"] = form
    at.session_state["review"] = ReviewFile(tmp_path / "sample_household.review.json")
    at.session_state["answers"] = seeded_answers(form)
    at.session_state["form_digest"] = "seeded by the test"
    return at, form


def test_agree_with_all_button_agrees_with_every_pending_question(tmp_path):
    at, form = make_page(tmp_path)
    at.run()
    assert not at.exception

    button = next(b for b in at.button if b.label == "Agree with all")
    button.click()
    at.run()

    assert not at.exception
    after = ReviewFile(tmp_path / "sample_household.review.json")
    for question in form.yes_no_questions:
        decision = after.get(question.name)
        assert decision is not None, question.name
        assert decision.agreed is True
        assert decision.verdict == "SAME MEANING"


def test_agree_with_all_never_touches_a_decision_already_made(tmp_path):
    at, form = make_page(tmp_path)
    review = at.session_state["review"]
    first = form.yes_no_questions[0]
    options = form.choice_lists[first.choice_list]
    review.decide(
        first.name,
        "MEANING CHANGED",
        "checked by hand",
        agreed=False,
        fingerprint_value=fingerprint(first.labels, options, "SAME MEANING"),
    )
    review.save()

    at.run()
    assert not at.exception

    button = next(b for b in at.button if b.label == "Agree with all")
    button.click()
    at.run()

    assert not at.exception
    after = ReviewFile(tmp_path / "sample_household.review.json")
    kept = after.get(first.name)
    assert kept.verdict == "MEANING CHANGED"
    assert kept.note == "checked by hand"
    assert kept.agreed is False
    # every other question was agreed with
    for question in form.yes_no_questions[1:]:
        assert after.get(question.name).agreed is True


def test_page_runs_clean_before_any_review(tmp_path):
    at, _form = make_page(tmp_path)
    at.run()
    assert not at.exception
    assert at.title[0].value == "SkipCheck"
