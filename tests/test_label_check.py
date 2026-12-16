"""Tests for skipcheck.label_check and the label-flip simulation.  No Gemini."""

from openpyxl import Workbook

from simulate_households import label_report_lines
from skipcheck.form_reader import read_form
from skipcheck.label_check import (
    WORDS,
    check_labels,
    meaning_of,
    stored_code_meaning,
)
from skipcheck.simulation import simulate_label_flips

EN, FR, VI = "English (en)", "French (fr)", "Vietnamese (vi)"


def make_form(tmp_path):
    form = tmp_path / "form.xlsx"
    workbook = Workbook()
    survey = workbook.active
    survey.title = "survey"
    survey.append(["type", "name", f"label::{EN}", f"label::{FR}", f"label::{VI}", "relevant"])
    rows = [
        ("select_one yes_no_dk", "has_electricity", "Is your home connected to the electricity grid?", "Votre logement est-il raccordé au réseau électrique ?", "Nhà bạn có nối lưới điện không?", ""),
        ("text", "light_source", "What do you use for light?", "Qu'utilisez-vous pour vous éclairer ?", "Bạn dùng gì để chiếu sáng?", "${has_electricity} = 'no'"),
        ("select_one yes_no", "q_ok", "Does your household own a radio?", "Votre ménage possède-t-il une radio ?", "Nhà bạn có radio không?", ""),
        ("text", "f_ok", "Which radio?", "Quelle radio ?", "Radio gì?", "${q_ok} = 'yes'"),
        ("select_one yes_no2", "owns_boat", "Own a boat?", "Possédez-vous un bateau ?", "Có thuyền không?", ""),
        ("select_one yes_no4", "q_strange", "Do you like tea?", "Aimez-vous le thé ?", "Bạn thích trà không?", ""),
        ("text", "f_strange", "Which tea?", "Quel thé ?", "Trà gì?", "${q_strange} = 'yes'"),
    ]
    for row in rows:
        survey.append(list(row))
    choices = workbook.create_sheet("choices")
    choices.append(["list_name", "name", f"label::{EN}", f"label::{FR}", f"label::{VI}"])
    choice_rows = [
        # French labels flipped onto the wrong codes, like the sample form.
        ("yes_no_dk", "yes", "Yes", "Non", "Có"),
        ("yes_no_dk", "no", "No", "Oui", "Không"),
        ("yes_no_dk", "dk", "Don't know", "Ne sait pas", "Không biết"),
        ("yes_no", "yes", "Yes", "Oui", "Có"),
        ("yes_no", "no", "No", "Non", "Không"),
        # Flipped too, but only used by owns_boat, which controls nothing.
        ("yes_no2", "yes", "Yes", "Non", "Có"),
        ("yes_no2", "no", "No", "Oui", "Không"),
        # An English label no word list knows.
        ("yes_no4", "yes", "Maybe", "Oui", "Có"),
        ("yes_no4", "no", "No", "Non", "Không"),
    ]
    for row in choice_rows:
        choices.append(list(row))
    workbook.save(form)
    return read_form(form)


# --- the word lists -------------------------------------------------------------

def test_words_match_ignoring_accents_and_capitals():
    assert meaning_of("Sí", WORDS["es"]) == "yes"
    assert meaning_of("OUI", WORDS["fr"]) == "yes"
    assert meaning_of("não", WORDS["pt"]) == "no"
    assert meaning_of("Don't know", WORDS["en"]) == "dk"
    assert meaning_of("Ne sait pas", WORDS["fr"]) == "dk"
    assert meaning_of("Maybe", WORDS["en"]) is None


# --- detection ------------------------------------------------------------------

def test_flipped_labels_are_detected(tmp_path):
    form = make_form(tmp_path)
    flips, _ = check_labels(form)
    pairs = {(f.question, f.language, f.label, f.means, f.stored_as) for f in flips}

    assert ("has_electricity", FR, "Non", "no", "yes") in pairs
    assert ("has_electricity", FR, "Oui", "yes", "no") in pairs
    assert not any(f.language == EN for f in flips)


def test_correct_lists_are_silent(tmp_path):
    form = make_form(tmp_path)
    flips, _ = check_labels(form)
    assert not any(f.question == "q_ok" and f.language != VI for f in flips)


def test_lists_only_used_by_non_controlling_questions_are_not_checked(tmp_path):
    form = make_form(tmp_path)
    flips, _ = check_labels(form)
    assert not any(f.question == "owns_boat" for f in flips)


def test_unknown_language_and_unknown_labels_get_cant_tell(tmp_path):
    form = make_form(tmp_path)
    flips, notes = check_labels(form)

    assert not any(f.language == VI for f in flips)
    reasons = " ".join(note.reason for note in notes)
    assert "no word list for this language" in reasons
    assert "the label 'Maybe' on code 'yes'" in reasons


# --- simulation -----------------------------------------------------------------

def test_flip_simulation_routes_the_follow_up(tmp_path):
    form = make_form(tmp_path)
    findings = {finding.question: finding for finding in simulate_label_flips(form)}

    finding = findings["has_electricity"]
    assert finding.kind == "label_routing"
    household = finding.households[0]
    assert household.codes == {EN: "no", FR: "yes"}
    assert household.asked == {EN: ["light_source"], FR: []}
    assert VI not in household.codes
    assert "can't tell" in finding.note


def test_correct_lists_are_not_simulated(tmp_path):
    form = make_form(tmp_path)
    findings = {finding.question: finding for finding in simulate_label_flips(form)}
    assert "q_ok" not in findings
    assert "q_strange" not in findings


def test_flip_simulation_can_be_limited_to_some_questions(tmp_path):
    form = make_form(tmp_path)
    assert simulate_label_flips(form, only={"q_ok"}) == []
    findings = simulate_label_flips(form, only={"has_electricity"})
    assert [finding.question for finding in findings] == ["has_electricity"]


def test_stored_code_meaning_is_unique_or_unknown(tmp_path):
    form = make_form(tmp_path)
    question = {q.name: q for q in form.yes_no_questions}["has_electricity"]
    assert stored_code_meaning(form, question, EN, "no") == "no"
    assert stored_code_meaning(form, question, FR, "no") == "yes"
    assert stored_code_meaning(form, question, VI, "no") is None


# --- plain words ----------------------------------------------------------------

def test_report_wording(tmp_path):
    form = make_form(tmp_path)
    _, notes = check_labels(form)
    findings = simulate_label_flips(form)
    text = "\n".join(label_report_lines(form, findings, notes))

    assert "has_electricity - answer labels sit on wrong codes" in text
    assert f"{FR}: picks 'Non', stored as 'yes', skips every follow-up" in text
    assert f"{EN}: picks 'No', stored as 'no', asked light_source" in text
    assert "is asked light_source in English (en) but skips it in French (fr)." in text
    assert "can't tell" in text
