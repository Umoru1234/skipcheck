"""Tests for skipcheck.review.  No Gemini is called."""

from pathlib import Path

import pytest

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
