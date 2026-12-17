"""Tests for skipcheck.simulation and its report.  No Gemini is called."""

import pytest
from openpyxl import Workbook

from skipcheck.form_reader import read_form
from skipcheck.meaning_check import Answer
from skipcheck.review import ReviewFile
from skipcheck.simulation import (
    UNTESTABLE_NOTE,
    Finding,
    answer_for_state,
    problem_total,
    problem_total_text,
    results_breakdown,
    simulate,
    unreviewed_text,
)
from simulate_households import report_lines, routing_sentences

EN, FR = "English (en)", "French (fr)"


def reading(quantity, polarity, who="the group", what="the thing"):
    return {
        "who": who,
        "what": what,
        "quantity": quantity,
        "polarity": polarity,
        "time_frame": "",
        "deciding_words": {},
    }


def make_answer(name, verdict, readings, example="", example_answers=None):
    return Answer(
        name,
        verdict,
        readings,
        example,
        raw="",
        from_cache=True,
        example_answers=example_answers or {},
    )


def make_form(tmp_path):
    form = tmp_path / "form.xlsx"
    workbook = Workbook()
    survey = workbook.active
    survey.title = "survey"
    survey.append(
        ["type", "name", f"label::{EN}", f"label::{FR}", "relevant"]
    )
    rows = [
        ("select_one yes_no", "q_any", "Can every child get online?", "Au moins un enfant peut-il se connecter ?", ""),
        ("text", "f_any", "What stops them?", "Qu'est-ce qui les en empêche ?", "${q_any} = 'no'"),
        ("select_one yes_no", "q_pol", "Is the head working?", "Le chef est-il sans emploi ?", ""),
        ("text", "f_pol", "Why not working?", "Pourquoi ne travaille-t-il pas ?", "${q_pol} = 'no'"),
        ("select_one yes_no", "q_radio", "Own a radio?", "Possédez-vous une radio ?", ""),
        ("select_one yes_no", "gate_meal", "Miss a meal?", "S'est-il privé d'un repas ?", ""),
        ("select_one yes_no", "gate_working", "Is the head working?", "Le chef est-il sans emploi ?", ""),
        ("text", "f_both", "Asked for extra support?", "A-t-il demandé une aide ?", "${gate_meal} = 'yes' and ${gate_working} = 'no'"),
        ("select_one yes_no", "q_cash", "Cash support?", "Aide en espèces ?", ""),
        ("select_one yes_no", "q_same", "Own a bike?", "Possédez-vous un vélo ?", ""),
        ("select_one yes_no", "q_odd", "Own a boat?", "Possédez-vous un bateau ?", ""),
        ("text", "f_odd", "What kind of boat?", "Quel genre de bateau ?", "${q_odd} = 'no'"),
    ]
    for row in rows:
        survey.append(list(row))
    choices = workbook.create_sheet("choices")
    choices.append(["list_name", "name", f"label::{EN}", f"label::{FR}"])
    choices.append(["yes_no", "yes", "Yes", "Oui"])
    choices.append(["yes_no", "no", "No", "Non"])
    workbook.save(form)
    return read_form(form)


def setup(tmp_path):
    form = make_form(tmp_path)
    review = ReviewFile(tmp_path / "form.review.json")
    decisions = {
        "q_any": "MEANING CHANGED",
        "q_pol": "MEANING CHANGED",
        "q_radio": "MEANING CHANGED",
        "gate_meal": "SAME MEANING",
        "gate_working": "MEANING CHANGED",
        "q_cash": "NEEDS A PERSON TO DECIDE",
        "q_same": "SAME MEANING",
        "q_odd": "MEANING CHANGED",
    }
    for name, verdict in decisions.items():
        review.decide(name, verdict, agreed=True, fingerprint_value="x")

    answers = {
        # AI says MEANING CHANGED for gate_meal; the person overrode it to SAME.
        "gate_meal": make_answer(
            "gate_meal", "MEANING CHANGED", {EN: reading("any", "positive"), FR: reading("any", "positive")}
        ),
        "q_any": make_answer(
            "q_any",
            "MEANING CHANGED",
            {
                EN: reading("all", "positive", "children in the household", "get online at home"),
                FR: reading("any", "positive", "children in the household", "get online at home"),
            },
            example="Two children, only one online.",
        ),
        "q_pol": make_answer(
            "q_pol",
            "MEANING CHANGED",
            {
                EN: reading("unclear", "positive", "the head of household", "working"),
                FR: reading("unclear", "negative", "the head of household", "working"),
            },
        ),
        "q_radio": make_answer(
            "q_radio",
            "MEANING CHANGED",
            {EN: reading("any", "positive", "your household", "own a radio"), FR: reading("any", "positive", "your household", "own a radio")},
        ),
        "gate_working": make_answer(
            "gate_working",
            "MEANING CHANGED",
            {EN: reading("unclear", "positive"), FR: reading("unclear", "negative")},
        ),
        "q_cash": make_answer(
            "q_cash",
            "NEEDS A PERSON TO DECIDE",
            {EN: reading("any", "positive"), FR: reading("any", "positive")},
        ),
        "q_same": make_answer(
            "q_same",
            "SAME MEANING",
            {EN: reading("any", "positive"), FR: reading("any", "positive")},
        ),
        "q_odd": make_answer(
            "q_odd",
            "MEANING CHANGED",
            {EN: reading("any", "positive"), FR: reading("any", "positive")},
        ),
    }
    return form, review, answers


def findings_by_name(form, review, answers):
    return {finding.question: finding for finding in simulate(form, review, answers)}


# --- the states of facts -------------------------------------------------------

def test_answer_table_handles_quantity_and_polarity():
    assert answer_for_state("all", reading("all", "positive")) == "yes"
    assert answer_for_state("some", reading("all", "positive")) == "no"
    assert answer_for_state("some", reading("any", "positive")) == "yes"
    assert answer_for_state("all", reading("all", "negative")) == "no"
    assert answer_for_state("none", reading("all", "negative")) == "yes"
    assert answer_for_state("true", reading("unclear", "positive")) == "yes"
    assert answer_for_state("true", reading("unclear", "negative")) == "no"
    assert answer_for_state("true", reading("all", "positive")) is None


# --- one finding per kind ------------------------------------------------------

def test_all_vs_any_household_skips_follow_up_in_french(tmp_path):
    form, review, answers = setup(tmp_path)
    finding = findings_by_name(form, review, answers)["q_any"]

    assert finding.kind == "routing"
    household = finding.households[0]
    assert household.state == "some"
    assert household.codes == {EN: "no", FR: "yes"}
    assert household.asked == {EN: ["f_any"], FR: []}


def test_polarity_flip_household_skips_follow_up_in_english(tmp_path):
    form, review, answers = setup(tmp_path)
    finding = findings_by_name(form, review, answers)["q_pol"]

    assert finding.kind == "routing"
    household = finding.households[0]
    assert household.state == "true"
    assert household.codes == {EN: "yes", FR: "no"}
    assert household.asked == {EN: [], FR: ["f_pol"]}


def test_two_gate_rule_holds_the_other_gate_open(tmp_path):
    form, review, answers = setup(tmp_path)
    finding = findings_by_name(form, review, answers)["gate_working"]

    assert finding.kind == "routing"
    assert finding.households[0].asked == {EN: [], FR: ["f_both"]}


def test_changed_question_with_no_dependents_is_reported_as_nobody_skipped(tmp_path):
    form, review, answers = setup(tmp_path)
    finding = findings_by_name(form, review, answers)["q_radio"]

    assert finding.kind == "no_skip"
    assert finding.note == "meaning changed, nobody skipped"


def test_needs_a_person_gets_no_simulation(tmp_path):
    form, review, answers = setup(tmp_path)
    finding = findings_by_name(form, review, answers)["q_cash"]

    assert finding.kind == "needs_person"
    assert finding.households == []


def test_same_meaning_is_not_reported(tmp_path):
    form, review, answers = setup(tmp_path)
    assert "q_same" not in findings_by_name(form, review, answers)


def test_confirmed_decision_beats_the_raw_ai_verdict(tmp_path):
    form, review, answers = setup(tmp_path)
    assert answers["gate_meal"].verdict == "MEANING CHANGED"
    assert "gate_meal" not in findings_by_name(form, review, answers)


def test_unreviewed_question_is_flagged_not_simulated(tmp_path):
    form, review, answers = setup(tmp_path)
    review.decisions.pop("q_any")
    finding = findings_by_name(form, review, answers)["q_any"]
    assert finding.kind == "unreviewed"
    assert finding.households == []


def test_readings_that_never_differ_are_not_guessed(tmp_path):
    form, review, answers = setup(tmp_path)
    finding = findings_by_name(form, review, answers)["q_odd"]
    assert finding.kind == "unclear"
    assert finding.households == []


def test_household_description_reads_like_a_person(tmp_path):
    form, review, answers = setup(tmp_path)
    household = findings_by_name(form, review, answers)["q_any"].households[0]
    assert household.description == (
        'A household where some would answer Yes to '
        '"Can every child get online?" and others No.'
    )
    household = findings_by_name(form, review, answers)["q_pol"].households[0]
    assert household.description == (
        'A household where the honest answer to "Is the head working?" is Yes.'
    )


# --- grouping for the results screen ------------------------------------------

def test_results_breakdown_groups_and_orders_the_problems(tmp_path):
    form, review, answers = setup(tmp_path)
    findings = simulate(form, review, answers)
    breakdown = results_breakdown(findings, [])

    assert [f.question for f in breakdown["meaning_flips"]] == ["q_any", "q_pol", "gate_working"]
    assert [f.question for f in breakdown["nobody_skipped"]] == ["q_radio"]
    assert [f.question for f in breakdown["needs_person"]] == ["q_cash"]
    assert {f.question for f in breakdown["other"]} == {"q_odd"}


def test_problem_total_counts_only_wrong_follow_ups(tmp_path):
    form, review, answers = setup(tmp_path)
    breakdown = results_breakdown(simulate(form, review, answers), [])
    # q_radio (nobody skipped), q_cash (needs a person) and q_odd (unclear)
    # are listed but not counted.
    assert breakdown["nobody_skipped"] and breakdown["needs_person"]
    assert problem_total(breakdown) == 3


def test_a_question_counted_as_a_problem_is_not_also_listed_as_check_by_hand():
    findings = [
        Finding("took_loan", "MEANING CHANGED", "unclear", note=UNTESTABLE_NOTE)
    ]
    label_findings = [Finding("took_loan", "answer labels", "label_routing")]
    breakdown = results_breakdown(findings, label_findings)

    assert [f.question for f in breakdown["label_problems"]] == ["took_loan"]
    assert breakdown["other"] == []
    assert problem_total(breakdown) == 1


def test_label_problems_count_toward_the_total():
    findings = [Finding("q1", "MEANING CHANGED", "no_skip")]
    label_findings = [Finding("q2", "answer labels", "label_routing")]
    breakdown = results_breakdown(findings, label_findings)
    assert problem_total(breakdown) == 1


def test_problem_total_text_is_singular_for_one():
    assert problem_total_text(0) == "0 problems found"
    assert problem_total_text(1) == "1 problem found"
    assert problem_total_text(3) == "3 problems found"


# --- limiting the simulation to ticked questions -------------------------------

def test_simulate_can_be_limited_to_some_questions(tmp_path):
    form, review, answers = setup(tmp_path)
    findings = simulate(form, review, answers, only={"q_pol"})
    assert [finding.question for finding in findings] == ["q_pol"]

    findings = simulate(form, review, answers, only={"q_any", "q_radio"})
    assert [finding.question for finding in findings] == ["q_any", "q_radio"]


def test_limited_simulation_still_reports_unreviewed_questions(tmp_path):
    form, review, answers = setup(tmp_path)
    review.decisions.pop("q_radio")
    findings = simulate(form, review, answers, only={"q_radio"})
    assert findings[0].kind == "unreviewed"


def test_without_only_everything_is_simulated(tmp_path):
    form, review, answers = setup(tmp_path)
    findings = simulate(form, review, answers)
    # every yes/no question except the two confirmed SAME MEANING
    assert len(findings) == 6


# --- wording helpers ------------------------------------------------------------

def test_unreviewed_text_counts_and_plural():
    assert unreviewed_text(0) == ""
    assert unreviewed_text(1) == "1 question still needs your review and is not counted yet."
    assert unreviewed_text(4) == "4 questions still need your review and are not counted yet."


def test_flip_sentence_uses_the_ais_own_example(tmp_path):
    form, review, answers = setup(tmp_path)
    finding = findings_by_name(form, review, answers)["q_any"]
    question = {q.name: q for q in form.yes_no_questions}["q_any"]
    # q_any's saved example is "Two children, only one online."
    assert routing_sentences(form, question, finding.households[0]) == [
        "Two children, only one online is asked f_any in English (en) "
        "but skips it in French (fr)."
    ]


def test_flip_sentence_falls_back_when_there_is_no_example(tmp_path):
    form, review, answers = setup(tmp_path)
    finding = findings_by_name(form, review, answers)["q_pol"]
    question = {q.name: q for q in form.yes_no_questions}["q_pol"]
    assert routing_sentences(form, question, finding.households[0]) == [
        'A household where the honest answer to "Is the head working?" is Yes '
        "is asked f_pol in French (fr) but skips it in English (en)."
    ]


# --- a time-frame flip, caught through the example household -------------------

def make_timeframe_form(tmp_path):
    """A made-up form where only the time frame differs between languages."""
    form = tmp_path / "timeframe.xlsx"
    workbook = Workbook()
    survey = workbook.active
    survey.title = "survey"
    survey.append(["type", "name", f"label::{EN}", f"label::{FR}", "relevant"])
    survey.append(
        [
            "select_one yes_no",
            "sold_produce",
            "In the last 7 days, did your household sell any farm produce?",
            "Récemment, votre ménage a-t-il vendu des produits de la ferme ?",
            "",
        ]
    )
    survey.append(
        [
            "text",
            "sale_place",
            "Where did you sell it?",
            "Où l'avez-vous vendue ?",
            "${sold_produce} = 'yes'",
        ]
    )
    choices = workbook.create_sheet("choices")
    choices.append(["list_name", "name", f"label::{EN}", f"label::{FR}"])
    choices.append(["yes_no", "yes", "Yes", "Oui"])
    choices.append(["yes_no", "no", "No", "Non"])
    workbook.save(form)
    return read_form(form)


def timeframe_setup(tmp_path, example_answers=None):
    form = make_timeframe_form(tmp_path)
    review = ReviewFile(tmp_path / "timeframe.review.json")
    review.decide("sold_produce", "MEANING CHANGED", agreed=False, fingerprint_value="x")

    english = reading("any", "positive", "your household", "sell farm produce")
    english["time_frame"] = "the last 7 days"
    french = reading("any", "positive", "votre ménage", "vendre des produits de la ferme")
    french["time_frame"] = "récemment"
    answer = make_answer(
        "sold_produce",
        "MEANING CHANGED",
        {EN: english, FR: french},
        example="A household that sold half its harvest two weeks ago.",
        example_answers=example_answers,
    )
    return form, review, {"sold_produce": answer}


def test_time_frame_flip_is_caught_through_the_example_household(tmp_path):
    form, review, answers = timeframe_setup(
        tmp_path, example_answers={EN: "no", FR: "yes"}
    )
    resolver = lambda question: answers[question.name].example_answers
    findings = simulate(form, review, answers, example_resolver=resolver)

    finding = findings[0]
    assert finding.kind == "routing"
    household = finding.households[0]
    assert household.state == "example"
    assert household.codes == {EN: "no", FR: "yes"}
    assert household.asked == {EN: [], FR: ["sale_place"]}

    question = {q.name: q for q in form.yes_no_questions}["sold_produce"]
    assert routing_sentences(form, question, household) == [
        "A household that sold half its harvest two weeks ago is asked "
        "sale_place in French (fr) but skips it in English (en)."
    ]


def test_time_frame_flip_without_example_answers_asks_for_a_person(tmp_path):
    form, review, answers = timeframe_setup(tmp_path)
    findings = simulate(form, review, answers)  # no resolver: nothing to test with
    assert findings[0].kind == "unclear"
    assert findings[0].note == UNTESTABLE_NOTE
    assert UNTESTABLE_NOTE.startswith("The meaning changed in a way")


def test_example_answers_that_agree_are_not_a_routing_problem(tmp_path):
    form, review, answers = timeframe_setup(
        tmp_path, example_answers={EN: "yes", FR: "yes"}
    )
    resolver = lambda question: answers[question.name].example_answers
    findings = simulate(form, review, answers, example_resolver=resolver)
    assert findings[0].kind == "unclear"
    assert findings[0].note == UNTESTABLE_NOTE


def test_a_missing_language_in_the_example_answers_is_not_guessed(tmp_path):
    form, review, answers = timeframe_setup(tmp_path, example_answers={EN: "no"})
    resolver = lambda question: answers[question.name].example_answers
    findings = simulate(form, review, answers, example_resolver=resolver)
    assert findings[0].kind == "unclear"


# --- plain words ---------------------------------------------------------------

def test_report_reads_in_plain_words(tmp_path):
    form, review, answers = setup(tmp_path)
    text = "\n".join(report_lines(form, simulate(form, review, answers)))

    assert "q_any - MEANING CHANGED (you confirmed this)" in text
    assert "English (en): answers No (code 'no'), asked f_any" in text
    assert "French (fr): answers Oui (code 'yes'), skips every follow-up" in text
    assert (
        "is asked f_any in English (en) but skips it in French (fr)." in text
    )
    assert "q_radio - meaning changed, nobody skipped" in text
    assert "q_cash - needs a person to decide first; no simulation" in text
    assert "Problems where a household skips a follow-up: 3" in text
