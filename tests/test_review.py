"""Tests for skipcheck.review.  No Gemini is called."""

import json
from pathlib import Path

import pytest
from openpyxl import Workbook

import review_questions
from skipcheck.form_reader import read_form
from skipcheck.meaning_check import GEMINI_MODEL, cache_key
from skipcheck.review import ReviewFile, fingerprint, review_path

LABELS = {
    "English (en)": "Does your household own a radio?",
    "French (fr)": "Votre ménage possède-t-il une radio ?",
}
OPTIONS = {
    "yes": {"English (en)": "Yes", "French (fr)": "Oui"},
    "no": {"English (en)": "No", "French (fr)": "Non"},
}


def test_decisions_file_sits_next_to_the_form():
    assert review_path("samples/sample_household.xlsx") == Path(
        "samples/sample_household.review.json"
    )


def test_decide_and_reload_keeps_everything(tmp_path):
    path = tmp_path / "form.review.json"
    review = ReviewFile(path)
    review.decide(
        "owns_radio",
        "SAME MEANING",
        "translation is fine",
        agreed=True,
        fingerprint_value=fingerprint(LABELS, OPTIONS, "SAME MEANING"),
    )
    review.save()

    again = ReviewFile(path)
    decision = again.get("owns_radio")
    assert decision.verdict == "SAME MEANING"
    assert decision.agreed is True
    assert decision.note == "translation is fine"
    assert decision.fingerprint == fingerprint(LABELS, OPTIONS, "SAME MEANING")


def test_same_fingerprint_is_not_pending(tmp_path):
    review = ReviewFile(tmp_path / "form.review.json")
    review.decide("owns_radio", "SAME MEANING", agreed=True, fingerprint_value="abc123")
    assert review.is_pending("owns_radio", "abc123") is False


def test_new_question_is_pending(tmp_path):
    review = ReviewFile(tmp_path / "form.review.json")
    assert review.is_pending("owns_bicycle", "abc123") is True


def test_changed_labels_are_pending_again(tmp_path):
    review = ReviewFile(tmp_path / "form.review.json")
    review.decide(
        "owns_radio",
        "SAME MEANING",
        agreed=True,
        fingerprint_value=fingerprint(LABELS, OPTIONS, "SAME MEANING"),
    )
    changed = dict(LABELS, **{"French (fr)": "Votre ménage possède-t-il une moto ?"})
    assert review.is_pending("owns_radio", fingerprint(changed, OPTIONS, "SAME MEANING"))


def test_changed_ai_verdict_is_pending_again(tmp_path):
    review = ReviewFile(tmp_path / "form.review.json")
    review.decide(
        "owns_radio",
        "SAME MEANING",
        agreed=True,
        fingerprint_value=fingerprint(LABELS, OPTIONS, "SAME MEANING"),
    )
    assert review.is_pending(
        "owns_radio", fingerprint(LABELS, OPTIONS, "MEANING CHANGED")
    )


def test_unknown_verdict_is_refused(tmp_path):
    review = ReviewFile(tmp_path / "form.review.json")
    with pytest.raises(ValueError):
        review.decide("owns_radio", "PROBABLY FINE")


def test_corrupt_verdict_in_file_is_ignored(tmp_path):
    path = tmp_path / "form.review.json"
    path.write_text(
        '{"questions": {"owns_radio": {"verdict": "FINE", "fingerprint": "x"}}}',
        encoding="utf-8",
    )
    review = ReviewFile(path)
    assert review.get("owns_radio") is None
    assert review.is_pending("owns_radio", "x") is True


# --- the --redo option, tested through the screen -------------------------------

REPLY = json.dumps(
    {
        "readings": {
            "English (en)": {
                "who": "your household",
                "what": "owning a radio",
                "quantity": "any",
                "polarity": "positive",
                "time_frame": "not stated",
                "deciding_words": {
                    "who": "your household",
                    "what": "own a radio",
                    "quantity": "",
                    "polarity": "Does",
                    "time_frame": "",
                },
            }
        },
        "verdict": "SAME MEANING",
        "example_household": "",
    }
)


def tiny_form(tmp_path) -> Path:
    """One yes/no question, one language, so the test needs no Gemini."""
    form = tmp_path / "form.xlsx"
    workbook = Workbook()
    survey = workbook.active
    survey.title = "survey"
    survey.append(["type", "name", "label::English (en)", "relevant"])
    survey.append(
        ["select_one yes_no", "owns_radio", "Does your household own a radio?", ""]
    )
    choices = workbook.create_sheet("choices")
    choices.append(["list_name", "name", "label::English (en)"])
    choices.append(["yes_no", "yes", "Yes"])
    choices.append(["yes_no", "no", "No"])
    workbook.save(form)
    return form


def prepared(tmp_path, monkeypatch):
    """A tiny form whose AI answer is cached and already decided."""
    form = tiny_form(tmp_path)
    read = read_form(form)
    question = read.yes_no_questions[0]
    options = read.choice_lists["yes_no"]

    cache = tmp_path / "cache.json"
    cache.write_text(
        json.dumps({cache_key(GEMINI_MODEL, question, options): REPLY}),
        encoding="utf-8",
    )
    monkeypatch.setattr(review_questions, "CACHE", cache)

    review = ReviewFile(review_path(form))
    review.decide(
        "owns_radio",
        "SAME MEANING",
        agreed=True,
        fingerprint_value=fingerprint(question.labels, options, "SAME MEANING"),
    )
    review.save()
    return form


def test_decided_question_is_skipped_without_redo(tmp_path, monkeypatch, capsys):
    form = prepared(tmp_path, monkeypatch)
    monkeypatch.setattr("builtins.input", lambda prompt="": "")

    code = review_questions.main([str(form)])

    assert code == 0
    assert "Nothing new to review." in capsys.readouterr().out


def test_redo_asks_an_already_decided_question(tmp_path, monkeypatch, capsys):
    form = prepared(tmp_path, monkeypatch)
    monkeypatch.setattr("builtins.input", lambda prompt="": "")

    code = review_questions.main([str(form), "--redo", "owns_radio"])
    out = capsys.readouterr().out

    assert code == 0
    assert "owns_radio" in out
    assert "Nothing new to review." not in out
    decision = ReviewFile(review_path(form)).get("owns_radio")
    assert decision.verdict == "SAME MEANING"


def test_redo_with_unknown_question_is_refused(tmp_path, monkeypatch, capsys):
    form = prepared(tmp_path, monkeypatch)
    monkeypatch.setattr("builtins.input", lambda prompt="": "")

    code = review_questions.main([str(form), "--redo", "not_a_question"])
    out = capsys.readouterr().out

    assert code == 2
    assert "not a yes/no question" in out
