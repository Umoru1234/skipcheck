"""Tests for skipcheck.review.  No Gemini is called."""

import json
from pathlib import Path

import pytest
from openpyxl import Workbook

import review_questions
from skipcheck.form_reader import read_form
from skipcheck.meaning_check import GEMINI_MODEL, cache_key
from skipcheck.form_reader import Question
from skipcheck.review import (
    ReviewFile,
    agree_with_pending,
    fingerprint,
    review_path,
    review_path_for_upload,
)

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "samples" / "sample_household.xlsx"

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


# --- uploaded forms find the same review file as the terminal screen -----------

def test_upload_of_the_sample_finds_the_terminal_review_file():
    content = SAMPLE.read_bytes()
    assert review_path_for_upload("sample_household.xlsx", content, ROOT) == review_path(SAMPLE)
    # content match works even when the upload was renamed
    assert review_path_for_upload("renamed.xlsx", content, ROOT) == review_path(SAMPLE)


def test_upload_matches_by_file_name_when_content_differs(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "household.xlsx").write_bytes(b"old version")
    path = review_path_for_upload("household.xlsx", b"edited version", project)
    assert path == project / "household.review.json"


def test_content_match_beats_name_match(tmp_path):
    project = tmp_path / "project"
    (project / "a").mkdir(parents=True)
    (project / "b").mkdir()
    (project / "a" / "form.xlsx").write_bytes(b"same name, other content")
    (project / "b" / "other.xlsx").write_bytes(b"the uploaded content")
    path = review_path_for_upload("form.xlsx", b"the uploaded content", project)
    assert path == project / "b" / "other.review.json"


def test_unknown_upload_gets_a_stable_reviews_folder(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    path = review_path_for_upload("new_form.xlsx", b"brand new", project)
    assert path == project / "reviews" / "new_form.review.json"
    review = ReviewFile(path)
    review.decide("owns_radio", "SAME MEANING", agreed=True, fingerprint_value="abc")
    review.save()
    again = ReviewFile(review_path_for_upload("new_form.xlsx", b"brand new", project))
    assert again.get("owns_radio").verdict == "SAME MEANING"


def test_page_and_terminal_share_one_review_file(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    form = project / "sample_household.xlsx"
    content = SAMPLE.read_bytes()
    form.write_bytes(content)

    page_review = ReviewFile(
        review_path_for_upload("sample_household.xlsx", content, project)
    )
    page_review.decide(
        "missed_meal", "SAME MEANING", note="checked", agreed=False, fingerprint_value="fp"
    )
    page_review.save()

    terminal_review = ReviewFile(review_path(form))
    assert terminal_review.get("missed_meal").verdict == "SAME MEANING"
    assert terminal_review.get("missed_meal").note == "checked"


# --- agreeing with everything pending ------------------------------------------

def _question_named(name, labels=LABELS):
    return Question(name, "select_one yes_no", dict(labels), "", 0, "yes_no")


def test_agree_with_pending_agrees_only_where_needed(tmp_path):
    review = ReviewFile(tmp_path / "form.review.json")
    review.decide(
        "owns_radio",
        "SAME MEANING",
        "keep me",
        agreed=True,
        fingerprint_value=fingerprint(LABELS, OPTIONS, "SAME MEANING"),
    )
    items = [
        # already decided for this exact content: must not be touched
        (_question_named("owns_radio"), OPTIONS, "SAME MEANING"),
        # no decision yet: agree with the AI
        (_question_named("missed_meal"), OPTIONS, "MEANING CHANGED"),
    ]

    assert agree_with_pending(review, items) == 1
    assert review.get("owns_radio").note == "keep me"
    assert review.get("missed_meal").verdict == "MEANING CHANGED"
    assert review.get("missed_meal").agreed is True


def test_agree_with_pending_saves_for_next_time(tmp_path):
    path = tmp_path / "form.review.json"
    review = ReviewFile(path)
    agree_with_pending(
        review, [(_question_named("missed_meal"), OPTIONS, "NEEDS A PERSON TO DECIDE")]
    )
    again = ReviewFile(path)
    assert again.get("missed_meal").verdict == "NEEDS A PERSON TO DECIDE"
    assert again.get("missed_meal").agreed is True


def test_agree_with_pending_counts_changed_questions_as_pending(tmp_path):
    # the old decision was made for different content, so it is pending again
    review = ReviewFile(tmp_path / "form.review.json")
    review.decide("missed_meal", "SAME MEANING", agreed=True, fingerprint_value="old")
    assert agree_with_pending(
        review, [(_question_named("missed_meal"), OPTIONS, "MEANING CHANGED")]
    ) == 1
    assert review.get("missed_meal").verdict == "MEANING CHANGED"
